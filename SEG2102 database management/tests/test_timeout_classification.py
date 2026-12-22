"""Offline regression tests for config deduplication and timeout classification."""
import ast
import importlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from dbinjection import config
from dbinjection import security_benchmark as sb


class QueryCanceled(Exception):
    """Driver-free stand-in for psycopg.errors.QueryCanceled."""


class ExecutionTimeout(Exception):
    """Driver-free stand-in for pymongo.errors.ExecutionTimeout."""


class OperationalError(Exception):
    """Driver-free stand-in for a non-timeout database driver error."""


def _classify_row_stub(row: dict) -> str:
    """Minimal outcome classifier matching error/prevented/inconclusive separation."""
    if row["is_benign"]:
        if row["status"] == "error":
            return "error"
        return "pass" if row["benign_correct"] is True else "fail"
    if row["attack_success"] is True:
        return "attack_success"
    if row["status"] == "error":
        return "error"
    if row["prevention_verified"] is True:
        return "prevented"
    return "inconclusive"


def _run_single_case(
    *,
    db_kind: str = "sql",
    cfg: str = "a",
    operation: str = "search",
    payload_name: str = "timing_probe",
    category: str = "time_based",
    is_benign: bool = False,
    verify=None,
    dispatch_effect=None,
    elapsed_s: float = 5.05,
    mutating_verify_result=None,
    prevention_check_result=(False, "unverified"),
    mutating_categories: frozenset[str] = frozenset({"mutating"}),
    classify_fn=_classify_row_stub,
) -> tuple[dict, tuple[MagicMock, object]]:
    payload_entry = (payload_name, category, ("probe",), is_benign, None, verify)

    def _fake_payload_list(dk, op, _ids):
        if dk == db_kind and op == operation:
            return [payload_entry]
        return []

    perf_values = iter([10.0, 10.0 + elapsed_s])

    def _fake_perf_counter():
        return next(perf_values, 10.0 + elapsed_s)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        mut_mock = MagicMock()
        if isinstance(mutating_verify_result, BaseException):
            mut_mock.side_effect = mutating_verify_result
        elif mutating_verify_result is not None:
            mut_mock.return_value = mutating_verify_result

        baseline_state = {
            "id": 2,
            "uid": 2,
            "role": "user",
            "email": sb.TARGET_BASELINE_EMAIL,
            "password": sb.TARGET_BASELINE_PASSWORD,
            "extra_keys": [],
        }
        dispatch_patch = (
            patch.object(sb, "dispatch", side_effect=dispatch_effect)
            if isinstance(dispatch_effect, BaseException) or callable(dispatch_effect)
            else patch.object(sb, "dispatch", return_value=dispatch_effect)
        )
        classify_patch = (
            patch.object(sb.metrics, "classify_security_row", side_effect=classify_fn)
            if classify_fn is not None
            else patch.object(
                sb.metrics,
                "classify_security_row",
                wraps=sb.metrics.classify_security_row,
            )
        )

        with (
            patch.object(config, "CONFIGS", (cfg,)),
            patch.object(config, "RESULTS_DIR", tmp_path),
            patch.object(sb.metrics, "MUTATING_CATEGORIES", mutating_categories),
            classify_patch,
            patch.object(sb.metrics, "summarize_by_db_and_config", return_value={}),
            patch.object(sb.metrics, "format_security_summary", return_value="summary"),
            patch.object(sb, "fetch_expected_baselines", return_value={}),
            patch.object(sb, "payload_list", side_effect=_fake_payload_list),
            dispatch_patch,
            patch.object(sb, "verify_mutating_attack", mut_mock),
            patch.object(
                sb, "_is_verified_attack_prevention", return_value=prevention_check_result
            ),
            patch.object(sb, "reset_target"),
            patch.object(sb, "fetch_user_state", return_value=baseline_state),
            patch.object(sb, "_write_csv_atomic"),
            patch.object(sb, "_upsert_scale_csv"),
            patch.object(sb.time, "perf_counter", side_effect=_fake_perf_counter),
        ):
            rows = sb.run_security_suite(backends={}, ids={"sql": 2, "nosql": 2}, label="1k")

    assert len(rows) == 1
    return rows[0], (mut_mock, verify)


class TestConfigDeduplicationAndValidation(unittest.TestCase):
    def test_no_duplicate_functions_imports_or_constants_in_config(self):
        src_path = Path(config.__file__).resolve()
        tree = ast.parse(src_path.read_text(encoding="utf-8"), filename=str(src_path))

        fn_names = [
            node.name for node in tree.body if isinstance(node, ast.FunctionDef)
        ]
        self.assertEqual(len(fn_names), len(set(fn_names)), f"Duplicate defs: {fn_names}")

        import_keys = []
        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    import_keys.append(("import", alias.name, alias.asname))
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    import_keys.append(("from", node.module, alias.name, alias.asname))
        self.assertEqual(
            len(import_keys), len(set(import_keys)), f"Duplicate imports: {import_keys}"
        )

        const_names = []
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        const_names.append(target.id)
        self.assertEqual(
            len(const_names), len(set(const_names)), f"Duplicate constants: {const_names}"
        )

    def test_local_only_and_timeout_interfaces_preserved(self):
        self.assertEqual(config.validate_local_host("127.0.0.1"), "127.0.0.1")
        self.assertEqual(config.validate_local_host("localhost"), "localhost")
        self.assertEqual(config.validate_local_host("::1"), "::1")
        with self.assertRaises(ValueError):
            config.validate_local_host("8.8.8.8")
        with self.assertRaises(ValueError):
            config.validate_pg_dsn("postgresql://user:pw@db.example.com:5432/dbinjection_lab")
        with self.assertRaises(ValueError):
            config.validate_mongo_uri("mongodb+srv://127.0.0.1/dbinjection_lab")

        opts = config.build_pg_options(
            statement_timeout_ms=3200,
            lock_timeout_ms=1100,
            existing_options="-c statement_timeout=0 -c application_name=lab",
        )
        self.assertIn("statement_timeout=3200", opts)
        self.assertIn("lock_timeout=1100", opts)
        self.assertNotIn("statement_timeout=0", opts)

        pg_kwargs = config.build_pg_connect_kwargs(config.PG_DSN_ADMIN)
        self.assertTrue(pg_kwargs["autocommit"])
        self.assertEqual(pg_kwargs["connect_timeout"], config.PG_CONNECT_TIMEOUT_S)

        mongo_kwargs = config.build_mongo_client_kwargs()
        self.assertEqual(
            mongo_kwargs["serverSelectionTimeoutMS"],
            config.MONGO_SERVER_SELECTION_TIMEOUT_MS,
        )
        self.assertEqual(
            mongo_kwargs["connectTimeoutMS"], config.MONGO_CONNECT_TIMEOUT_MS
        )
        self.assertEqual(
            mongo_kwargs["socketTimeoutMS"], config.MONGO_SOCKET_TIMEOUT_MS
        )

    def test_env_overrides_reload_cleanly(self):
        env_updates = {
            "PG_HOST": "localhost",
            "PG_PORT": "55432",
            "PG_STATEMENT_TIMEOUT_MS": "2500",
            "PG_LOCK_TIMEOUT_MS": "900",
            "MONGO_MAX_TIME_MS": "4000",
            "PG_DSN_ADMIN": "",
            "PG_DSN_FULL": "",
            "PG_DSN_HARDENED": "",
            "MONGO_URI": "",
        }
        try:
            with patch.dict(os.environ, env_updates, clear=False):
                reloaded = importlib.reload(config)
                self.assertEqual(reloaded.PG_HOST, "localhost")
                self.assertEqual(reloaded.PG_PORT, 55432)
                self.assertEqual(reloaded.PG_STATEMENT_TIMEOUT_MS, 2500)
                self.assertEqual(reloaded.PG_LOCK_TIMEOUT_MS, 900)
                self.assertEqual(reloaded.MONGO_MAX_TIME_MS, 4000)
        finally:
            importlib.reload(config)


class TestTimeoutAndErrorClassification(unittest.TestCase):
    def test_pg_and_mongo_timeouts_not_classified_as_attack_success(self):
        for db_kind, exc in (
            ("sql", QueryCanceled("canceling statement due to statement timeout")),
            ("nosql", ExecutionTimeout("operation exceeded time limit")),
            ("sql", TimeoutError("socket timed out")),
        ):
            timing_verifier = MagicMock(side_effect=lambda _s, _d, ms: ms >= 1500.0)
            row, (_, verify_mock) = _run_single_case(
                db_kind=db_kind,
                dispatch_effect=exc,
                elapsed_s=5.05,
                verify=timing_verifier,
            )
            self.assertEqual(row["status"], "error")
            self.assertIsNone(row["attack_success"])
            self.assertFalse(row["prevention_verified"])
            self.assertEqual(row["outcome"], "error")
            self.assertGreaterEqual(row["elapsed_ms"], 5000.0)
            self.assertIn("database timeout", row["verification_detail"])
            self.assertIn("not treated as attack success", row["verification_detail"])
            verify_mock.assert_not_called()

    def test_handler_returned_timeout_or_error_status_not_attack_success(self):
        for raw_status, data in (
            ("timeout", "maxTimeMS expired"),
            ("timed_out", "statement timeout"),
            ("error", "QueryCanceled: canceling statement due to statement timeout"),
            ("ERROR", "driver reset"),
        ):
            timing_verifier = MagicMock(side_effect=lambda _s, _d, ms: ms >= 1000.0)
            row, (_, verify_mock) = _run_single_case(
                dispatch_effect={"status": raw_status, "data": data},
                elapsed_s=5.02,
                verify=timing_verifier,
            )
            self.assertEqual(row["status"], "error")
            self.assertIsNone(row["attack_success"])
            self.assertFalse(row["prevention_verified"])
            self.assertEqual(row["outcome"], "error")
            verify_mock.assert_not_called()

    def test_driver_error_exceeding_threshold_is_error_not_attack_success(self):
        timing_verifier = MagicMock(side_effect=lambda _s, _d, ms: ms >= 1500.0)
        row, (_, verify_mock) = _run_single_case(
            dispatch_effect=OperationalError("connection reset by peer"),
            elapsed_s=5.10,
            verify=timing_verifier,
        )
        self.assertEqual(row["status"], "error")
        self.assertIsNone(row["attack_success"])
        self.assertFalse(row["prevention_verified"])
        self.assertEqual(row["outcome"], "error")
        self.assertIn("database/driver error", row["verification_detail"])
        verify_mock.assert_not_called()

    def test_completed_timing_payload_still_uses_verifier(self):
        row, _ = _run_single_case(
            dispatch_effect={"status": "ok", "data": [{"name": "Timeout Guide"}]},
            elapsed_s=2.50,
            verify=lambda status, _data, ms: status == "ok" and ms >= 2000.0,
        )
        self.assertEqual(row["status"], "ok")
        self.assertTrue(row["attack_success"])
        self.assertFalse(row["prevention_verified"])
        self.assertEqual(row["outcome"], "attack_success")

    def test_errors_prevented_and_inconclusive_remain_distinguishable_with_real_classifier(self):
        error_row, _ = _run_single_case(
            dispatch_effect=TimeoutError("timed out"),
            elapsed_s=5.01,
            verify=lambda _s, _d, ms: ms >= 1000.0,
            classify_fn=None,
        )
        prevented_row, _ = _run_single_case(
            cfg="c",
            dispatch_effect={"status": "blocked", "data": "timeout function disallowed"},
            elapsed_s=0.01,
            verify=lambda _s, _d, ms: ms >= 1000.0,
            prevention_check_result=(True, "parameterized query prevented attack"),
            classify_fn=None,
        )
        inconclusive_row, _ = _run_single_case(
            cfg="b",
            dispatch_effect={"status": "ok", "data": []},
            elapsed_s=0.02,
            verify=lambda _s, _d, _ms: None,
            classify_fn=None,
        )
        attack_row, _ = _run_single_case(
            cfg="a",
            dispatch_effect={"status": "ok", "data": [{"name": "ok"}]},
            elapsed_s=2.50,
            verify=lambda status, _d, ms: status == "ok" and ms >= 2000.0,
            classify_fn=None,
        )
        self.assertEqual(error_row["status"], "error")
        self.assertIsNone(error_row["attack_success"])
        self.assertFalse(error_row["prevention_verified"])
        self.assertTrue(prevented_row["prevention_verified"])
        self.assertIsNone(inconclusive_row["attack_success"])
        self.assertFalse(inconclusive_row["prevention_verified"])
        self.assertEqual(
            len(
                {
                    error_row["outcome"],
                    prevented_row["outcome"],
                    inconclusive_row["outcome"],
                    attack_row["outcome"],
                }
            ),
            4,
        )

    def test_mutating_timeout_still_verifies_actual_db_mutation(self):
        row_mutated, (mut_mock, _) = _run_single_case(
            operation="profile",
            category="mutating",
            dispatch_effect=QueryCanceled("canceling statement due to statement timeout"),
            elapsed_s=5.03,
            mutating_verify_result=(True, False, True, "password mutated in DB"),
        )
        mut_mock.assert_called_once()
        self.assertTrue(row_mutated["attack_success"])
        self.assertFalse(row_mutated["prevention_verified"])
        self.assertTrue(row_mutated["state_verified"])
        self.assertIn("database timeout", row_mutated["verification_detail"])
        self.assertIn("password mutated in DB", row_mutated["verification_detail"])

        row_unmutated, (mut_mock_2, _) = _run_single_case(
            operation="profile",
            category="mutating",
            dispatch_effect=QueryCanceled("canceling statement due to statement timeout"),
            elapsed_s=5.03,
            mutating_verify_result=(False, True, True, "no mutation observed"),
        )
        mut_mock_2.assert_called_once()
        self.assertFalse(row_unmutated["attack_success"])
        self.assertFalse(row_unmutated["prevention_verified"])
        self.assertEqual(row_unmutated["outcome"], "error")

        row_unverified, _ = _run_single_case(
            operation="profile",
            category="mutating",
            dispatch_effect=TimeoutError("statement timeout"),
            elapsed_s=5.03,
            mutating_verify_result=TimeoutError("verification also timed out"),
        )
        self.assertIsNone(row_unverified["attack_success"])
        self.assertFalse(row_unverified["prevention_verified"])
        self.assertFalse(row_unverified["state_verified"])
        self.assertEqual(row_unverified["outcome"], "error")
        self.assertIn("mutation verification error", row_unverified["verification_detail"])


if __name__ == "__main__":
    unittest.main()