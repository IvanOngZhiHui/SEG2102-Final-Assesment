"""Seed both databases with users + products at a chosen scale.

Usage:
    python seed_data.py --num-users 1000
    python seed_data.py --num-users 10000
    python seed_data.py --num-users 100000

Each run drops and recreates both the users and products data, so re-run
this before each scale point of your benchmark (1k / 10k / 100k per the
methodology). Usernames stay stable across scales ("admin" for i=0,
"user_1".."user_{N-1}" after that) so your existing SQL_MALICIOUS /
NOSQL_MALICIOUS payload lists keep working unchanged.
"""
import argparse
import random

import psycopg
from pymongo import MongoClient

PG_DSN = "host=localhost port=5432 dbname=seg2102 user=labuser password=labpassword"
MONGO_URI = "mongodb://localhost:27017/"

CATEGORIES = ["electronics", "books", "home", "toys", "sports"]


def make_users(num_users):
    return [
        (
            "admin" if i == 0 else f"user_{i}",
            f"pass_{i:06d}",
            f"{'admin' if i == 0 else f'user_{i}'}@lab.local",
            "admin" if i == 0 else "user",
        )
        for i in range(num_users)
    ]


def make_products(num_products, rng):
    return [
        (
            f"Product {i}",
            rng.choice(CATEGORIES),
            round(rng.uniform(5, 999), 2),
            f"synthetic catalog item {i}",
        )
        for i in range(num_products)
    ]


def seed_postgres(users, products):
    with psycopg.connect(PG_DSN) as conn:
        with conn.cursor() as cur:
            cur.execute("DROP TABLE IF EXISTS users CASCADE;")
            cur.execute("DROP TABLE IF EXISTS products CASCADE;")
            cur.execute(
                """
                CREATE TABLE users (
                    id SERIAL PRIMARY KEY,
                    username VARCHAR(64) UNIQUE NOT NULL,
                    password VARCHAR(64) NOT NULL,
                    email VARCHAR(128) NOT NULL,
                    role VARCHAR(16) NOT NULL
                );
                """
            )
            cur.execute(
                """
                CREATE TABLE products (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(128) NOT NULL,
                    category VARCHAR(32),
                    price NUMERIC(10,2),
                    description TEXT
                );
                """
            )
            cur.executemany(
                "INSERT INTO users (username, password, email, role) VALUES (%s, %s, %s, %s)",
                users,
            )
            cur.executemany(
                "INSERT INTO products (name, category, price, description) VALUES (%s, %s, %s, %s)",
                products,
            )
            cur.execute("CREATE INDEX idx_users_username ON users(username);")

            # --- Config D access control: a least-privilege Postgres role ---
            # app_full  : used by configs A/B/C. One over-privileged account,
            #             matching how most real apps are actually set up.
            # app_hardened : used by config D. Column-level GRANTs mean that
            #             even a successful injection against this role
            #             cannot write to the "role" column -- Postgres
            #             itself refuses it, independent of the Python code.
            cur.execute(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_full') THEN
                        CREATE ROLE app_full LOGIN PASSWORD 'app_full_pw';
                    END IF;
                    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'app_hardened') THEN
                        CREATE ROLE app_hardened LOGIN PASSWORD 'app_hardened_pw';
                    END IF;
                END
                $$;
                """
            )
            cur.execute("GRANT CONNECT ON DATABASE seg2102 TO app_full, app_hardened;")
            cur.execute("GRANT USAGE ON SCHEMA public TO app_full, app_hardened;")

            cur.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON users, products TO app_full;")
            cur.execute("GRANT USAGE, SELECT ON SEQUENCE users_id_seq TO app_full;")

            cur.execute("GRANT SELECT, INSERT, DELETE ON users TO app_hardened;")
            cur.execute("GRANT UPDATE (email) ON users TO app_hardened;")  # role/password NOT grantable
            cur.execute("GRANT SELECT ON products TO app_hardened;")
            cur.execute("GRANT USAGE, SELECT ON SEQUENCE users_id_seq TO app_hardened;")

        conn.commit()
    print(f"[postgres] seeded {len(users)} users, {len(products)} products; "
          f"app_full / app_hardened roles ready")


def seed_mongo(users, products):
    client = MongoClient(MONGO_URI)
    db = client["seg2102"]

    db.users.drop()
    db.products.drop()
    try:
        db.command("collMod", "users_safe")  # no-op if it doesn't exist
    except Exception:
        pass
    db.drop_collection("users_safe")

    user_docs = [
        {"uid": i, "username": u, "password": p, "email": e, "role": r}
        for i, (u, p, e, r) in enumerate(users)
    ]
    db.users.insert_many(user_docs)
    db.users.create_index("username", unique=True)
    db.users.create_index("uid", unique=True)

    db.products.insert_many(
        [{"name": n, "category": c, "price": pr, "description": d} for n, c, pr, d in products]
    )

    # Config D read-side access control: password projected out at the
    # database level (not just by well-behaved application code).
    db.command(
        "create",
        "users_safe",
        viewOn="users",
        pipeline=[{"$project": {"password": 0, "_id": 0}}],
    )

    print(f"[mongo] seeded {len(users)} users, {len(products)} products; users_safe view ready")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--num-users", type=int, default=10_000)
    parser.add_argument("--num-products", type=int, default=None,
                         help="defaults to max(100, num_users // 20)")
    args = parser.parse_args()

    num_products = args.num_products or max(100, args.num_users // 20)
    rng = random.Random(42)

    users = make_users(args.num_users)
    products = make_products(num_products, rng)

    seed_postgres(users, products)
    seed_mongo(users, products)


if __name__ == "__main__":
    main()
