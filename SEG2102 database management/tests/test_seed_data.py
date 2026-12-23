"""Offline unit tests for dbinjection.seed_data schema restoration and safety guards."""
import ast
import math
import re
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from dbinjection import config, seed_data as sd


def _find_package_module(candidates: tuple[str, ...]) -> Path | None:
    pkg_dir = Path(sd.__file__).resolve().parent
    for rel in candidates:
        candidate = pkg_dir / rel
        if candidate.is_file():
            return candidate
    return None


def _extract_string_literals(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    literals: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            literals.append(node.value)
    return literals


def _render_sql(obj) -> str:
    if hasattr(obj, "as_string"):
        try:
            return obj.as_string(None)
        except TypeError:
            return obj.as_string()
    return str(obj)


class TestDatasetCompatibility(unittest.TestCase):
    def test_dataset_scales_and_default_product_count(self):
        self.assertEqual(sd.DATASET_SCALES, (1_000, 10_000, 100_000))
        self.assertEqual(sd.default_product_count(1_000), 100)
        self.assertEqual(sd.default_product_count(10_000), 500)
        self.assertEqual(sd.default_product_count(100_000), 5_000)
        self.assertEqual(sd.default_product_count(50), 100)
        self.assertEqual(sd.default_product_count(2_020), 101)

    def test_cli_supports_num_users_and_legacy_users_alias(self):
        args_primary = sd.parse_args(["--num-users", "10000"])
        self.assertEqual(args_primary.num_users, 10_000)
        self.assertIsNone(args_primary.products)

        args_alias = sd.parse_args(["--users", "1000"])
        self.assertEqual(args_alias.num_users, 1_000)

        args_override = sd.parse_args(["--num-users", "1000", "--products", "250"])
        self.assertEqual(args_override.num_users, 1_000)
        self.assertEqual(args_override.products, 250)

    def test_deterministic_users_and_credentials(self):
        users_a = sd.generate_users(num_users=25, seed=42)
        users_b = sd.generate_users(num_users=25, seed=42)
        self.assertEqual(users_a, users_b)
        self.assertEqual(len(users_a), 25)

        admin = users_a[0]
        user_1 = users_a[1]
        self.assertEqual(admin["id"], 1)
        self.assertEqual(admin["username"], "admin")
        self.assertEqual(admin["password"], sd.DEFAULT_ADMIN_PASSWORD)
        self.assertEqual(admin["role"], "admin")

        self.assertEqual(user_1["id"], 2)
        self.assertEqual(user_1["username"], "user_1")
        self.assertEqual(user_1["password"], f"{sd.DEFAULT_USER_PASSWORD_PREFIX}1")
        self.assertEqual(user_1["role"], "user")

        for u in users_a:
            self.assertNotIn("uid", u)
            self.assertNotIn("password_hash", u)
            self.assertTrue(u["password"])

    def test_deterministic_products_naming_convention(self):
        products_a = sd.generate_products(num_products=100, seed=42)
        products_b = sd.generate_products(num_products=100, seed=42)
        products_other = sd.generate_products(num_products=100, seed=99)

        self.assertEqual(products_a, products_b)
        self.assertNotEqual(products_a, products_other)
        self.assertEqual(
            [p["name"] for p in products_a[:5]],
            ["Product 0", "Product 1", "Product 2", "Product 3", "Product 4"],
        )
        self.assertEqual(products_a[-1]["name"], "Product 99")
        for p in products_a:
            self.assertTrue(math.isfinite(p["price"]))
            self.assertGreaterEqual(p["price"], 0.0)

    def test_pg_and_mongo_fixture_projections(self):
        users = sd.generate_users(num_users=5, seed=42)
        pg_rows = sd.to_pg_user_rows(users)
        self.assertEqual(len(pg_rows), 5)
        self.assertEqual(
            sd.PG_USERS_COLUMNS, ("id", "username", "password", "email", "role")
        )
        self.assertEqual(len(pg_rows[0]), len(sd.PG_USERS_COLUMNS))
        self.assertEqual(pg_rows[0][0], 1)
        self.assertEqual(pg_rows[0][1], "admin")
        self.assertEqual(pg_rows[0][2], sd.DEFAULT_ADMIN_PASSWORD)

        mongo_docs = sd.to_mongo_user_docs(users)
        self.assertEqual(
            sd.MONGO_USERS_FIELDS, ("uid", "username", "password", "email", "role")
        )
        for doc in mongo_docs:
            self.assertEqual(set(doc.keys()), set(sd.MONGO_USERS_FIELDS))
            self.assertNotIn("id", doc)
            self.assertNotIn("password_hash", doc)
        self.assertEqual(mongo_docs[0]["uid"], 1)
        self.assertEqual(mongo_docs[0]["username"], "admin")
        self.assertEqual(mongo_docs[1]["uid"], 2)
        self.assertEqual(mongo_docs[1]["username"], "user_1")

    def test_large_scale_generation_uniqueness(self):
        users = sd.generate_users(num_users=100_000, seed=42)
        products = sd.generate_products(num_users=100_000, seed=42)
        self.assertEqual(len(users), 100_000)
        self.assertEqual(len(products), 5_000)
        self.assertEqual(len({u["username"] for u in users}), 100_000)
        self.assertEqual(users[0]["username"], "admin")
        self.assertEqual(users[1]["username"], "user_1")
        self.assertEqual(products[0]["name"], "Product 0")
        self.assertEqual(products[-1]["name"], "Product 4999")

    def test_invalid_counts_rejected(self):
        for bad in (0, -1, True, "abc"):
            with self.assertRaises(ValueError):
                sd.generate_users(num_users=bad)
            with self.assertRaises(ValueError):
                sd.generate_products(num_products=bad)
            with self.assertRaises(ValueError):
                sd.default_product_count(bad)


class TestDatabaseSeedingMocked(unittest.TestCase):
    def _real_targets(self):
        return (
            patch.object(config, "PG_ADMIN_PASSWORD", "local-admin-pw"),
            patch.object(config, "PG_FULL_PASSWORD", "local-full-pw"),
            patch.object(config, "PG_HARDENED_PASSWORD", "local-hardened-pw"),
        )

    def test_seed_postgres_creates_id_password_schema_and_migrates_legacy(self):
        p1, p2, p3 = self._real_targets()
        with p1, p2, p3:
            targets = sd.validate_lab_targets(require_real_passwords=True)
            users = sd.generate_users(num_users=3, seed=42)
            products = sd.generate_products(num_products=4, seed=42)

            conn = MagicMock()
            cur = MagicMock()
            cur.fetchone.side_effect = [
                ("dbinjection_lab",),         # current_database()
                ("public.users_id_seq",),     # pg_get_serial_sequence('public.users', 'id')
                ("public.products_id_seq",),  # pg_get_serial_sequence('public.products', 'id')
                None,                         # pg_roles check full_role
                (1,),                         # pg_roles check hardened_role
            ]
            # Simulate pre-existing Phase 2D.2 schema (uid + password_hash).
            cur.fetchall.return_value = [
                ("uid",),
                ("username",),
                ("password_hash",),
                ("email",),
                ("role",),
            ]
            conn.cursor.return_value.__enter__.return_value = cur

            with patch.object(sd.psycopg, "connect", return_value=conn):
                sd.seed_postgres(targets, users, products)

            executed_sql = [
                _render_sql(call.args[0]) for call in cur.execute.call_args_list if call.args
            ]
            self.assertTrue(any("DROP TABLE public.users" in s for s in executed_sql))
            users_ddl = next(
                s for s in executed_sql if "CREATE TABLE IF NOT EXISTS public.users" in s
            )
            self.assertIn("id INTEGER", users_ddl)
            self.assertIn("password TEXT", users_ddl)
            self.assertNotIn("password_hash", users_ddl)
            self.assertNotIn("uid INTEGER", users_ddl)
            self.assertTrue(any("setval(" in s and '"public"."users"' in s for s in executed_sql))
            self.assertTrue(any("setval(" in s and '"public"."products"' in s for s in executed_sql))

            user_insert_sql, user_batch = cur.executemany.call_args_list[0].args
            self.assertIn("(id, username, password, email, role)", user_insert_sql)
            self.assertNotIn("password_hash", user_insert_sql)
            self.assertEqual(user_batch[0][1], "admin")
            self.assertEqual(user_batch[1][1], "user_1")

            product_insert_sql, product_batch = cur.executemany.call_args_list[1].args
            self.assertIn("public.products", product_insert_sql)
            self.assertEqual(product_batch[0][1], "Product 0")
            self.assertEqual(product_batch[1][1], "Product 1")
            conn.close.assert_called_once()

    def test_seed_postgres_preserves_compatible_users_table_and_batches(self):
        p1, p2, p3 = self._real_targets()
        with p1, p2, p3:
            targets = sd.validate_lab_targets(require_real_passwords=True)
            users = sd.generate_users(num_users=sd.BATCH_SIZE + 1, seed=42)
            products = sd.generate_products(num_products=2, seed=42)

            conn = MagicMock()
            cur = MagicMock()
            cur.fetchone.side_effect = [
                ("dbinjection_lab",),
                None,
                None,
                (1,),
                (1,),
            ]
            cur.fetchall.return_value = [(col,) for col in sd.PG_USERS_COLUMNS]
            conn.cursor.return_value.__enter__.return_value = cur

            with patch.object(sd.psycopg, "connect", return_value=conn):
                sd.seed_postgres(targets, users, products)

            executed_sql = [
                _render_sql(call.args[0]) for call in cur.execute.call_args_list if call.args
            ]
            self.assertFalse(any("DROP TABLE public.users" in s for s in executed_sql))
            # 5,001 users => 2 batches, plus 1 product batch => 3 executemany calls.
            self.assertEqual(cur.executemany.call_count, 3)
            self.assertEqual(len(cur.executemany.call_args_list[0].args[1]), sd.BATCH_SIZE)
            self.assertEqual(len(cur.executemany.call_args_list[1].args[1]), 1)
            conn.close.assert_called_once()

    def test_seed_postgres_aborts_on_wrong_database(self):
        p1, p2, p3 = self._real_targets()
        with p1, p2, p3:
            targets = sd.validate_lab_targets(require_real_passwords=True)
            conn = MagicMock()
            cur = MagicMock()
            cur.fetchone.return_value = ("production",)
            conn.cursor.return_value.__enter__.return_value = cur
            with patch.object(sd.psycopg, "connect", return_value=conn):
                with self.assertRaises(RuntimeError):
                    sd.seed_postgres(targets, sd.generate_users(2), sd.generate_products(2))
            conn.close.assert_called_once()

    def test_seed_mongo_creates_users_safe_as_projection_view(self):
        p1, p2, p3 = self._real_targets()
        with p1, p2, p3:
            targets = sd.validate_lab_targets(require_real_passwords=True)
            users = sd.generate_users(num_users=3, seed=42)
            products = sd.generate_products(num_products=4, seed=42)

            client = MagicMock()
            db = MagicMock()
            db.name = targets["mongo_db"]
            # Simulate an old Phase 2D.2 users_safe collection that must be replaced by a view.
            db.list_collection_names.return_value = ["users", "users_safe", "products"]
            client.__getitem__.return_value = db

            with patch.object(sd, "MongoClient", return_value=client):
                sd.seed_mongo(targets, users, products)

            inserted_users = db.users.insert_many.call_args.args[0]
            self.assertEqual(inserted_users[0]["uid"], 1)
            self.assertEqual(inserted_users[0]["username"], "admin")
            self.assertIn("password", inserted_users[0])
            self.assertNotIn("password_hash", inserted_users[0])

            inserted_products = db.products.insert_many.call_args.args[0]
            self.assertEqual(inserted_products[0]["name"], "Product 0")

            # users_safe must never be written to or indexed directly.
            db.users_safe.insert_many.assert_not_called()
            db.users_safe.delete_many.assert_not_called()
            db.users_safe.create_index.assert_not_called()

            db.drop_collection.assert_called_once_with("users_safe")
            db.create_collection.assert_called_once_with(
                "users_safe",
                viewOn="users",
                pipeline=[{"$project": {"password": 0}}],
            )
            client.close.assert_called_once()

    def test_users_safe_projection_excludes_password_only(self):
        docs = sd.to_mongo_user_docs(sd.generate_users(num_users=3, seed=42))
        projection = sd.USERS_SAFE_VIEW_PIPELINE[0]["$project"]
        self.assertEqual(projection, {"password": 0})
        projected = [
            {k: v for k, v in doc.items() if projection.get(k, 1) != 0}
            for doc in docs
        ]
        for orig, view_doc in zip(docs, projected):
            self.assertNotIn("password", view_doc)
            self.assertEqual(view_doc["uid"], orig["uid"])
            self.assertEqual(view_doc["username"], orig["username"])
            self.assertEqual(view_doc["email"], orig["email"])
            self.assertEqual(view_doc["role"], orig["role"])

    def test_seed_mongo_aborts_on_wrong_database(self):
        p1, p2, p3 = self._real_targets()
        with p1, p2, p3:
            targets = sd.validate_lab_targets(require_real_passwords=True)
            client = MagicMock()
            db = MagicMock()
            db.name = "production"
            client.__getitem__.return_value = db
            with patch.object(sd, "MongoClient", return_value=client):
                with self.assertRaises(RuntimeError):
                    sd.seed_mongo(targets, sd.generate_users(2), sd.generate_products(2))
            client.close.assert_called_once()


class TestSafetyAndReadinessGuards(unittest.TestCase):
    def test_lab_db_allowlist_and_denylist(self):
        for allowed in (
            "dbinjection_lab",
            "dbinjection",
            "dbinjection_test",
            "dbinjection_local_lab",
            "dbinjection_ci_test",
        ):
            self.assertEqual(sd.validate_lab_db_name(allowed), allowed)

        for blocked in (
            "",
            "postgres",
            "template0",
            "template1",
            "admin",
            "config",
            "local",
            "prod",
            "production",
            "staging",
            "test",
            "company_lab",
            "dbinjection_prod",
            "dbinjection_lab;DROP",
        ):
            with self.assertRaises(ValueError):
                sd.validate_lab_db_name(blocked)

    def test_validate_lab_targets_rejects_placeholders_and_duplicate_roles(self):
        with patch.object(config, "PG_ADMIN_PASSWORD", "replace-with-local-admin-password"):
            with self.assertRaises(ValueError):
                sd.validate_lab_targets(require_real_passwords=True)

        with patch.object(config, "PG_ADMIN_PASSWORD", "local-admin-pw"), patch.object(
            config, "PG_FULL_PASSWORD", "local-full-pw"
        ), patch.object(config, "PG_HARDENED_PASSWORD", "local-hardened-pw"), patch.object(
            config, "PG_HARDENED_USER", config.PG_FULL_USER
        ):
            with self.assertRaises(ValueError):
                sd.validate_lab_targets(require_real_passwords=True)

    def test_safe_role_ddl_and_least_privilege_grants(self):
        for bad_role in ("", "1bad", "lab;drop", "lab-full", 'lab"full', "a" * 64):
            with self.assertRaises(ValueError):
                sd.validate_pg_identifier(bad_role, "role")

        role_sql = sd.compose_pg_role_upsert_sql(
            "lab_full", "p'w; DROP TABLE users;--", exists=False
        )
        rendered_role = _render_sql(role_sql)
        self.assertIn('"lab_full"', rendered_role)
        self.assertIn("'p''w; DROP TABLE users;--'", rendered_role)
        self.assertIn(
            "NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION",
            rendered_role,
        )

        grants = sd.compose_pg_grant_statements(
            "dbinjection_lab",
            "lab_admin",
            "lab_full",
            "lab_hardened",
            statement_timeout_ms=5000,
            lock_timeout_ms=2000,
        )
        rendered = [_render_sql(g) for g in grants]
        self.assertEqual(len(grants), 19)
        self.assertTrue(any('REVOKE ALL ON DATABASE "dbinjection_lab" FROM PUBLIC' in r for r in rendered))
        self.assertTrue(any('GRANT UPDATE ("email") ON TABLE "public"."users" TO "lab_hardened"' in r for r in rendered))
        self.assertFalse(any("INSERT" in r and '"lab_hardened"' in r for r in rendered))
        self.assertFalse(any("DELETE" in r and '"lab_hardened"' in r for r in rendered))
        self.assertTrue(any('ALTER ROLE "lab_hardened" SET statement_timeout = \'5000ms\'' in r for r in rendered))
        self.assertTrue(any('ALTER ROLE "lab_hardened" SET lock_timeout = \'2000ms\'' in r for r in rendered))

    def test_dry_run_and_check_target_cli(self):
        mock_config = {
            "PG_DB": "dbinjection_lab",
            "MONGO_DB": "dbinjection_lab",
            "PG_ADMIN_USER": "lab_admin",
            "PG_ADMIN_PASSWORD": "replace-with-local-admin-password",
            "PG_FULL_USER": "lab_full",
            "PG_FULL_PASSWORD": "replace-with-local-full-password",
            "PG_HARDENED_USER": "lab_hardened",
            "PG_HARDENED_PASSWORD": "replace-with-local-hardened-password",
            "PG_DSN_ADMIN": "postgresql://lab_admin:replace-with-local-admin-password@127.0.0.1:5432/dbinjection_lab",
            "PG_DSN_FULL": "postgresql://lab_full:replace-with-local-full-password@127.0.0.1:5432/dbinjection_lab",
            "PG_DSN_HARDENED": "postgresql://lab_hardened:replace-with-local-hardened-password@127.0.0.1:5432/dbinjection_lab",
            "MONGO_URI": "mongodb://127.0.0.1:27017/dbinjection_lab",
            "PG_STATEMENT_TIMEOUT_MS": 5000,
            "PG_LOCK_TIMEOUT_MS": 2000,
        }
        with patch.multiple(config, **mock_config):
            self.assertEqual(sd.main(["--check-target"]), 0)
            self.assertEqual(sd.main(["--dry-run", "--num-users", "10"]), 0)
            with self.assertRaises(ValueError):
                sd.validate_lab_targets(require_real_passwords=True)

    def test_wait_for_postgres_and_mongo_poll_until_ready(self):
        good_conn = MagicMock()
        good_cur = MagicMock()
        good_cur.fetchone.return_value = (1,)
        good_conn.cursor.return_value.__enter__.return_value = good_cur

        with patch.object(
            sd.psycopg, "connect", side_effect=[ConnectionRefusedError("starting"), good_conn]
        ) as pg_connect, patch.object(sd.time, "sleep") as sleep_mock:
            sd.wait_for_postgres(config.PG_DSN_ADMIN, timeout_s=5, interval_s=0.1)
            self.assertEqual(pg_connect.call_count, 2)
            self.assertEqual(sleep_mock.call_count, 1)
            good_conn.close.assert_called_once()

        bad_client = MagicMock()
        bad_client.admin.command.side_effect = RuntimeError("down")
        with patch.object(sd, "MongoClient", return_value=bad_client), patch.object(
            sd.time, "monotonic", side_effect=[0.0, 0.5, 2.0, 2.1]
        ), patch.object(sd.time, "sleep"):
            with self.assertRaises(TimeoutError):
                sd.wait_for_mongo(config.MONGO_URI, timeout_s=1, interval_s=0.1)
        bad_client.close.assert_called()


class TestExistingModuleFixtureCompatibility(unittest.TestCase):
    """Cross-check generated fixtures against existing handlers, payloads, and verification modules."""

    def test_handlers_column_and_view_references(self):
        handlers_path = _find_package_module(("handlers.py", "handlers/__init__.py"))
        if handlers_path is None:
            self.skipTest("dbinjection/handlers.py not found at default path")

        literals = _extract_string_literals(handlers_path)
        combined = "\n".join(literals)
        self.assertNotRegex(
            combined,
            r"\bpassword_hash\b",
            "handlers reference stale 'password_hash' instead of 'password'.",
        )
        users = sd.generate_users(num_users=10, seed=42)
        products = sd.generate_products(num_products=100, seed=42)
        pg_row_map = dict(zip(sd.PG_USERS_COLUMNS, sd.to_pg_user_rows(users)[0]))
        mongo_doc = sd.to_mongo_user_docs(users)[0]

        for col in ("id", "username", "password", "email", "role"):
            self.assertIn(col, pg_row_map)
        for field in ("uid", "username", "password", "email", "role"):
            self.assertIn(field, mongo_doc)
        self.assertEqual(products[0]["name"], "Product 0")

    def test_payloads_reference_seeded_users_and_products(self):
        payloads_path = _find_package_module(("payloads.py", "payloads/__init__.py"))
        if payloads_path is None:
            self.skipTest("dbinjection/payloads.py not found at default path")

        users = sd.generate_users(num_users=sd.DATASET_SCALES[0], seed=42)
        products = sd.generate_products(num_users=sd.DATASET_SCALES[0], seed=42)
        usernames = {u["username"] for u in users}
        product_names = {p["name"] for p in products}

        for text in _extract_string_literals(payloads_path):
            stripped = text.strip()
            if stripped in ("admin", "user_1"):
                self.assertIn(stripped, usernames)
            match = re.fullmatch(r"Product (\d+)", stripped)
            if match and int(match.group(1)) < sd.DEFAULT_PRODUCT_MIN:
                self.assertIn(stripped, product_names)

    def test_verification_module_references_compatible_fixtures(self):
        verify_path = _find_package_module(
            ("verification.py", "verify.py", "evaluator.py", "eval.py")
        )
        if verify_path is None:
            self.skipTest(
                "Verification module not found at default paths "
                "(verification.py, verify.py, evaluator.py, eval.py)"
            )

        users = sd.generate_users(num_users=sd.DATASET_SCALES[0], seed=42)
        products = sd.generate_products(num_users=sd.DATASET_SCALES[0], seed=42)
        usernames = {u["username"] for u in users}
        product_names = {p["name"] for p in products}
        literals = _extract_string_literals(verify_path)

        self.assertNotIn("password_hash", literals)
        for text in literals:
            stripped = text.strip()
            if stripped in ("admin", "user_1"):
                self.assertIn(stripped, usernames)
            match = re.fullmatch(r"Product (\d+)", stripped)
            if match and int(match.group(1)) < sd.DEFAULT_PRODUCT_MIN:
                self.assertIn(stripped, product_names)

    def test_seeded_admin_credentials_match_legit_login_fixtures(self):
        from dbinjection import payloads

        ids = {"sql": 2, "nosql": 2}
        total_cases = sum(
            len(payloads.payload_list(db_kind, operation, ids))
            for db_kind in ("sql", "nosql")
            for operation in ("login", "search", "lookup", "profile")
        )
        self.assertEqual(total_cases, 35)

        users = sd.generate_users(num_users=sd.DATASET_SCALES[0], seed=42)
        pg_by_user = {
            row[1]: dict(zip(sd.PG_USERS_COLUMNS, row))
            for row in sd.to_pg_user_rows(users)
        }
        mongo_by_user = {doc["username"]: doc for doc in sd.to_mongo_user_docs(users)}

        self.assertIn("admin", pg_by_user)
        self.assertIn("admin", mongo_by_user)
        pg_admin = pg_by_user["admin"]
        mongo_admin = mongo_by_user["admin"]
        self.assertEqual(pg_admin["role"], "admin")
        self.assertEqual(mongo_admin["role"], "admin")

        fixture_map = {
            entry[0]: entry
            for db_kind in ("sql", "nosql")
            for entry in payloads.payload_list(db_kind, "login", ids)
        }
        for name in ("sql_login_legit_admin", "nosql_login_legit_admin"):
            self.assertIn(name, fixture_map)
            _, _, args, is_benign, expected_status, _ = fixture_map[name]
            self.assertTrue(is_benign)
            self.assertEqual(expected_status, "ok")
            username, password = args
            self.assertEqual(username, pg_admin["username"])
            self.assertEqual(password, pg_admin["password"])
            self.assertEqual(username, mongo_admin["username"])
            self.assertEqual(password, mongo_admin["password"])

        self.assertEqual(
            fixture_map["sql_login_legit_admin"][2],
            fixture_map["nosql_login_legit_admin"][2],
        )

    def test_legit_admin_login_fixtures_succeed_across_all_configs(self):
        from dbinjection import handlers, payloads

        login_sql_re = re.compile(
            r"^SELECT id, username, role FROM users "
            r"WHERE username = '([^']*)' AND password = '([^']*)'$"
        )

        class _FakePgCursor:
            def __init__(self, rows):
                self._rows = rows
                self._result = None

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def execute(self, query, params=None):
                if params is not None:
                    if query != (
                        "SELECT id, username, role FROM users "
                        "WHERE username = %s AND password = %s"
                    ):
                        raise AssertionError(f"Unexpected parameterized SQL: {query!r}")
                    username, password = params
                else:
                    match = login_sql_re.fullmatch(query)
                    if match is None:
                        raise AssertionError(f"Unexpected SQL: {query!r}")
                    username, password = match.groups()
                self._result = next(
                    (
                        (r[0], r[1], r[4])
                        for r in self._rows
                        if r[1] == username and r[2] == password
                    ),
                    None,
                )

            def fetchone(self):
                return self._result

        class _FakePgConn:
            def __init__(self, rows):
                self._rows = rows

            def cursor(self):
                return _FakePgCursor(self._rows)

            def commit(self):
                pass

            def rollback(self):
                pass

        class _FakeMongoCol:
            def __init__(self, docs):
                self._docs = docs

            def find_one(self, query):
                for doc in self._docs:
                    if all(doc.get(k) == v for k, v in query.items()):
                        return dict(doc)
                return None

        users = sd.generate_users(num_users=10, seed=42)
        pg_conn = _FakePgConn(sd.to_pg_user_rows(users))
        mongo_col = _FakeMongoCol(sd.to_mongo_user_docs(users))
        ids = {"sql": 2, "nosql": 2}

        checked_names = {
            "sql_login_legit_admin",
            "sql_login_legit_wrong_password",
            "sql_login_legit_ghost_user",
            "nosql_login_legit_admin",
            "nosql_login_legit_wrong_password",
            "nosql_login_legit_ghost_user",
        }
        seen = set()

        for db_kind, registry, handle, id_key in (
            ("sql", handlers.PG_REGISTRY, pg_conn, "id"),
            ("nosql", handlers.MONGO_REGISTRY, mongo_col, "uid"),
        ):
            for name, _, args, is_benign, expected_status, _ in payloads.payload_list(
                db_kind, "login", ids
            ):
                if name not in checked_names:
                    continue
                self.assertTrue(is_benign)
                seen.add(name)
                for cfg in ("a", "b", "c", "d"):
                    res = registry[("login", cfg)](handle, *args)
                    self.assertEqual(
                        res["status"],
                        expected_status,
                        f"{name} under {db_kind}/{cfg} returned {res!r}",
                    )
                    if expected_status == "ok":
                        self.assertEqual(
                            res["data"],
                            {id_key: 1, "username": "admin", "role": "admin"},
                        )
                    else:
                        self.assertIsNone(res["data"])

        self.assertEqual(seen, checked_names)


if __name__ == "__main__":
    unittest.main()