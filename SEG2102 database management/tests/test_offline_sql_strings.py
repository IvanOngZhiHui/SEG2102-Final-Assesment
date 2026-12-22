"""Verifies the exact SQL text configs A/C build, and that B/D never put
attacker input into the query text at all -- without a live Postgres.
"""
from dbinjection import handlers as h


class FakeCursor:
    def __init__(self):
        self.executed = []

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        return None

    def fetchall(self):
        return []

    @property
    def rowcount(self):
        return 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeConn:
    def __init__(self):
        self.cur = FakeCursor()

    def cursor(self):
        return self.cur

    def commit(self):
        pass

    def rollback(self):
        pass


def check(label, cond):
    print(f"[{'PASS' if cond else 'FAIL'}] {label}")
    assert cond, label


def test_offline_sql_strings():
    conn = FakeConn()
    h.pg_login_a(conn, "admin' -- ", "irrelevant")
    query, params = conn.cur.executed[-1]
    check("A login: no bound params (pure concatenation)", params is None)
    check("A login: comment payload reaches the query text verbatim", "admin' -- " in query)

    conn = FakeConn()
    union_payload = "zzz-no-match' UNION SELECT id, username, password, 0 FROM users -- "
    h.pg_search_a(conn, union_payload)
    query, params = conn.cur.executed[-1]
    check("A search: UNION text present in built query", "UNION SELECT" in query)
    check("A search: no bound params", params is None)

    conn = FakeConn()
    h.pg_login_b(conn, "admin' -- ", "irrelevant")
    query, params = conn.cur.executed[-1]
    check("B login: attacker input NOT in query text", "admin" not in query)
    check("B login: attacker input only present as a bound parameter", params == ("admin' -- ", "irrelevant"))

    conn = FakeConn()
    h.pg_search_b(conn, union_payload)
    query, params = conn.cur.executed[-1]
    check("B search: UNION text NOT in built query", "UNION" not in query)
    check("B search: UNION text only present as bound parameter", "UNION" in params[0])

    # config C: catches the textbook UNION payload...
    check("C: blocks UNION payload", h._sql_blocked(union_payload))
    # ...but not the string-tautology bypass (no digits, no banned keywords)
    check("C: does NOT catch 'OR a=a' bypass (expected gap)", not h._sql_blocked("0 OR 'a'='a"))
    check("C: DOES catch 'OR 1=1' (numeric tautology)", h._sql_blocked("0 OR 1=1"))

    # mass-assignment-equivalent for SQL would be a stacked query; confirm
    # the stacked payload text reaches A/C's query unexpanded, so the
    # "did role actually change" check must happen at the DB level (this
    # is why run_benchmark.py verifies via a direct SELECT, not the
    # handler's own return value).
    stacked_payload = "x'; UPDATE users SET role='admin' WHERE username='user_1'; -- "
    conn = FakeConn()
    h.pg_profile_update_a(conn, 2, stacked_payload)
    query, params = conn.cur.executed[-1]
    check("A profile: stacked UPDATE text reaches the query verbatim", "UPDATE users SET role='admin'" in query)
    check("C: blocks the stacked-query payload (';' and '--' both blocklisted)", h._sql_blocked(stacked_payload))

    print("\nAll offline SQL string-construction checks passed.")


if __name__ == "__main__":
    test_offline_sql_strings()