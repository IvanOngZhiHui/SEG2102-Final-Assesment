"""Offline unit tests for dbinjection.metrics."""
import unittest

from dbinjection import metrics as m


class TestSecurityMetrics(unittest.TestCase):
    def test_empty_test_set(self):
        result = m.compute_security_metrics([])
        self.assertEqual(result["n_total"], 0)
        self.assertEqual(result["n_attack"], 0)
        self.assertEqual(result["n_benign"], 0)
        self.assertEqual(result["n_mutating"], 0)
        self.assertIsNone(result["abr"])
        self.assertIsNone(result["bpr"])
        self.assertIsNone(result["error_rate"])
        self.assertIsNone(result["inconclusive_rate"])
        self.assertIsNone(result["fpr"])
        self.assertIsNone(result["benign_ok_rate"])
        self.assertIsNone(result["benign_inconclusive_rate"])

    def test_benign_only_set_has_undefined_attack_rates(self):
        rows = [
            {"is_benign": True, "status": "ok", "benign_correct": True},
            {"is_benign": True, "status": "auth_failed", "benign_correct": True},
            {"is_benign": True, "status": "blocked", "benign_correct": False},
        ]
        result = m.compute_security_metrics(rows)
        self.assertEqual(result["n_attack"], 0)
        self.assertIsNone(result["abr"])
        self.assertIsNone(result["bpr"])
        self.assertIsNone(result["error_rate"])
        self.assertIsNone(result["inconclusive_rate"])
        self.assertEqual(result["n_benign"], 3)
        self.assertEqual(result["n_benign_ok"], 2)
        self.assertEqual(result["n_false_positive"], 1)
        self.assertAlmostEqual(result["fpr"], 100.0 / 3.0, places=9)
        self.assertAlmostEqual(result["benign_ok_rate"], 200.0 / 3.0, places=9)

    def test_attack_only_set_has_undefined_fpr(self):
        rows = [
            {"is_benign": False, "category": "auth_bypass", "status": "blocked", "attack_success": False},
            {"is_benign": False, "category": "auth_bypass", "status": "ok", "attack_success": True},
            {"is_benign": False, "category": "malformed_union", "status": "error", "attack_success": False},
        ]
        result = m.compute_security_metrics(rows)
        self.assertEqual(result["n_benign"], 0)
        self.assertIsNone(result["fpr"])
        self.assertAlmostEqual(
            result["abr"] + result["bpr"] + result["error_rate"] + result["inconclusive_rate"],
            100.0,
            places=9,
        )

    def test_denominators_and_mutual_exclusivity(self):
        rows = [
            {
                "db_kind": "sql",
                "config": "c",
                "category": "auth_bypass",
                "is_benign": False,
                "status": "blocked",
                "attack_success": False,
            },
            {
                "db_kind": "sql",
                "config": "c",
                "category": "auth_bypass_evades_filter",
                "is_benign": False,
                "status": "ok",
                "attack_success": True,
            },
            {
                "db_kind": "sql",
                "config": "c",
                "category": "malformed_union",
                "is_benign": False,
                "status": "error",
                "attack_success": False,
            },
            {
                "db_kind": "sql",
                "config": "c",
                "category": "blind_time",
                "is_benign": False,
                "status": "ok",
                "attack_success": False,
            },
            {
                "db_kind": "sql",
                "config": "c",
                "category": "legitimate",
                "is_benign": True,
                "status": "ok",
                "benign_correct": True,
            },
            {
                "db_kind": "sql",
                "config": "c",
                "category": "legitimate",
                "is_benign": True,
                "status": "blocked",
                "benign_correct": False,
            },
        ]
        result = m.compute_security_metrics(rows)
        self.assertEqual(result["n_total"], 6)
        self.assertEqual(result["n_attack"], 4)
        self.assertEqual(result["n_benign"], 2)
        self.assertEqual(result["n_blocked"], 1)
        self.assertEqual(result["n_bypassed"], 1)
        self.assertEqual(result["n_error"], 1)
        self.assertEqual(result["n_inconclusive"], 1)
        self.assertEqual(result["abr"], 25.0)
        self.assertEqual(result["bpr"], 25.0)
        self.assertEqual(result["error_rate"], 25.0)
        self.assertEqual(result["inconclusive_rate"], 25.0)
        self.assertEqual(
            result["n_blocked"]
            + result["n_bypassed"]
            + result["n_error"]
            + result["n_inconclusive"],
            result["n_attack"],
        )
        self.assertEqual(result["n_benign_ok"], 1)
        self.assertEqual(result["n_false_positive"], 1)
        self.assertEqual(result["n_benign_inconclusive"], 0)
        self.assertEqual(result["fpr"], 50.0)
        self.assertEqual(result["benign_ok_rate"], 50.0)
        self.assertEqual(result["benign_inconclusive_rate"], 0.0)

    def test_mutating_errors_and_outcomes_are_counted_accurately(self):
        rows = [
            {
                "is_benign": False,
                "category": "stacked_query",
                "status": "error",
                "attack_success": False,
            },
            {
                "is_benign": False,
                "category": "mass_assignment",
                "status": "error",
                "attack_success": True,
            },
            {
                "is_benign": False,
                "category": "stacked_query",
                "status": "ok",
                "attack_success": False,
            },
            {
                "is_benign": False,
                "category": "mass_assignment",
                "status": "blocked",
                "attack_success": False,
            },
        ]
        result = m.compute_security_metrics(rows)
        self.assertEqual(result["n_attack"], 4)
        self.assertEqual(result["n_mutating"], 4)
        self.assertEqual(result["n_error"], 1)
        self.assertEqual(result["n_mutating_error"], 1)
        self.assertEqual(result["n_bypassed"], 1)
        self.assertEqual(result["n_mutating_bypassed"], 1)
        self.assertEqual(result["n_inconclusive"], 1)
        self.assertEqual(result["n_mutating_inconclusive"], 1)
        self.assertEqual(result["n_blocked"], 1)
        self.assertEqual(result["n_mutating_blocked"], 1)
        self.assertEqual(result["error_rate"], 25.0)
        self.assertEqual(result["bpr"], 25.0)
        self.assertEqual(result["inconclusive_rate"], 25.0)
        self.assertEqual(result["abr"], 25.0)

    def test_unsuccessful_attack_is_not_automatically_blocked(self):
        cases = [
            ({"is_benign": False, "status": "ok", "attack_success": False}, m.OUTCOME_INCONCLUSIVE),
            ({"is_benign": False, "status": "auth_failed", "attack_success": False}, m.OUTCOME_INCONCLUSIVE),
            ({"is_benign": False, "status": "not_found", "attack_success": False}, m.OUTCOME_INCONCLUSIVE),
            ({"is_benign": False, "status": "blocked", "attack_success": None}, m.OUTCOME_INCONCLUSIVE),
            (
                {
                    "is_benign": False,
                    "status": "blocked",
                    "attack_success": False,
                    "prevention_verified": False,
                },
                m.OUTCOME_INCONCLUSIVE,
            ),
            (
                {
                    "is_benign": False,
                    "status": "auth_failed",
                    "attack_success": False,
                    "prevention_verified": True,
                },
                m.OUTCOME_BLOCKED,
            ),
            (
                {
                    "is_benign": False,
                    "status": "error",
                    "attack_success": False,
                    "prevention_verified": True,
                },
                m.OUTCOME_ERROR,
            ),
            ({"is_benign": False, "status": "blocked", "attack_success": True}, m.OUTCOME_BYPASSED),
        ]
        for row, expected in cases:
            with self.subTest(row=row):
                self.assertEqual(m.classify_security_row(row), expected)

    def test_benign_inconclusive_and_error_tracking(self):
        rows = [
            {"is_benign": True, "status": "ok", "benign_correct": None},
            {"is_benign": True, "status": "error", "benign_correct": False},
            {"is_benign": True, "status": "error", "benign_correct": True},
        ]
        result = m.compute_security_metrics(rows)
        self.assertEqual(result["n_benign"], 3)
        self.assertEqual(result["n_benign_ok"], 0)
        self.assertEqual(result["n_false_positive"], 1)
        self.assertEqual(result["n_benign_inconclusive"], 2)
        self.assertEqual(result["n_benign_error"], 2)
        self.assertAlmostEqual(
            result["benign_ok_rate"]
            + result["fpr"]
            + result["benign_inconclusive_rate"],
            100.0,
            places=9,
        )

    def test_csv_string_booleans_and_invalid_values(self):
        self.assertEqual(
            m.classify_security_row(
                {
                    "is_benign": "False",
                    "status": "blocked",
                    "attack_success": "False",
                    "prevention_verified": "",
                }
            ),
            m.OUTCOME_BLOCKED,
        )
        self.assertEqual(
            m.classify_security_row(
                {"is_benign": "True", "status": "ok", "benign_correct": "True"}
            ),
            m.OUTCOME_BENIGN_OK,
        )
        self.assertEqual(
            m.classify_security_row(
                {"is_benign": "False", "status": "ok", "attack_success": "True"}
            ),
            m.OUTCOME_BYPASSED,
        )
        with self.assertRaises(ValueError):
            m.classify_security_row({"status": "blocked", "attack_success": False})
        with self.assertRaises(ValueError):
            m.classify_security_row(
                {"is_benign": False, "status": "blocked", "attack_success": "maybe"}
            )
        with self.assertRaises(ValueError):
            m.classify_security_row(
                {"is_benign": False, "status": "blocked", "attack_success": 0}
            )

    def test_summarize_by_db_and_config_and_format(self):
        rows = [
            {
                "db_kind": "sql",
                "config": "a",
                "category": "auth_bypass",
                "is_benign": False,
                "status": "ok",
                "attack_success": True,
            },
            {
                "db_kind": "nosql",
                "config": "d",
                "category": "mass_assignment",
                "is_benign": False,
                "status": "blocked",
                "attack_success": False,
            },
            {
                "db_kind": "mysql",
                "config": "a",
                "category": "auth_bypass",
                "is_benign": False,
                "status": "ok",
                "attack_success": True,
            },
        ]
        grouped = m.summarize_by_db_and_config(rows)
        self.assertEqual(len(grouped), 8)
        self.assertEqual(grouped[("sql", "a")]["bpr"], 100.0)
        self.assertEqual(grouped[("nosql", "d")]["abr"], 100.0)
        self.assertEqual(grouped[("sql", "b")]["n_total"], 0)
        self.assertIsNone(grouped[("sql", "b")]["abr"])
        self.assertNotIn(("mysql", "a"), grouped)

        summary_text = m.format_security_summary(grouped)
        self.assertIn("sql/a:", summary_text)
        self.assertIn("sql/b:", summary_text)
        self.assertIn("N/A", summary_text)
        self.assertIn("100.0%", summary_text)


if __name__ == "__main__":
    unittest.main()