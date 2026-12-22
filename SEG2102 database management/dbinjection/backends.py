"""Database connection management and operation dispatch helpers."""
from collections.abc import Mapping
import re
import time

import psycopg
import pymongo
from pymongo import MongoClient

from dbinjection import config
from dbinjection import handlers as h

_PG_TIMEOUT_SQLSTATES = frozenset({"57014", "55P03"})
_PG_TIMEOUT_ERROR_NAMES = ("QueryCanceled", "LockNotAvailable", "ConnectionTimeout")
_MONGO_TIMEOUT_ERROR_NAMES = (
    "ExecutionTimeout",
    "NetworkTimeout",
    "ServerSelectionTimeoutError",
    "WTimeoutError",
)
# Specific driver/server timeout messages safe to detect even in "blocked" responses.
_STRICT_TIMEOUT_MSG_RE = re.compile(
    r"(?i)("
    r"canceling statement due to (?:statement|lock) timeout"
    r"|connection timeout expired"
    r"|operation exceeded time limit"
    r"|server selection timed out"
    r"|sqlstate\s+(?:57014|55p03)"
    r"|\b(?:querycanceled|locknotavailable|connectiontimeout|"
    r"executiontimeout|networktimeout|serverselectiontimeouterror|wtimeouterror)\b"
    r")"
)
# Broader timeout indicators applied to exception chains and "error" responses.
_ERROR_TIMEOUT_MSG_RE = re.compile(
    r"(?i)("
    r"canceling statement due to (?:statement|lock) timeout"
    r"|statement timeout"
    r"|lock timeout"
    r"|connection timeout"
    r"|timeout expired"
    r"|operation exceeded time limit"
    r"|timed out"
    r"|maxtimems"
    r"|sqlstate\s+(?:57014|55p03)"
    r"|\b(?:querycanceled|locknotavailable|connectiontimeout|"
    r"executiontimeout|networktimeout|serverselectiontimeouterror|wtimeouterror)\b"
    r")"
)


def _error_classes(module_errors, names: tuple[str, ...]) -> tuple[type, ...]:
    if module_errors is None:
        return ()
    classes = []
    for name in names:
        cls = getattr(module_errors, name, None)
        if isinstance(cls, type):
            classes.append(cls)
    return tuple(classes)


def is_timeout_exception(exc: BaseException) -> bool:
    """Return True if an exception (or its cause/context chain) represents a DB timeout."""
    pg_errors = getattr(psycopg, "errors", None)
    pg_timeout_types = _error_classes(pg_errors, _PG_TIMEOUT_ERROR_NAMES)

    mongo_errors = getattr(pymongo, "errors", None)
    mongo_timeout_types = _error_classes(mongo_errors, _MONGO_TIMEOUT_ERROR_NAMES)
    pymongo_base_error = getattr(mongo_errors, "PyMongoError", None)
    if not isinstance(pymongo_base_error, type):
        pymongo_base_error = None

    seen = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, TimeoutError):
            return True
        if pg_timeout_types and isinstance(cur, pg_timeout_types):
            return True
        if getattr(cur, "sqlstate", None) in _PG_TIMEOUT_SQLSTATES:
            return True
        if mongo_timeout_types and isinstance(cur, mongo_timeout_types):
            return True
        if (
            pymongo_base_error is not None
            and isinstance(cur, pymongo_base_error)
            and getattr(cur, "code", None) == 50
        ):
            return True
        if _ERROR_TIMEOUT_MSG_RE.search(str(cur)):
            return True
        cur = cur.__cause__ if cur.__cause__ is not None else cur.__context__
    return False


def _normalize_timeout_result(result):
    """Ensure DB timeout failures are tagged as error/timeout and never as blocked."""
    if not isinstance(result, dict):
        return result
    status = result.get("status")
    data = result.get("data")
    if not isinstance(data, str):
        return result

    is_timeout = False
    if status == "error":
        is_timeout = bool(_ERROR_TIMEOUT_MSG_RE.search(data))
    elif status == "blocked":
        is_timeout = bool(_STRICT_TIMEOUT_MSG_RE.search(data))

    if not is_timeout:
        return result
    normalized = dict(result)
    normalized["status"] = "error"
    if not data.lower().startswith("timeout:"):
        normalized["data"] = f"timeout: {data}"
    return normalized


class _TimeoutCollection:
    """Thin MongoDB collection proxy that enforces maxTimeMS on supported operations."""

    def __init__(self, col, max_time_ms: int):
        self._col = col
        self._max_time_ms = max_time_ms

    def _is_real_collection(self) -> bool:
        mongo_col_mod = getattr(pymongo, "collection", None)
        col_cls = getattr(mongo_col_mod, "Collection", None)
        return isinstance(col_cls, type) and isinstance(self._col, col_cls)

    def _enforce_max_time_kwarg(self, kwargs: dict) -> dict:
        updated = dict(kwargs)
        existing = updated.get("maxTimeMS")
        if not isinstance(existing, int) or isinstance(existing, bool) or existing < 1:
            updated["maxTimeMS"] = self._max_time_ms
        return updated

    def find(self, *args, **kwargs):
        cursor = self._col.find(*args, **kwargs)
        if hasattr(cursor, "max_time_ms"):
            cursor = cursor.max_time_ms(self._max_time_ms)
        return cursor

    def find_one(self, *args, **kwargs):
        if not self._is_real_collection():
            return self._col.find_one(*args, **kwargs)
        find_kwargs = dict(kwargs)
        find_kwargs.pop("max_time_ms", None)
        if args and args[0] is not None and not isinstance(args[0], Mapping):
            find_args = ({"_id": args[0]},) + args[1:]
        elif (
            "filter" in find_kwargs
            and find_kwargs["filter"] is not None
            and not isinstance(find_kwargs["filter"], Mapping)
        ):
            find_kwargs["filter"] = {"_id": find_kwargs["filter"]}
            find_args = args
        else:
            find_args = args
        cursor = self._col.find(*find_args, **find_kwargs)
        if hasattr(cursor, "limit"):
            cursor = cursor.limit(-1)
        if hasattr(cursor, "max_time_ms"):
            cursor = cursor.max_time_ms(self._max_time_ms)
        for doc in cursor:
            return doc
        return None

    def count_documents(self, *args, **kwargs):
        return self._col.count_documents(*args, **self._enforce_max_time_kwarg(kwargs))

    def aggregate(self, *args, **kwargs):
        return self._col.aggregate(*args, **self._enforce_max_time_kwarg(kwargs))

    def distinct(self, *args, **kwargs):
        return self._col.distinct(*args, **self._enforce_max_time_kwarg(kwargs))

    def __getattr__(self, name: str):
        return getattr(self._col, name)


class Backends:
    def __init__(self):
        self.pg_admin = None
        self.pg_full = None
        self.pg_hardened = None
        self.mongo_client = None
        self.mongo_users = None
        self.mongo_users_safe = None
        self.mongo_products = None
        try:
            pg_admin_dsn = config.validate_pg_dsn(config.PG_DSN_ADMIN, "PG_DSN_ADMIN")
            pg_full_dsn = config.validate_pg_dsn(config.PG_DSN_FULL, "PG_DSN_FULL")
            pg_hardened_dsn = config.validate_pg_dsn(
                config.PG_DSN_HARDENED, "PG_DSN_HARDENED"
            )
            mongo_uri = config.validate_mongo_uri(config.MONGO_URI, "MONGO_URI")

            self.pg_admin = psycopg.connect(
                pg_admin_dsn,
                **config.build_pg_connect_kwargs(pg_admin_dsn),
            )
            self.pg_full = psycopg.connect(
                pg_full_dsn,
                **config.build_pg_connect_kwargs(pg_full_dsn),
            )
            self.pg_hardened = psycopg.connect(
                pg_hardened_dsn,
                **config.build_pg_connect_kwargs(pg_hardened_dsn),
            )
            self.mongo_client = MongoClient(
                mongo_uri,
                **config.build_mongo_client_kwargs(),
            )
            mongo = self.mongo_client[config.MONGO_DB]
            self.mongo_users = _TimeoutCollection(mongo.users, config.MONGO_MAX_TIME_MS)
            self.mongo_users_safe = _TimeoutCollection(
                mongo.users_safe, config.MONGO_MAX_TIME_MS
            )
            self.mongo_products = _TimeoutCollection(
                mongo.products, config.MONGO_MAX_TIME_MS
            )
        except BaseException:
            try:
                self.close()
            except Exception:
                pass
            raise

    def pg_conn_for(self, cfg):
        return self.pg_hardened if cfg == "d" else self.pg_full

    def mongo_users_col_for(self, cfg, operation):
        if cfg == "d" and operation == "lookup":
            return self.mongo_users_safe
        return self.mongo_users

    def close(self):
        errors = []
        self.mongo_users = None
        self.mongo_users_safe = None
        self.mongo_products = None
        for attr in ("pg_admin", "pg_full", "pg_hardened", "mongo_client"):
            resource = getattr(self, attr, None)
            if resource is None:
                continue
            setattr(self, attr, None)
            try:
                resource.close()
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise errors[0]


def dispatch(backends: Backends, db_kind, cfg, operation, args):
    try:
        if db_kind == "sql":
            conn = backends.pg_conn_for(cfg)
            if operation in ("login", "lookup"):
                fn = h.PG_REGISTRY[(operation, cfg)]
            elif operation == "search":
                fn = h.PG_REGISTRY[("search", cfg)]
                conn = backends.pg_conn_for(cfg)
            else:  # profile
                fn = h.PG_REGISTRY[("profile", cfg)]
            result = fn(conn, *args)
        else:
            col = (
                backends.mongo_products
                if operation == "search"
                else backends.mongo_users_col_for(cfg, operation)
            )
            fn = h.MONGO_REGISTRY[(operation, cfg)]
            result = fn(col, *args)
    except Exception as exc:
        if is_timeout_exception(exc):
            return {"status": "error", "data": f"timeout: {type(exc).__name__}: {exc}"}
        raise
    return _normalize_timeout_result(result)


def timed_dispatch(backends, db_kind, cfg, operation, args):
    t0 = time.perf_counter()
    result = dispatch(backends, db_kind, cfg, operation, args)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    return result, elapsed_ms