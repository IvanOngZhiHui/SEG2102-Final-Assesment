"""Centralized configuration for PostgreSQL, MongoDB, and benchmark paths."""
import os
from pathlib import Path


try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = Path(os.getenv("RESULTS_DIR", str(PROJECT_ROOT / "results")))

# PostgreSQL connection settings
PG_HOST = os.getenv("PG_HOST", "localhost")
PG_PORT = os.getenv("PG_PORT", "5432")
PG_DB = os.getenv("PG_DB", "seg2102")

PG_ADMIN_USER = os.getenv("PG_ADMIN_USER", "labuser")
PG_ADMIN_PASSWORD = os.getenv("PG_ADMIN_PASSWORD", "labpassword")

PG_FULL_USER = os.getenv("PG_FULL_USER", "app_full")
PG_FULL_PASSWORD = os.getenv("PG_FULL_PASSWORD", "app_full_pw")

PG_HARDENED_USER = os.getenv("PG_HARDENED_USER", "app_hardened")
PG_HARDENED_PASSWORD = os.getenv("PG_HARDENED_PASSWORD", "app_hardened_pw")


def _build_pg_dsn(user: str, password: str) -> str:
    return (
        f"host={PG_HOST} port={PG_PORT} dbname={PG_DB} "
        f"user={user} password={password}"
    )


PG_DSN_ADMIN = os.getenv("PG_DSN_ADMIN", _build_pg_dsn(PG_ADMIN_USER, PG_ADMIN_PASSWORD))
PG_DSN_FULL = os.getenv("PG_DSN_FULL", _build_pg_dsn(PG_FULL_USER, PG_FULL_PASSWORD))
PG_DSN_HARDENED = os.getenv(
    "PG_DSN_HARDENED", _build_pg_dsn(PG_HARDENED_USER, PG_HARDENED_PASSWORD)
)

# MongoDB connection settings
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
MONGO_DB = os.getenv("MONGO_DB", "seg2102")

# Experimental constants
CONFIGS = ["a", "b", "c", "d"]
PRODUCT_CATEGORIES = ["electronics", "books", "home", "toys", "sports"]
SEED_RNG_SEED = 42