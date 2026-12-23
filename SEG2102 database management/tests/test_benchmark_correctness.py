"""Targeted offline tests for benchmark correctness fixes."""
import csv
import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

from dbinjection import backends as backends_mod
from dbinjection import config
from dbinjection import metrics
from dbinjection import performance_benchmark as pb
from dbinjection import security_benchmark as sb


class _FakeCursor:
    def __init__(self, state_store):
        self.state_store = state_store
        self._res = []
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        if "FROM users" in sql:
            u = self.state_store["sql_user"]
            self._res = [(u["id"], u["username"], u["password"], u["email"], u["role"])]
            self.rowcount = 1
        elif "SELECT name FROM products" in sql:
            self._res = [(r["name"],) for r in self.state_store["sql_products"]]
            self.rowcount = len(self._res)
        elif "UPDATE users" in sql:
            if self.state_store.get("fail_sql_restore"):
                raise RuntimeError("sql restore boom")
            if self.state_store.get("sql_restore_noop"):
                self.rowcount = self.state_store.get("sql_rowcount_override", 1)
                return
            role, email, password, user_id = params
            if self.state_store["sql_user"]["id"] != user_id:
                self.rowcount = 0
                return
            self.state_store["sql_user"].update(
                {"role": role, "email": email, "password": password}
            )
            self.rowcount = 1
            self.state_store["events"].append(("restore", "sql", email))

    def fetchall(self):
        return list(self._res)

    def fetchone(self):
        return self._res[0] if self._res else None


class _FakePG:
    def __init__(self, state_store):
        self.state_store = state_store

    def cursor(self):
        return _FakeCursor(self.state_store)


class _FakeMongoUsers:
    def __init__(self, state_store):
        self.state_store = state_store

    def find(self, query, proj):
        u = self.state_store["nosql_user"]
        return [{
            "uid": u["uid"],
            "username": u["username"],
            "password": u["password"],
            "email": u["email"],
            "role": u["role"],
        }]

    def find_one(self, query):
        if self.state_store.get("nosql_missing"):
            return None
        return dict(self.state_store["nosql_user"])

    def update_one(self, query, update):
        res = MagicMock()
        if self.state_store.get("fail_nosql_restore"):
            raise RuntimeError("nosql restore boom")
        if self.state_store.get("nosql_restore_noop"):
            res.matched_count = 1
            return res
        u = self.state_store["nosql_user"]
        if u["uid"] != query.get("uid"):
            res.matched_count = 0
            return res
        u.update(update.get("$set", {}))
        for key in update.get("$unset", {}):
            u.pop(key, None)
        res.matched_count = 1
        self.state_store["events"].append(("restore", "nosql", u["email"]))
        return res


class _FakeMongoProducts:
    def __init__(self, state_store):
        self.state_store = state_store

    def find(self, query, proj):
        return [{"name": r["name"]} for r in self.state_store["nosql_products"]]


class _FakeBackends:
    def __init__(self, state_store):
        self.pg_admin = _FakePG(state_store)
        self.mongo_users = _FakeMongoUsers(state_store)
        self.mongo_products = _FakeMongoProducts(state_store)


def _make_state_store():
    return {
        "sql_user": {
            "id": 2,
            "username": "user_1",
            "password": "pass_000001",
            "email": "user_1@lab.local",
            "role": "user",
        },
        "nosql_user": {
            "_id": "mongo_obj_id",
            "uid": 1,
            "username": "user_1",
            "password": "pass_000001",
            "email": "user_1@lab.local",
            "role": "user",
        },
        "sql_products": [
            {"id": 10, "name": "Product 1", "category": "books", "price": 9.99},
            {"id": 11, "name": "Product 10", "category": "books", "price": 19.50},
        ],
        "nosql_products": [
            {"name": "Product 1", "category": "books", "price": 9.99},
            {"name": "Product 10", "category": "books", "price": 19.50},
        ],
        "events": [],
    }


class TestBackendsLifecycle(unittest.TestCase):
    def test_close_closes_all_resources_including_mongo_and_is_idempotent(self):
        pg1, pg2, pg3 = MagicMock(), MagicMock(), MagicMock()
        mongo_client = MagicMock()
        mongo_client.__getitem__.return_value = MagicMock()
        with (
            patch.object(backends_mod.psycopg, "connect", side_effect=[pg1, pg2, pg3]),
            patch.object(backends_mod, "MongoClient", return_value=mongo_client),
        ):
            b = backends_mod.Backends()
            b.close()
            b.close()
        for res in (pg1, pg2, pg3, mongo_client):
            self.assertEqual(res.close.call_count, 1)

    def test_init_cleans_up_on_pg_failure(self):
        pg1, pg2 = MagicMock(), MagicMock()
        with (
            patch.object(
                backends_mod.psycopg,
                "connect",
                side_effect=[pg1, pg2, RuntimeError("pg_hardened down")],
            ),
            patch.object(backends_mod, "MongoClient") as mongo_cls,
        ):
            with self.assertRaisesRegex(RuntimeError, "pg_hardened down"):
                backends_mod.Backends()
        pg1.close.assert_called_once()
        pg2.close.assert_called_once()
        mongo_cls.assert_not_called()

    def test_init_cleans_up_on_mongo_client_and_db_lookup_failure(self):
        pg1, pg2, pg3 = MagicMock(), MagicMock(), MagicMock()
        with (
            patch.object(backends_mod.psycopg, "connect", side_effect=[pg1, pg2, pg3]),
            patch.object(backends_mod, "MongoClient", side_effect=RuntimeError("mongo down")),
        ):
            with self.assertRaisesRegex(RuntimeError, "mongo down"):
                backends_mod.Backends()
        for pg in (pg1, pg2, pg3):
            pg.close.assert_called_once()

        pg4, pg5, pg6 = MagicMock(), MagicMock(), MagicMock()
        mongo_client = MagicMock()
        mongo_client.__getitem__.side_effect = RuntimeError("db lookup boom")
        with (
            patch.object(backends_mod.psycopg, "connect", side_effect=[pg4, pg5, pg6]),
            patch.object(backends_mod, "MongoClient", return_value=mongo_client),
        ):
            with self.assertRaisesRegex(RuntimeError, "db lookup boom"):
                backends_mod.Backends()
        for res in (pg4, pg5, pg6, mongo_client):
            res.close.assert_called_once()

    def test_close_attempts_remaining_resources_when_one_raises(self):
        pg1, pg2, pg3 = MagicMock(), MagicMock(), MagicMock()
        pg1.close.side_effect = OSError("pg1 close error")
        mongo_client = MagicMock()
        mongo_client.__getitem__.return_value = MagicMock()
        with (
            patch.object(backends_mod.psycopg, "connect", side_effect=[pg1, pg2, pg3]),
            patch.object(backends_mod, "MongoClient", return_value=mongo_client),
        ):
            b = backends_mod.Backends()
            with self.assertRaisesRegex(OSError, "pg1 close error"):
                b.close()
        for res in (pg1, pg2, pg3, mongo_client):
            res.close.assert_called_once()


class TestPerformanceBenchmarkCorrectness(unittest.TestCase):
    def _workload(self):
        return {
            "users": [{
                "username": "user_1",
                "password": "pass_000001",
                "email": "user_1@lab.local",
                "role": "user",
                "sql_id": 2,
                "nosql_uid": 1,
            }],
            "keywords": ["Product 1"],
            "expected_search_counts": {"sql": {"Product 1": 2}, "nosql": {"Product 1": 2}},
            "expected_search_results": {
                "sql": {
                    "Product 1": [
                        {"id": 10, "name": "Product 1", "category": "books", "price": 9.99},
                        {"id": 11, "name": "Product 10", "category": "books", "price": 19.5},
                    ]
                },
                "nosql": {
                    "Product 1": [
                        {"name": "Product 1", "category": "books", "price": 9.99},
                        {"name": "Product 10", "category": "books", "price": 19.5},
                    ]
                },
            },
        }

    def test_search_validation_checks_actual_contents(self):
        wl = self._workload()
        wrong_price = {"status": "ok", "data": [
            {"id": 10, "name": "Product 1", "category": "books", "price": 9.98},
            {"id": 11, "name": "Product 10", "category": "books", "price": 19.5},
        ]}
        ok, status, detail = pb._is_perf_request_ok("sql", "search", "Product 1", wrong_price, wl)
        self.assertFalse(ok)
        self.assertEqual(status, "ok")
        self.assertIn("content mismatch", detail)

        reordered = {"status": "ok", "data": list(reversed(wl["expected_search_results"]["sql"]["Product 1"]))}
        ok, _, _ = pb._is_perf_request_ok("sql", "search", "Product 1", reordered, wl)
        self.assertTrue(ok)

        bad_types = {"status": "ok", "data": [
            {"id": True, "name": "Product 1", "category": "books", "price": float("nan")},
            {"id": 11, "name": "Product 10", "category": "books", "price": 19.5},
        ]}
        ok, _, detail = pb._is_perf_request_ok("sql", "search", "Product 1", bad_types, wl)
        self.assertFalse(ok)
        self.assertIn("schema/type mismatch", detail)

        count_only = {"expected_search_counts": {"sql": {"Product 1": 2}}}
        ok, _, detail = pb._is_perf_request_ok("sql", "search", "Product 1", reordered, count_only)
        self.assertFalse(ok)
        self.assertIn("missing baseline search records", detail)

    def test_fetch_workload_rejects_cross_db_content_mismatch_same_count(self):
        store = _make_state_store()
        store["nosql_products"][0]["price"] = 10.99
        fb = _FakeBackends(store)

        def fake_fetch(backends, db_kind, kw):
            return list(store["sql_products"] if db_kind == "sql" else store["nosql_products"])

        with patch.object(pb, "_fetch_expected_products", side_effect=fake_fetch):
            with self.assertRaisesRegex(RuntimeError, "content mismatch"):
                pb.fetch_performance_workload(fb)

    def test_profile_verifies_before_restore_and_outside_timing_and_detects_noop(self):
        store = _make_state_store()
        fb = _FakeBackends(store)
        events = store["events"]
        ticks = [0.0]

        def monotonic_clock():
            val = ticks[0]
            ticks[0] += 0.004
            events.append(("tick", round(val, 4)))
            return val

        def fake_fetch_user_state(backends, db_kind, username):
            u = store["sql_user"] if db_kind == "sql" else store["nosql_user"]
            events.append(("fetch_state", db_kind, u["email"]))
            return dict(u, extra_keys=[])

        def fake_dispatch_both(backends, db_kind, cfg, op, args):
            events.append(("dispatch", db_kind, cfg))
            if db_kind == "sql":
                if cfg == "a":
                    store["sql_user"]["email"] = args[1]
                return {"status": "ok", "data": {"rows_affected": 1}}
            store["nosql_user"]["email"] = args[1]["email"]
            return {"status": "ok", "data": {"matched": 1, "modified": 1}}

        with tempfile.TemporaryDirectory() as td:
            with (
                patch.object(config, "RESULTS_DIR", Path(td)),
                patch.object(config, "CONFIGS", ("a", "b")),
                patch.object(pb, "PERF_OPERATIONS", ("profile",)),
                patch.object(pb, "fetch_performance_workload", return_value=self._workload()),
                patch.object(pb, "fetch_user_state", side_effect=fake_fetch_user_state),
                patch.object(pb, "dispatch", side_effect=fake_dispatch_both),
                patch.object(pb.time, "perf_counter", side_effect=monotonic_clock),
                redirect_stdout(io.StringIO()),
            ):
                _, summary = pb.run_performance_suite(fb, None, "p", n_requests=1, n_warmup=0)

        idx = events.index(("dispatch", "sql", "a"))
        self.assertEqual(events[idx - 1][0], "tick")
        self.assertEqual(events[idx + 1][0], "tick")
        self.assertEqual(events[idx + 2], ("fetch_state", "sql", "user_1.perf@lab.local"))
        self.assertEqual(events[idx + 3], ("restore", "sql", "user_1@lab.local"))
        self.assertEqual(events[idx + 4], ("fetch_state", "sql", "user_1@lab.local"))

        by_key = {(r["db_kind"], r["config"]): r for r in summary}
        self.assertEqual(by_key[("sql", "a")]["ok_count"], 1)
        self.assertEqual(by_key[("sql", "b")]["ok_count"], 0)
        self.assertEqual(by_key[("sql", "b")]["failed_count"], 1)
        self.assertIsNone(by_key[("sql", "b")]["mean_ms"])
        self.assertEqual(by_key[("nosql", "a")]["ok_count"], 1)

    def test_warmup_failures_recorded_and_excluded_from_stats(self):
        store = _make_state_store()
        fb = _FakeBackends(store)
        call_counts = {"login": 0}

        def fake_dispatch(backends, db_kind, cfg, op, args):
            call_counts["login"] += 1
            n = call_counts["login"]
            if n == 1:
                raise RuntimeError("cold start failure")
            if n == 2:
                return {"status": "blocked", "data": "false positive"}
            id_key = "id" if db_kind == "sql" else "uid"
            eid = 2 if db_kind == "sql" else 1
            return {"status": "ok", "data": {id_key: eid, "username": "user_1", "role": "user"}}

        with tempfile.TemporaryDirectory() as td:
            res_dir = Path(td)
            with (
                patch.object(config, "RESULTS_DIR", res_dir),
                patch.object(config, "CONFIGS", ("a",)),
                patch.object(pb, "PERF_OPERATIONS", ("login",)),
                patch.object(pb, "fetch_performance_workload", return_value=self._workload()),
                patch.object(pb, "dispatch", side_effect=fake_dispatch),
                self.assertLogs(pb.logger.name, level="WARNING") as log_ctx,
                redirect_stdout(io.StringIO()),
            ):
                rows, summary = pb.run_performance_suite(fb, None, "w", n_requests=2, n_warmup=2)

            self.assertEqual(len(log_ctx.output), 2)
            self.assertEqual(len(rows), 4)
            sql_sum = next(r for r in summary if r["db_kind"] == "sql")
            self.assertEqual((sql_sum["n"], sql_sum["warmup_n"], sql_sum["ok_count"], sql_sum["failed_count"]), (2, 2, 2, 0))
            warmup_csv = res_dir / "performance_warmup_failures_w.csv"
            self.assertTrue(warmup_csv.exists())
            with open(warmup_csv, encoding="utf-8", newline="") as f:
                w_rows = list(csv.DictReader(f))
            self.assertEqual(len(w_rows), 2)
            self.assertEqual(w_rows[0]["status"], "error")
            self.assertIn("cold start failure", w_rows[0]["error_detail"])
            self.assertEqual(w_rows[1]["status"], "blocked")
            with open(res_dir / "performance_results_w.csv", encoding="utf-8", newline="") as f:
                raw_rows = list(csv.DictReader(f))
            self.assertEqual(list(raw_rows[0].keys()), pb.PERF_RAW_FIELDS)
            with open(res_dir / "performance_summary.csv", encoding="utf-8", newline="") as f:
                sum_rows = list(csv.DictReader(f))
            self.assertEqual(list(sum_rows[0].keys()), pb.PERF_SUMMARY_FIELDS)

            call_counts["login"] = 10
            with (
                patch.object(config, "RESULTS_DIR", res_dir),
                patch.object(config, "CONFIGS", ("a",)),
                patch.object(pb, "PERF_OPERATIONS", ("login",)),
                patch.object(pb, "fetch_performance_workload", return_value=self._workload()),
                patch.object(pb, "dispatch", side_effect=fake_dispatch),
                redirect_stdout(io.StringIO()),
            ):
                pb.run_performance_suite(fb, None, "w", n_requests=2, n_warmup=2)
            self.assertFalse(warmup_csv.exists())

    def test_restore_failure_aborts_without_overwriting_existing_csvs(self):
        store = _make_state_store()
        store["sql_restore_noop"] = True
        fb = _FakeBackends(store)
        dispatch_calls = []

        def fake_fetch_user_state(backends, db_kind, username):
            u = store["sql_user"] if db_kind == "sql" else store["nosql_user"]
            return dict(u, extra_keys=[])

        def fake_dispatch(backends, db_kind, cfg, op, args):
            dispatch_calls.append((db_kind, cfg))
            store["sql_user"]["email"] = args[1]
            return {"status": "ok", "data": {"rows_affected": 1}}

        with tempfile.TemporaryDirectory() as td:
            res_dir = Path(td)
            raw_path = res_dir / "performance_results_abort.csv"
            sum_path = res_dir / "performance_summary.csv"
            raw_path.write_text("existing-raw\n", encoding="utf-8")
            sum_path.write_text("existing-summary\n", encoding="utf-8")

            with (
                patch.object(config, "RESULTS_DIR", res_dir),
                patch.object(config, "CONFIGS", ("a", "b")),
                patch.object(pb, "PERF_OPERATIONS", ("profile",)),
                patch.object(pb, "fetch_performance_workload", return_value=self._workload()),
                patch.object(pb, "fetch_user_state", side_effect=fake_fetch_user_state),
                patch.object(pb, "dispatch", side_effect=fake_dispatch),
                redirect_stdout(io.StringIO()),
            ):
                with self.assertRaisesRegex(RuntimeError, "Aborting performance suite"):
                    pb.run_performance_suite(fb, None, "abort", n_requests=5, n_warmup=0)

            self.assertEqual(dispatch_calls, [("sql", "a")])
            self.assertEqual(raw_path.read_text(encoding="utf-8"), "existing-raw\n")
            self.assertEqual(sum_path.read_text(encoding="utf-8"), "existing-summary\n")

    def test_restore_perf_user_checks_rowcount_and_missing_mongo_doc(self):
        store = _make_state_store()
        store["sql_restore_noop"] = True
        store["sql_rowcount_override"] = 0
        fb = _FakeBackends(store)
        entry = self._workload()["users"][0]
        with self.assertRaisesRegex(RuntimeError, "affected 0 row"):
            pb.restore_perf_user(fb, "sql", entry)

        store["nosql_missing"] = True
        with self.assertRaisesRegex(RuntimeError, "target missing"):
            pb.restore_perf_user(fb, "nosql", entry)


class TestSecurityBenchmarkCorrectness(unittest.TestCase):
    def test_inconclusive_error_and_malformed_not_counted_as_prevention(self):
        cases = [
            ("none_verdict_blocked", "auth_bypass", "c", "login", {"status": "blocked", "data": None}, lambda s, d, ms: None, None, False, "blocked"),
            ("raising_verifier_blocked", "auth_bypass", "c", "login", {"status": "blocked", "data": None}, lambda s, d, ms: (_ for _ in ()).throw(ValueError("bad")), None, False, "blocked"),
            ("no_verifier_blocked", "auth_bypass", "c", "login", {"status": "blocked", "data": None}, None, None, False, "blocked"),
            ("error_status_false_verdict", "auth_bypass", "b", "login", {"status": "error", "data": "boom"}, lambda s, d, ms: False, None, False, "error"),
            ("vuln_cfg_auth_failed", "auth_bypass", "a", "login", {"status": "auth_failed", "data": None}, lambda s, d, ms: False, False, False, "auth_failed"),
            ("malformed_blank_status", "auth_bypass", "b", "login", {"status": "   ", "data": None}, lambda s, d, ms: False, None, False, "error"),
            ("param_sql_login_ok_control", "auth_bypass", "b", "login", {"status": "auth_failed", "data": None}, lambda s, d, ms: False, False, True, "auth_failed"),
            ("blocked_verified_control", "auth_bypass", "c", "login", {"status": "blocked", "data": None}, lambda s, d, ms: False, False, True, "blocked"),
        ]

        for name, cat, cfg, op, hres, vfn, exp_atk, exp_prev, exp_status in cases:
            with self.subTest(name=name):
                def plist(db_kind, operation, ids):
                    if db_kind == "sql" and operation == op:
                        return [(name, cat, ("u", "p"), False, None, vfn)]
                    return []

                with tempfile.TemporaryDirectory() as td:
                    with (
                        patch.object(config, "RESULTS_DIR", Path(td)),
                        patch.object(config, "CONFIGS", (cfg,)),
                        patch.object(sb, "fetch_expected_baselines", return_value={}),
                        patch.object(sb, "payload_list", side_effect=plist),
                        patch.object(sb, "dispatch", return_value=hres),
                        redirect_stdout(io.StringIO()),
                    ):
                        rows = sb.run_security_suite(MagicMock(), {"sql": 2, "nosql": 1}, "t")
                self.assertEqual(len(rows), 1)
                row = rows[0]
                self.assertEqual(row["status"], exp_status)
                self.assertIs(row["attack_success"], exp_atk)
                self.assertIs(row["prevention_verified"], exp_prev)
                self.assertEqual(row["outcome"], metrics.classify_security_row(row))

                summary = metrics.summarize_by_db_and_config(
                    rows, db_kinds=("sql",), configs=(cfg,)
                )[("sql", cfg)]
                self.assertEqual(summary["n_attack"], 1)
                if exp_status == "error":
                    self.assertEqual(row["outcome"], "error")
                    self.assertEqual(summary["n_blocked"], 0)
                    self.assertEqual(summary["n_bypassed"], 0)
                    self.assertEqual(summary["n_error"], 1)
                    self.assertEqual(summary["n_inconclusive"], 0)
                    self.assertEqual(summary["abr"], 0.0)
                    self.assertEqual(summary["bpr"], 0.0)
                    self.assertEqual(summary["error_rate"], 100.0)
                    self.assertEqual(summary["inconclusive_rate"], 0.0)
                elif exp_prev is True:
                    self.assertEqual(row["outcome"], "blocked")
                    self.assertEqual(summary["n_blocked"], 1)
                    self.assertEqual(summary["n_bypassed"], 0)
                    self.assertEqual(summary["n_error"], 0)
                    self.assertEqual(summary["n_inconclusive"], 0)
                    self.assertEqual(summary["abr"], 100.0)
                    self.assertEqual(summary["bpr"], 0.0)
                    self.assertEqual(summary["error_rate"], 0.0)
                    self.assertEqual(summary["inconclusive_rate"], 0.0)
                else:
                    self.assertEqual(row["outcome"], "inconclusive")
                    self.assertEqual(summary["n_blocked"], 0)
                    self.assertEqual(summary["n_bypassed"], 0)
                    self.assertEqual(summary["n_error"], 0)
                    self.assertEqual(summary["n_inconclusive"], 1)
                    self.assertEqual(summary["abr"], 0.0)
                    self.assertEqual(summary["bpr"], 0.0)
                    self.assertEqual(summary["error_rate"], 0.0)
                    self.assertEqual(summary["inconclusive_rate"], 100.0)

    def test_mutating_unverified_db_state_never_counts_as_prevention(self):
        def plist(db_kind, operation, ids):
            if db_kind == "sql" and operation == "profile":
                return [("mut_1", "privilege_escalation", (2, "x"), False, None, None)]
            return []

        baseline = {"id": 2, "uid": 1, "role": "user", "email": "user_1@lab.local", "password": "pass_000001", "extra_keys": []}
        with tempfile.TemporaryDirectory() as td:
            with (
                patch.object(config, "RESULTS_DIR", Path(td)),
                patch.object(config, "CONFIGS", ("c",)),
                patch.object(sb, "fetch_expected_baselines", return_value={}),
                patch.object(sb, "payload_list", side_effect=plist),
                patch.object(sb, "reset_target"),
                patch.object(sb, "fetch_user_state", return_value=baseline),
                patch.object(sb, "dispatch", return_value={"status": "blocked", "data": None}),
                patch.object(sb, "verify_mutating_attack", return_value=(False, True, False, "db read failed")),
                redirect_stdout(io.StringIO()),
            ):
                rows = sb.run_security_suite(MagicMock(), {"sql": 2, "nosql": 1}, "t")
        self.assertIsNone(rows[0]["attack_success"])
        self.assertFalse(rows[0]["prevention_verified"])
        self.assertFalse(rows[0]["state_verified"])

    def test_generic_restore_failure_blocks_subsequent_tests_both_dbs(self):
        dispatched = []
        reset_calls = [0]
        baseline = {"id": 2, "uid": 1, "role": "user", "email": "user_1@lab.local", "password": "pass_000001", "extra_keys": []}

        def fake_reset(backends, ids):
            reset_calls[0] += 1
            if reset_calls[0] == 2:
                raise RuntimeError("connection dropped")

        def plist(db_kind, operation, ids):
            if operation == "profile":
                return [(f"{db_kind}_mut", "privilege_escalation", (1, "x"), False, None, None)]
            return []

        def fake_dispatch(backends, db_kind, cfg, op, args):
            dispatched.append((db_kind, cfg, op))
            return {"status": "blocked", "data": None}

        with tempfile.TemporaryDirectory() as td:
            with (
                patch.object(config, "RESULTS_DIR", Path(td)),
                patch.object(config, "CONFIGS", ("a", "b")),
                patch.object(sb, "fetch_expected_baselines", return_value={}),
                patch.object(sb, "payload_list", side_effect=plist),
                patch.object(sb, "reset_target", side_effect=fake_reset),
                patch.object(sb, "fetch_user_state", return_value=baseline),
                patch.object(sb, "dispatch", side_effect=fake_dispatch),
                patch.object(sb, "verify_mutating_attack", return_value=(False, False, True, "unchanged")),
                redirect_stdout(io.StringIO()),
            ):
                rows = sb.run_security_suite(MagicMock(), {"sql": 2, "nosql": 1}, "t")

        self.assertEqual(dispatched, [("sql", "a", "profile")])
        self.assertEqual(len(rows), 4)
        self.assertFalse(rows[0]["state_restored"])
        for skipped in rows[1:]:
            self.assertEqual(skipped["status"], "error")
            self.assertFalse(skipped["prevention_verified"])
            self.assertFalse(skipped["state_restored"])
            self.assertIn("skipped due to prior state restoration failure", skipped["verification_detail"])

    def test_db_specific_restore_failure_does_not_confuse_sql_and_nosql(self):
        with (
            patch.object(sb, "reset_target", side_effect=RuntimeError("nosql reset failed: write error")),
            patch.object(
                sb,
                "fetch_user_state",
                return_value={"id": 2, "uid": 1, "role": "user", "email": "user_1@lab.local", "password": "pass_000001", "extra_keys": []},
            ),
        ):
            ok, failed_dbs, _ = sb._reset_and_verify_target(MagicMock(), {"sql": 2, "nosql": 1})
        self.assertFalse(ok)
        self.assertEqual(failed_dbs, {"nosql"})

        dispatched = []
        reset_calls = [0]
        baseline = {"id": 2, "uid": 1, "role": "user", "email": "user_1@lab.local", "password": "pass_000001", "extra_keys": []}

        def fake_reset(backends, ids):
            reset_calls[0] += 1
            if reset_calls[0] == 2:
                raise RuntimeError("sql reset failed: read-only transaction")

        def plist(db_kind, operation, ids):
            if operation == "profile":
                return [(f"{db_kind}_mut", "privilege_escalation", (1, "x"), False, None, None)]
            return []

        def fake_dispatch(backends, db_kind, cfg, op, args):
            dispatched.append((db_kind, cfg))
            return {"status": "blocked", "data": None}

        with tempfile.TemporaryDirectory() as td:
            with (
                patch.object(config, "RESULTS_DIR", Path(td)),
                patch.object(config, "CONFIGS", ("a", "b")),
                patch.object(sb, "fetch_expected_baselines", return_value={}),
                patch.object(sb, "payload_list", side_effect=plist),
                patch.object(sb, "reset_target", side_effect=fake_reset),
                patch.object(sb, "fetch_user_state", return_value=baseline),
                patch.object(sb, "dispatch", side_effect=fake_dispatch),
                patch.object(sb, "verify_mutating_attack", return_value=(False, False, True, "unchanged")),
                redirect_stdout(io.StringIO()),
            ):
                rows = sb.run_security_suite(MagicMock(), {"sql": 2, "nosql": 1}, "t")

        self.assertEqual(dispatched, [("sql", "a"), ("nosql", "a"), ("nosql", "b")])
        sql_b = next(r for r in rows if r["db_kind"] == "sql" and r["config"] == "b")
        self.assertEqual(sql_b["status"], "error")
        self.assertFalse(sql_b["state_restored"])

    def test_pre_reset_baseline_mismatch_prevents_dispatch(self):
        dispatched = []
        dirty = {"id": 2, "uid": 1, "role": "admin", "email": "user_1@lab.local", "password": "pass_000001", "extra_keys": []}

        def plist(db_kind, operation, ids):
            if db_kind == "sql" and operation == "profile":
                return [("sql_mut", "privilege_escalation", (2, "x"), False, None, None)]
            return []

        with tempfile.TemporaryDirectory() as td:
            with (
                patch.object(config, "RESULTS_DIR", Path(td)),
                patch.object(config, "CONFIGS", ("a",)),
                patch.object(sb, "fetch_expected_baselines", return_value={}),
                patch.object(sb, "payload_list", side_effect=plist),
                patch.object(sb, "reset_target"),
                patch.object(sb, "fetch_user_state", return_value=dirty),
                patch.object(sb, "dispatch", side_effect=lambda *a: dispatched.append(a)),
                redirect_stdout(io.StringIO()),
            ):
                rows = sb.run_security_suite(MagicMock(), {"sql": 2, "nosql": 1}, "t")

        self.assertEqual(dispatched, [])
        self.assertEqual(rows[0]["status"], "error")
        self.assertFalse(rows[0]["state_restored"])
        self.assertFalse(rows[0]["prevention_verified"])
        self.assertIn("pre-test reset failed", rows[0]["verification_detail"])


if __name__ == "__main__":
    unittest.main()