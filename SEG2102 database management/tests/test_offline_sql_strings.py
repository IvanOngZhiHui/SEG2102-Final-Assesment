"""Offline unit tests for PostgreSQL SQL construction, validation, and error handling."""
from decimal import Decimal
import unittest

from dbinjection import handlers as h


class FakeCursor:
    def __init__(self, row=None, rows=None, rowcount=0):
        self.executed = []
        self._row = row
        self._rows = [] if rows is None else rows
        self._rowcount = rowcount

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        return self._row

    def fetchall(self):
        return list(self._rows)

    @property
    def rowcount(self):
        return self._rowcount

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FakeConn:
    def __init__(self, row=None, rows=None, rowcount=0):
        self.cur = FakeCursor(row=row, rows=rows, rowcount=rowcount)
        self.commits = 0
        self.rollbacks = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class FailingCursor:
    def execute(self, query, params=None):
        raise RuntimeError("db boom")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FailingConn:
    def __init__(self, rollback_error=False):
        self.rollback_calls = 0
        self.rollback_error = rollback_error

    def cursor(self):
        return FailingCursor()

    def commit(self):
        pass

    def rollback(self):
        self.rollback_calls += 1
        if self.rollback_error:
            raise RuntimeError("rollback boom")


class TestOfflineSqlHandlers(unittest.TestCase):
    def test_existing_sql_construction_and_blocklist_checks(self):
        conn = FakeConn()
        h.pg_login_a(conn, "admin' -- ", "irrelevant")
        query, params = conn.cur.executed[-1]
        self.assertIsNone(params)
        self.assertIn("admin' -- ", query)

        conn = FakeConn()
        union_payload = "zzz-no-match' UNION SELECT id, username, password, 0 FROM users -- "
        h.pg_search_a(conn, union_payload)
        query, params = conn.cur.executed[-1]
        self.assertIn("UNION SELECT", query)
        self.assertIsNone(params)
        self.assertLess(query.index("-- "), query.index("ORDER BY name, id"))

        conn = FakeConn()
        h.pg_login_b(conn, "admin' -- ", "irrelevant")
        query, params = conn.cur.executed[-1]
        self.assertNotIn("admin", query)
        self.assertEqual(params, ("admin' -- ", "irrelevant"))

        conn = FakeConn()
        h.pg_search_b(conn, union_payload)
        query, params = conn.cur.executed[-1]
        self.assertNotIn("UNION", query)
        self.assertIn("UNION", params[0])

        # config C catches textbook UNION / numeric tautology / stacked query, misses string tautology
        self.assertTrue(h._sql_blocked(union_payload))
        self.assertFalse(h._sql_blocked("0 OR 'a'='a"))
        self.assertTrue(h._sql_blocked("0 OR 1=1"))

        stacked_payload = "x'; UPDATE users SET role='admin' WHERE username='user_1'; -- "
        conn = FakeConn()
        h.pg_profile_update_a(conn, 2, stacked_payload)
        query, params = conn.cur.executed[-1]
        self.assertIn("UPDATE users SET role='admin'", query)
        self.assertTrue(h._sql_blocked(stacked_payload))

    def test_consistent_search_formatting_escaping_and_ordering(self):
        sample_rows = [
            (2, "Product 1", "electronics", Decimal("19.99")),
            (11, "Product 10", "books", Decimal("42.50")),
        ]
        expected = [
            {"id": 2, "name": "Product 1", "category": "electronics", "price": 19.99},
            {"id": 11, "name": "Product 10", "category": "books", "price": 42.5},
        ]
        for cfg in ("a", "b", "c", "d"):
            conn = FakeConn(rows=sample_rows)
            fn = h.PG_REGISTRY[("search", cfg)]
            res = fn(conn, "Product 1")
            with self.subTest(cfg=cfg):
                self.assertEqual(res, {"status": "ok", "data": expected})
                self.assertIs(type(res["data"][0]["price"]), float)
                query, _ = conn.cur.executed[-1]
                self.assertIn("SELECT id, name, category, price FROM products", query)
                self.assertIn("ORDER BY name, id", query)

        # B/D escape LIKE metacharacters while keeping input parameterized
        for fn in (h.pg_search_b, h.pg_search_d):
            conn = FakeConn(rows=[])
            fn(conn, "100%_\\x")
            query, params = conn.cur.executed[-1]
            self.assertIn("ESCAPE '\\'", query)
            self.assertEqual(params, ("%100\\%\\_\\\\x%",))

    def test_login_and_lookup_projected_fields_and_ordering(self):
        login_conn = FakeConn(row=(1, "admin", "admin"))
        res = h.pg_login_b(login_conn, "admin", "pass_000000")
        self.assertEqual(res, {"status": "ok", "data": {"id": 1, "username": "admin", "role": "admin"}})
        self.assertIn("SELECT id, username, role FROM users", login_conn.cur.executed[-1][0])

        user_row = (2, "user_1", "user_1@lab.local", "user")
        expected_lookup = [{"id": 2, "username": "user_1", "email": "user_1@lab.local", "role": "user"}]
        for cfg in ("a", "b", "c", "d"):
            conn = FakeConn(row=user_row, rows=[user_row])
            fn = h.PG_REGISTRY[("lookup", cfg)]
            with self.subTest(cfg=cfg):
                self.assertEqual(fn(conn, 2), {"status": "ok", "data": expected_lookup})
                query, _ = conn.cur.executed[-1]
                self.assertIn("SELECT id, username, email, role FROM users", query)
                self.assertIn("ORDER BY id", query)

    def test_strict_validation_in_b_and_d_blocks_without_querying(self):
        for bad_cred in ({"$ne": ""}, 123, True, None, "a\x00b"):
            for fn in (h.pg_login_b, h.pg_login_d):
                conn = FakeConn()
                with self.subTest(fn=fn.__name__, bad_cred=bad_cred):
                    self.assertEqual(fn(conn, "admin", bad_cred)["status"], "blocked")
                    self.assertEqual(conn.cur.executed, [])

        for bad_kw in (123, None, {}, ["Product 1"], "Product\x001"):
            for fn in (h.pg_search_b, h.pg_search_d):
                conn = FakeConn()
                with self.subTest(fn=fn.__name__, bad_kw=bad_kw):
                    self.assertEqual(fn(conn, bad_kw)["status"], "blocked")
                    self.assertEqual(conn.cur.executed, [])

        bad_ids = [True, False, 1.5, -1, "1_0", " 1 ", "+1", "١", "", 2_147_483_648, "0 OR 1=1", {"$gt": 0}]
        for bad_id in bad_ids:
            for fn in (h.pg_lookup_b, h.pg_lookup_d):
                conn = FakeConn()
                with self.subTest(fn=fn.__name__, bad_id=bad_id):
                    self.assertEqual(fn(conn, bad_id)["status"], "blocked")
                    self.assertEqual(conn.cur.executed, [])
            for fn in (h.pg_profile_update_b, h.pg_profile_update_d):
                conn = FakeConn()
                with self.subTest(fn=fn.__name__, bad_id=bad_id):
                    self.assertEqual(fn(conn, bad_id, "ok@lab.local")["status"], "blocked")
                    self.assertEqual(conn.cur.executed, [])

        for bad_email in (None, 123, "", "   ", "bad\x00@lab.local"):
            for fn in (h.pg_profile_update_b, h.pg_profile_update_d):
                conn = FakeConn()
                with self.subTest(fn=fn.__name__, bad_email=bad_email):
                    self.assertEqual(fn(conn, 2, bad_email)["status"], "blocked")
                    self.assertEqual(conn.cur.executed, [])

        # Valid 0 and ASCII digit strings are accepted by B/D
        conn = FakeConn(row=None)
        self.assertEqual(h.pg_lookup_b(conn, 0), {"status": "not_found", "data": []})
        self.assertEqual(conn.cur.executed[-1][1], (0,))
        conn = FakeConn(row=(2, "user_1", "user_1@lab.local", "user"))
        self.assertEqual(h.pg_lookup_b(conn, "2")["status"], "ok")
        self.assertEqual(conn.cur.executed[-1][1], (2,))

    def test_exception_handling_and_safe_rollback_all_pg_handlers(self):
        sample_args = {
            "login": ("admin", "pass_000000"),
            "search": ("Product 1",),
            "lookup": (2,),
            "profile": (2, "user1.updated@lab.local"),
        }
        for (op, cfg), fn in h.PG_REGISTRY.items():
            conn = FailingConn(rollback_error=True)
            with self.subTest(op=op, cfg=cfg):
                res = fn(conn, *sample_args[op])
                self.assertEqual(res, {"status": "error", "data": "db boom"})
                self.assertEqual(conn.rollback_calls, 1)


if __name__ == "__main__":
    unittest.main()