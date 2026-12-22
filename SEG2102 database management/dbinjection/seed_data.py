"""Deterministic local-only database readiness checks, role setup, and seeding."""
import argparse
import math
import random
import re
import sys
import time
from urllib.parse import unquote, urlsplit

import psycopg
from psycopg import sql
from pymongo import MongoClient

from dbinjection import config

DEFAULT_SEED = 42
DATASET_SCALES = (1_000, 10_000, 100_000)
DEFAULT_USER_COUNT = DATASET_SCALES[0]
DEFAULT_PRODUCT_MIN = 100
USERS_PER_PRODUCT_RATIO = 20
BATCH_SIZE = 5_000

DEFAULT_WAIT_TIMEOUT_S = 60
DEFAULT_WAIT_INTERVAL_S = 0.5
MAX_WAIT_INTERVAL_S = 2.0

# Synthetic laboratory credentials (verify exact values against pre-2D.2 seed_data.py / payloads).
DEFAULT_ADMIN_USERNAME = "admin"
DEFAULT_ADMIN_PASSWORD = "admin_password"
DEFAULT_ADMIN_EMAIL = "admin@lab.local"
DEFAULT_USER_PASSWORD_PREFIX = "password_"

PG_USERS_COLUMNS = ("id", "username", "password", "email", "role")
PG_PRODUCTS_COLUMNS = ("id", "name", "category", "price", "description")
MONGO_USERS_FIELDS = ("uid", "username", "password", "email", "role")
USERS_SAFE_VIEW_NAME = "users_safe"
USERS_SAFE_VIEW_PIPELINE = ({"$project": {"password": 0}},)

_ALLOWED_LAB_DB_EXACT = frozenset(
    {"dbinjection_lab", "dbinjection", "dbinjection_test"}
)
_FORBIDDEN_DB_NAMES = frozenset(
    {
        "postgres",
        "template0",
        "template1",
        "admin",
        "config",
        "local",
        "prod",
        "production",
        "staging",
        "main",
        "master",
        "defaultdb",
        "test",
    }
)
_LAB_DB_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,62}$")
_PG_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
_PLACEHOLDER_PREFIX = "replace-with-local-"
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x1f\x7f]")

_PRODUCT_CATEGORIES = (
    "accessories",
    "audio",
    "cables",
    "display",
    "input",
    "lighting",
    "power",
    "storage",
)


def _positive_int(value: str | int, label: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{label} must be a positive integer, got bool")
    if isinstance(value, int):
        parsed = value
    else:
        stripped = str(value).strip()
        if not stripped.isdigit():
            raise ValueError(f"{label} must be a positive integer, got {value!r}")
        parsed = int(stripped)
    if parsed < 1:
        raise ValueError(f"{label} must be >= 1, got {parsed}")
    return parsed


def default_product_count(num_users: int) -> int:
    """Return the original default product count: max(100, num_users // 20)."""
    total_users = _positive_int(num_users, "num_users")
    return max(DEFAULT_PRODUCT_MIN, total_users // USERS_PER_PRODUCT_RATIO)


def validate_pg_identifier(name: str, label: str = "identifier") -> str:
    """Validate a PostgreSQL role or schema identifier before sql.Identifier quoting."""
    if not isinstance(name, str) or not _PG_IDENT_RE.fullmatch(name):
        raise ValueError(
            f"Invalid PostgreSQL {label} {name!r}; expected ASCII letters, digits, or '_' "
            "(starting with letter or '_', max 63 chars)."
        )
    return name


def validate_pg_password(
    password: str, label: str = "password", *, allow_placeholder: bool = False
) -> str:
    """Validate PostgreSQL role password without printing its value in errors."""
    if not isinstance(password, str) or not password:
        raise ValueError(f"{label} must be set to a non-empty local laboratory value.")
    if _CONTROL_CHAR_RE.search(password):
        raise ValueError(f"{label} must not contain control characters.")
    if not allow_placeholder and password.startswith(_PLACEHOLDER_PREFIX):
        raise ValueError(
            f"{label} still uses the .env.example placeholder; replace it in .env before seeding."
        )
    return password


def validate_lab_db_name(db_name: str, label: str = "database") -> str:
    """Allow seeding only against dedicated local laboratory databases."""
    if not isinstance(db_name, str) or not db_name.strip():
        raise ValueError(f"{label} must not be empty.")
    normalized = db_name.strip().lower()
    if not _LAB_DB_NAME_RE.fullmatch(normalized):
        raise ValueError(f"Unsafe {label} name rejected: {db_name!r}")
    if normalized in _FORBIDDEN_DB_NAMES:
        raise ValueError(
            f"Refusing to target protected/system {label} {db_name!r}; "
            "use a dedicated local lab database (e.g., dbinjection_lab)."
        )
    is_dedicated = normalized in _ALLOWED_LAB_DB_EXACT or (
        normalized.startswith("dbinjection_")
        and normalized.endswith(("_lab", "_test"))
    )
    if not is_dedicated:
        raise ValueError(
            f"Refusing to seed non-laboratory {label} {db_name!r}; "
            "expected 'dbinjection_lab' or 'dbinjection_*_lab/_test'."
        )
    return db_name.strip()


def _extract_uri_db_name(uri: str, label: str) -> str:
    parsed = urlsplit(uri)
    db_name = unquote(parsed.path.lstrip("/"))
    if not db_name or "/" in db_name:
        raise ValueError(
            f"{label} must specify a single dedicated laboratory database name."
        )
    return db_name


def validate_lab_targets(*, require_real_passwords: bool = True) -> dict:
    """Validate loopback hosts, URI safety, lab DB names, and distinct PG role settings."""
    pg_admin_dsn = config.validate_pg_dsn(config.PG_DSN_ADMIN, "PG_DSN_ADMIN")
    pg_full_dsn = config.validate_pg_dsn(config.PG_DSN_FULL, "PG_DSN_FULL")
    pg_hardened_dsn = config.validate_pg_dsn(
        config.PG_DSN_HARDENED, "PG_DSN_HARDENED"
    )
    mongo_uri = config.validate_mongo_uri(config.MONGO_URI, "MONGO_URI")

    pg_db = validate_lab_db_name(config.PG_DB, "PG_DB")
    mongo_db = validate_lab_db_name(config.MONGO_DB, "MONGO_DB")

    for label, dsn in (
        ("PG_DSN_ADMIN", pg_admin_dsn),
        ("PG_DSN_FULL", pg_full_dsn),
        ("PG_DSN_HARDENED", pg_hardened_dsn),
    ):
        uri_db = validate_lab_db_name(_extract_uri_db_name(dsn, label), label)
        if uri_db != pg_db:
            raise ValueError(
                f"{label} targets database {uri_db!r}, which does not match PG_DB={pg_db!r}."
            )

    mongo_uri_db = validate_lab_db_name(
        _extract_uri_db_name(mongo_uri, "MONGO_URI"), "MONGO_URI"
    )
    if mongo_uri_db != mongo_db:
        raise ValueError(
            f"MONGO_URI targets database {mongo_uri_db!r}, which does not match MONGO_DB={mongo_db!r}."
        )

    admin_role = validate_pg_identifier(config.PG_ADMIN_USER, "PG_ADMIN_USER")
    full_role = validate_pg_identifier(config.PG_FULL_USER, "PG_FULL_USER")
    hardened_role = validate_pg_identifier(config.PG_HARDENED_USER, "PG_HARDENED_USER")

    if len({admin_role, full_role, hardened_role}) != 3:
        raise ValueError(
            "PG_ADMIN_USER, PG_FULL_USER, and PG_HARDENED_USER must be distinct roles."
        )

    validate_pg_password(
        config.PG_ADMIN_PASSWORD,
        "PG_ADMIN_PASSWORD",
        allow_placeholder=not require_real_passwords,
    )
    validate_pg_password(
        config.PG_FULL_PASSWORD,
        "PG_FULL_PASSWORD",
        allow_placeholder=not require_real_passwords,
    )
    validate_pg_password(
        config.PG_HARDENED_PASSWORD,
        "PG_HARDENED_PASSWORD",
        allow_placeholder=not require_real_passwords,
    )

    return {
        "pg_admin_dsn": pg_admin_dsn,
        "pg_full_dsn": pg_full_dsn,
        "pg_hardened_dsn": pg_hardened_dsn,
        "mongo_uri": mongo_uri,
        "pg_db": pg_db,
        "mongo_db": mongo_db,
        "admin_role": admin_role,
        "full_role": full_role,
        "hardened_role": hardened_role,
    }


def _iter_batches(items: list, batch_size: int = BATCH_SIZE):
    size = _positive_int(batch_size, "batch_size")
    for start in range(0, len(items), size):
        yield items[start : start + size]


def generate_users(
    num_users: int = DEFAULT_USER_COUNT, seed: int = DEFAULT_SEED
) -> list[dict]:
    """Generate deterministic synthetic user fixtures compatible with PG and MongoDB."""
    total = _positive_int(num_users, "num_users")
    _ = int(seed)
    users: list[dict] = [
        {
            "id": 1,
            "username": DEFAULT_ADMIN_USERNAME,
            "password": DEFAULT_ADMIN_PASSWORD,
            "email": DEFAULT_ADMIN_EMAIL,
            "role": "admin",
        }
    ]
    for idx in range(1, total):
        users.append(
            {
                "id": idx + 1,
                "username": f"user_{idx}",
                "password": f"{DEFAULT_USER_PASSWORD_PREFIX}{idx}",
                "email": f"user_{idx}@lab.local",
                "role": "user",
            }
        )
    return users


def to_pg_user_rows(users: list[dict]) -> list[tuple]:
    """Project canonical user fixtures into PostgreSQL (id, username, password, email, role) tuples."""
    return [
        (u["id"], u["username"], u["password"], u["email"], u["role"])
        for u in users
    ]


def to_mongo_user_docs(users: list[dict]) -> list[dict]:
    """Project canonical user fixtures into MongoDB documents using uid and password."""
    return [
        {
            "uid": u["id"],
            "username": u["username"],
            "password": u["password"],
            "email": u["email"],
            "role": u["role"],
        }
        for u in users
    ]


def generate_products(
    num_products: int | None = None,
    seed: int = DEFAULT_SEED,
    *,
    num_users: int = DEFAULT_USER_COUNT,
) -> list[dict]:
    """Generate deterministic synthetic product fixtures named Product 0, Product 1, etc."""
    total = (
        default_product_count(num_users)
        if num_products is None
        else _positive_int(num_products, "num_products")
    )
    rng = random.Random(int(seed) + 10007)
    products: list[dict] = []
    for idx in range(total):
        category = _PRODUCT_CATEGORIES[rng.randrange(len(_PRODUCT_CATEGORIES))]
        price = round(rng.uniform(5.0, 499.99), 2)
        if not math.isfinite(price):
            raise ValueError(f"Generated non-finite price for product {idx}")
        products.append(
            {
                "id": idx + 1,
                "name": f"Product {idx}",
                "category": category,
                "price": price,
                "description": f"Synthetic {category} item for Product {idx}.",
            }
        )
    return products


def to_pg_product_rows(products: list[dict]) -> list[tuple]:
    """Project product fixtures into PostgreSQL (id, name, category, price, description) tuples."""
    return [
        (p["id"], p["name"], p["category"], p["price"], p["description"])
        for p in products
    ]


def compose_pg_role_upsert_sql(
    role_name: str, password: str, *, exists: bool, allow_placeholder: bool = False
) -> sql.Composed:
    """Safely compose CREATE/ALTER ROLE DDL using psycopg.sql Identifier and Literal."""
    safe_role = validate_pg_identifier(role_name, "role")
    safe_pw = validate_pg_password(
        password, f"{role_name} password", allow_placeholder=allow_placeholder
    )
    verb = "ALTER ROLE" if exists else "CREATE ROLE"
    return sql.SQL(
        "{verb} {role} WITH LOGIN PASSWORD {pw} "
        "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION"
    ).format(
        verb=sql.SQL(verb),
        role=sql.Identifier(safe_role),
        pw=sql.Literal(safe_pw),
    )


def compose_pg_grant_statements(
    db_name: str,
    admin_role: str,
    full_role: str,
    hardened_role: str,
    *,
    statement_timeout_ms: int,
    lock_timeout_ms: int,
) -> list[sql.Composed]:
    """Compose least-privilege PostgreSQL grants and per-role timeouts safely."""
    safe_db = validate_lab_db_name(db_name, "PG_DB")
    safe_admin = validate_pg_identifier(admin_role, "PG_ADMIN_USER")
    safe_full = validate_pg_identifier(full_role, "PG_FULL_USER")
    safe_hardened = validate_pg_identifier(hardened_role, "PG_HARDENED_USER")
    stmt_ms = _positive_int(statement_timeout_ms, "PG_STATEMENT_TIMEOUT_MS")
    lock_ms = _positive_int(lock_timeout_ms, "PG_LOCK_TIMEOUT_MS")

    db_ident = sql.Identifier(safe_db)
    admin_ident = sql.Identifier(safe_admin)
    full_ident = sql.Identifier(safe_full)
    hardened_ident = sql.Identifier(safe_hardened)
    users_tbl = sql.Identifier("public", "users")
    products_tbl = sql.Identifier("public", "products")

    return [
        # Lock down database and public schema defaults.
        sql.SQL("REVOKE ALL ON DATABASE {db} FROM PUBLIC").format(db=db_ident),
        sql.SQL("REVOKE CREATE ON SCHEMA public FROM PUBLIC"),
        sql.SQL("GRANT CONNECT, TEMPORARY ON DATABASE {db} TO {role}").format(
            db=db_ident, role=admin_ident
        ),
        # Reset existing privileges on lab runtime roles for idempotent reruns.
        sql.SQL("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {role}").format(
            role=full_ident
        ),
        sql.SQL("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {role}").format(
            role=full_ident
        ),
        sql.SQL("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM {role}").format(
            role=hardened_ident
        ),
        sql.SQL("REVOKE ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public FROM {role}").format(
            role=hardened_ident
        ),
        # PG_FULL_USER (configs a, b, c): standard DML on lab tables only.
        sql.SQL("GRANT CONNECT ON DATABASE {db} TO {role}").format(
            db=db_ident, role=full_ident
        ),
        sql.SQL("GRANT USAGE ON SCHEMA public TO {role}").format(role=full_ident),
        sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {u}, {p} TO {role}").format(
            u=users_tbl, p=products_tbl, role=full_ident
        ),
        sql.SQL("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {role}").format(
            role=full_ident
        ),
        # PG_HARDENED_USER (config d): least privilege (read products/users, update email only).
        sql.SQL("GRANT CONNECT ON DATABASE {db} TO {role}").format(
            db=db_ident, role=hardened_ident
        ),
        sql.SQL("GRANT USAGE ON SCHEMA public TO {role}").format(role=hardened_ident),
        sql.SQL("GRANT SELECT ON TABLE {u}, {p} TO {role}").format(
            u=users_tbl, p=products_tbl, role=hardened_ident
        ),
        sql.SQL("GRANT UPDATE ({col}) ON TABLE {u} TO {role}").format(
            col=sql.Identifier("email"), u=users_tbl, role=hardened_ident
        ),
        # Enforce per-role query/lock timeouts in PostgreSQL as defense in depth.
        sql.SQL("ALTER ROLE {role} SET statement_timeout = {val}").format(
            role=full_ident, val=sql.Literal(f"{stmt_ms}ms")
        ),
        sql.SQL("ALTER ROLE {role} SET lock_timeout = {val}").format(
            role=full_ident, val=sql.Literal(f"{lock_ms}ms")
        ),
        sql.SQL("ALTER ROLE {role} SET statement_timeout = {val}").format(
            role=hardened_ident, val=sql.Literal(f"{stmt_ms}ms")
        ),
        sql.SQL("ALTER ROLE {role} SET lock_timeout = {val}").format(
            role=hardened_ident, val=sql.Literal(f"{lock_ms}ms")
        ),
    ]


def wait_for_postgres(
    dsn: str,
    *,
    timeout_s: int = DEFAULT_WAIT_TIMEOUT_S,
    interval_s: float = DEFAULT_WAIT_INTERVAL_S,
) -> None:
    """Poll PostgreSQL until SELECT 1 succeeds or timeout expires (no fixed sleep)."""
    safe_dsn = config.validate_pg_dsn(dsn, "PG_DSN_ADMIN")
    max_wait = _positive_int(timeout_s, "wait timeout")
    deadline = time.monotonic() + max_wait
    delay = max(0.1, float(interval_s))
    last_exc: Exception | None = None

    while True:
        conn = None
        try:
            conn = psycopg.connect(safe_dsn, **config.build_pg_connect_kwargs(safe_dsn))
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
                cur.fetchone()
            return
        except Exception as exc:
            last_exc = exc
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"PostgreSQL was not ready within {max_wait}s: {type(exc).__name__}"
                ) from last_exc
            remaining = deadline - time.monotonic()
            time.sleep(min(delay, MAX_WAIT_INTERVAL_S, max(0.0, remaining)))
            delay = min(delay * 1.5, MAX_WAIT_INTERVAL_S)
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass


def wait_for_mongo(
    uri: str,
    *,
    timeout_s: int = DEFAULT_WAIT_TIMEOUT_S,
    interval_s: float = DEFAULT_WAIT_INTERVAL_S,
) -> None:
    """Poll MongoDB until admin ping succeeds or timeout expires (no fixed sleep)."""
    safe_uri = config.validate_mongo_uri(uri, "MONGO_URI")
    max_wait = _positive_int(timeout_s, "wait timeout")
    deadline = time.monotonic() + max_wait
    delay = max(0.1, float(interval_s))
    last_exc: Exception | None = None

    while True:
        client = None
        try:
            client = MongoClient(safe_uri, **config.build_mongo_client_kwargs())
            client.admin.command("ping")
            return
        except Exception as exc:
            last_exc = exc
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"MongoDB was not ready within {max_wait}s: {type(exc).__name__}"
                ) from last_exc
            remaining = deadline - time.monotonic()
            time.sleep(min(delay, MAX_WAIT_INTERVAL_S, max(0.0, remaining)))
            delay = min(delay * 1.5, MAX_WAIT_INTERVAL_S)
        finally:
            if client is not None:
                try:
                    client.close()
                except Exception:
                    pass


def wait_for_databases(targets: dict, timeout_s: int = DEFAULT_WAIT_TIMEOUT_S) -> None:
    wait_for_postgres(targets["pg_admin_dsn"], timeout_s=timeout_s)
    wait_for_mongo(targets["mongo_uri"], timeout_s=timeout_s)


def _ensure_pg_users_schema(cur) -> None:
    """Drop and recreate public.users only if an incompatible Phase 2D.2 schema is present."""
    cur.execute(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'users'
        """
    )
    existing_cols = {row[0] for row in cur.fetchall()}
    required_cols = set(PG_USERS_COLUMNS)
    if existing_cols and (
        "uid" in existing_cols
        or "password_hash" in existing_cols
        or not required_cols.issubset(existing_cols)
    ):
        cur.execute("DROP TABLE public.users")


def _sync_pg_identity_sequence(cur, table_name: str) -> None:
    schema_name, rel_name = table_name.split(".")
    cur.execute("SELECT pg_get_serial_sequence(%s, 'id')", (table_name,))
    seq_row = cur.fetchone()
    if seq_row and seq_row[0]:
        tbl_ident = sql.Identifier(schema_name, rel_name)
        cur.execute(
            sql.SQL(
                "SELECT setval(%s, COALESCE((SELECT MAX(id) FROM {tbl}), 1), "
                "(SELECT COUNT(*) > 0 FROM {tbl}))"
            ).format(tbl=tbl_ident),
            (seq_row[0],),
        )


def seed_postgres(targets: dict, users: list[dict], products: list[dict]) -> None:
    """Create schema, seed deterministic rows, and apply safe role/grant DDL."""
    conn = None
    try:
        conn = psycopg.connect(
            targets["pg_admin_dsn"],
            **config.build_pg_connect_kwargs(targets["pg_admin_dsn"]),
        )
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            connected_db = cur.fetchone()[0]
            if connected_db != targets["pg_db"]:
                raise RuntimeError(
                    f"Connected PostgreSQL database {connected_db!r} does not match "
                    f"validated lab target {targets['pg_db']!r}; aborting seed."
                )

            with conn.transaction():
                _ensure_pg_users_schema(cur)
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS public.users (
                        id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                        username TEXT UNIQUE NOT NULL,
                        password TEXT NOT NULL,
                        email TEXT NOT NULL,
                        role TEXT NOT NULL DEFAULT 'user'
                    )
                    """
                )
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS public.products (
                        id INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                        name TEXT NOT NULL,
                        category TEXT NOT NULL,
                        price NUMERIC(10, 2) NOT NULL CHECK (price >= 0),
                        description TEXT NOT NULL
                    )
                    """
                )
                cur.execute("TRUNCATE TABLE public.users, public.products RESTART IDENTITY")

                user_rows = to_pg_user_rows(users)
                for batch in _iter_batches(user_rows):
                    cur.executemany(
                        """
                        INSERT INTO public.users (id, username, password, email, role)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        batch,
                    )

                product_rows = to_pg_product_rows(products)
                for batch in _iter_batches(product_rows):
                    cur.executemany(
                        """
                        INSERT INTO public.products (id, name, category, price, description)
                        VALUES (%s, %s, %s, %s, %s)
                        """,
                        batch,
                    )

                _sync_pg_identity_sequence(cur, "public.users")
                _sync_pg_identity_sequence(cur, "public.products")

            for role_name, role_password in (
                (targets["full_role"], config.PG_FULL_PASSWORD),
                (targets["hardened_role"], config.PG_HARDENED_PASSWORD),
            ):
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role_name,))
                role_exists = cur.fetchone() is not None
                cur.execute(
                    compose_pg_role_upsert_sql(
                        role_name, role_password, exists=role_exists
                    )
                )

            grant_stmts = compose_pg_grant_statements(
                targets["pg_db"],
                targets["admin_role"],
                targets["full_role"],
                targets["hardened_role"],
                statement_timeout_ms=config.PG_STATEMENT_TIMEOUT_MS,
                lock_timeout_ms=config.PG_LOCK_TIMEOUT_MS,
            )
            with conn.transaction():
                for stmt in grant_stmts:
                    cur.execute(stmt)
    finally:
        if conn is not None:
            conn.close()


def ensure_users_safe_view(db) -> None:
    """Create or replace users_safe as a MongoDB projection view excluding password."""
    existing_names = set(db.list_collection_names())
    if USERS_SAFE_VIEW_NAME in existing_names:
        db.drop_collection(USERS_SAFE_VIEW_NAME)
    pipeline = [
        {"$project": dict(stage["$project"])}
        for stage in USERS_SAFE_VIEW_PIPELINE
    ]
    db.create_collection(
        USERS_SAFE_VIEW_NAME,
        viewOn="users",
        pipeline=pipeline,
    )


def seed_mongo(targets: dict, users: list[dict], products: list[dict]) -> None:
    """Seed users and products collections and recreate users_safe as a projection view."""
    client = None
    try:
        client = MongoClient(targets["mongo_uri"], **config.build_mongo_client_kwargs())
        db = client[targets["mongo_db"]]
        if db.name != targets["mongo_db"]:
            raise RuntimeError(
                f"Connected MongoDB database {db.name!r} does not match "
                f"validated lab target {targets['mongo_db']!r}; aborting seed."
            )

        db.users.delete_many({})
        db.products.delete_many({})

        mongo_users = to_mongo_user_docs(users)
        for batch in _iter_batches(mongo_users):
            db.users.insert_many(batch)
        for batch in _iter_batches([dict(p) for p in products]):
            db.products.insert_many(batch)

        db.users.create_index("uid", unique=True)
        db.users.create_index("username", unique=True)
        db.products.create_index("id", unique=True)
        db.products.create_index("name")

        # users_safe must be a projection view on users (never a populated collection or indexed).
        ensure_users_safe_view(db)
    finally:
        if client is not None:
            client.close()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Wait for and deterministically seed local dbinjection lab databases."
    )
    parser.add_argument(
        "--check-target",
        action="store_true",
        help="Validate loopback-only and dedicated lab DB targets without connecting.",
    )
    parser.add_argument(
        "--wait-only",
        action="store_true",
        help="Poll PostgreSQL and MongoDB until ready without modifying data.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Validate targets, generate deterministic data, and compose role DDL "
            "without connecting."
        ),
    )
    parser.add_argument(
        "--wait-timeout",
        type=int,
        default=DEFAULT_WAIT_TIMEOUT_S,
        help="Maximum seconds to wait for PostgreSQL and MongoDB readiness.",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_SEED,
        help="Deterministic PRNG seed for synthetic data generation.",
    )
    parser.add_argument(
        "--num-users",
        "--users",
        dest="num_users",
        type=int,
        default=DEFAULT_USER_COUNT,
        help=(
            "Number of synthetic users to generate "
            f"(benchmark scales: {', '.join(f'{n:,}' for n in DATASET_SCALES)})."
        ),
    )
    parser.add_argument(
        "--products",
        type=int,
        default=None,
        help="Number of synthetic products to generate (default: max(100, num_users // 20)).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    offline_mode = args.check_target or args.dry_run
    targets = validate_lab_targets(require_real_passwords=not offline_mode)
    wait_timeout = _positive_int(args.wait_timeout, "--wait-timeout")
    num_users = _positive_int(args.num_users, "--num-users")
    num_products = (
        default_product_count(num_users)
        if args.products is None
        else _positive_int(args.products, "--products")
    )

    if args.check_target:
        print(
            f"Target check OK: pg_db={targets['pg_db']}, mongo_db={targets['mongo_db']}, "
            f"roles=({targets['admin_role']}, {targets['full_role']}, {targets['hardened_role']})"
        )
        return 0

    if args.dry_run:
        users = generate_users(num_users, args.seed)
        products = generate_products(num_products, args.seed)
        for role_name, role_pw in (
            (targets["full_role"], config.PG_FULL_PASSWORD),
            (targets["hardened_role"], config.PG_HARDENED_PASSWORD),
        ):
            compose_pg_role_upsert_sql(
                role_name, role_pw, exists=False, allow_placeholder=True
            )
            compose_pg_role_upsert_sql(
                role_name, role_pw, exists=True, allow_placeholder=True
            )
        grants = compose_pg_grant_statements(
            targets["pg_db"],
            targets["admin_role"],
            targets["full_role"],
            targets["hardened_role"],
            statement_timeout_ms=config.PG_STATEMENT_TIMEOUT_MS,
            lock_timeout_ms=config.PG_LOCK_TIMEOUT_MS,
        )
        print(
            f"Dry run OK: num_users={len(users)}, num_products={len(products)}, "
            f"seed={args.seed}, users_safe=view, grant_statements={len(grants)}, "
            f"pg_db={targets['pg_db']}, mongo_db={targets['mongo_db']}"
        )
        return 0

    wait_for_databases(targets, timeout_s=wait_timeout)
    if args.wait_only:
        print(f"Databases ready: pg_db={targets['pg_db']}, mongo_db={targets['mongo_db']}")
        return 0

    users = generate_users(num_users, args.seed)
    products = generate_products(num_products, args.seed)
    seed_postgres(targets, users, products)
    seed_mongo(targets, users, products)
    print(
        f"Seeding complete: num_users={len(users)}, num_products={len(products)}, "
        f"seed={args.seed}, users_safe=view, pg_db={targets['pg_db']}, mongo_db={targets['mongo_db']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())