"""Database connection management and operation dispatch helpers."""
import time

import psycopg
from pymongo import MongoClient

from dbinjection import config
from dbinjection import handlers as h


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
            self.pg_admin = psycopg.connect(config.PG_DSN_ADMIN, autocommit=True)
            self.pg_full = psycopg.connect(config.PG_DSN_FULL, autocommit=True)
            self.pg_hardened = psycopg.connect(config.PG_DSN_HARDENED, autocommit=True)
            self.mongo_client = MongoClient(config.MONGO_URI)
            mongo = self.mongo_client[config.MONGO_DB]
            self.mongo_users = mongo.users
            self.mongo_users_safe = mongo.users_safe
            self.mongo_products = mongo.products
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
    if db_kind == "sql":
        conn = backends.pg_conn_for(cfg)
        if operation in ("login", "lookup"):
            fn = h.PG_REGISTRY[(operation, cfg)]
        elif operation == "search":
            fn = h.PG_REGISTRY[("search", cfg)]
            conn = backends.pg_conn_for(cfg)
        else:  # profile
            fn = h.PG_REGISTRY[("profile", cfg)]
        return fn(conn, *args)
    else:
        col = (
            backends.mongo_products
            if operation == "search"
            else backends.mongo_users_col_for(cfg, operation)
        )
        fn = h.MONGO_REGISTRY[(operation, cfg)]
        return fn(col, *args)


def timed_dispatch(backends, db_kind, cfg, operation, args):
    t0 = time.perf_counter()
    result = dispatch(backends, db_kind, cfg, operation, args)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    return result, elapsed_ms