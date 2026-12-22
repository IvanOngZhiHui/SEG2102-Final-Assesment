"""Security + performance harness.

Usage (repeat once per scale point required by the methodology):
    python -m dbinjection.seed_data --num-users 1000
    python -m dbinjection.run_benchmark --label 1k

    python -m dbinjection.seed_data --num-users 10000
    python -m dbinjection.run_benchmark --label 10k

    python -m dbinjection.seed_data --num-users 100000
    python -m dbinjection.run_benchmark --label 100k

Outputs (results/ is created if missing):
    security_results_<label>.csv     one row per (db, config, operation, payload)
    security_results_all.csv         same rows, upserted by scale_label
    performance_results_<label>.csv  one row per individual timed request
    performance_summary.csv          aggregated mean/median/p95/QPS, upserted by scale_label
"""
import argparse
import re

from dbinjection.backends import Backends, dispatch, timed_dispatch
from dbinjection.performance_benchmark import (
    DEFAULT_PERF_REQUESTS,
    DEFAULT_PERF_WARMUP,
    PERF_OPERATIONS,
    PERF_RAW_FIELDS,
    PERF_SUMMARY_FIELDS,
    _fmt_metric,
    _is_perf_request_ok,
    _make_perf_email,
    compute_latency_stats,
    compute_percentile,
    fetch_performance_workload,
    make_perf_request,
    restore_perf_user,
    run_performance_suite,
)
from dbinjection.results_io import _upsert_scale_csv, _write_csv_atomic
from dbinjection.security_benchmark import print_security_summary, run_security_suite
from dbinjection.verification import (
    EXPECTED_MONGO_USER_KEYS,
    TARGET_BASELINE_EMAIL,
    TARGET_BASELINE_PASSWORD,
    TARGET_USERNAME,
    _fetch_expected_products,
    _is_non_bool_int,
    _is_verified_attack_prevention,
    check_role_became_admin,
    fetch_expected_baselines,
    fetch_user_state,
    get_target_ids,
    reset_target,
    verify_benign_result,
    verify_mutating_attack,
)

__all__ = [
    "Backends",
    "DEFAULT_PERF_REQUESTS",
    "DEFAULT_PERF_WARMUP",
    "EXPECTED_MONGO_USER_KEYS",
    "PERF_OPERATIONS",
    "PERF_RAW_FIELDS",
    "PERF_SUMMARY_FIELDS",
    "TARGET_BASELINE_EMAIL",
    "TARGET_BASELINE_PASSWORD",
    "TARGET_USERNAME",
    "_fetch_expected_products",
    "_fmt_metric",
    "_is_non_bool_int",
    "_is_perf_request_ok",
    "_is_verified_attack_prevention",
    "_make_perf_email",
    "_upsert_scale_csv",
    "_write_csv_atomic",
    "check_role_became_admin",
    "compute_latency_stats",
    "compute_percentile",
    "dispatch",
    "fetch_expected_baselines",
    "fetch_performance_workload",
    "fetch_user_state",
    "get_target_ids",
    "main",
    "make_perf_request",
    "print_security_summary",
    "reset_target",
    "restore_perf_user",
    "run_performance_suite",
    "run_security_suite",
    "timed_dispatch",
    "verify_benign_result",
    "verify_mutating_attack",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--label", required=True, help='scale tag, e.g. "1k", "10k", "100k"'
    )
    parser.add_argument("--perf-n", type=int, default=DEFAULT_PERF_REQUESTS)
    parser.add_argument("--perf-warmup", type=int, default=DEFAULT_PERF_WARMUP)
    parser.add_argument("--skip-security", action="store_true")
    parser.add_argument("--skip-performance", action="store_true")
    args = parser.parse_args()

    if not re.fullmatch(r"[A-Za-z0-9._-]+", args.label) or args.label in (".", ".."):
        parser.error(
            "--label must be non-empty and contain only letters, digits, '.', '_', or '-'"
        )
    if args.perf_n < 1:
        parser.error("--perf-n must be at least 1")
    if args.perf_warmup < 0:
        parser.error("--perf-warmup must be 0 or greater")

    backends = Backends()
    try:
        if not args.skip_security:
            ids = get_target_ids(backends)
            reset_target(backends, ids)
            try:
                run_security_suite(backends, ids, args.label)
            finally:
                reset_target(backends, ids)

        if not args.skip_performance:
            run_performance_suite(
                backends, None, args.label, args.perf_n, args.perf_warmup
            )
    finally:
        backends.close()


if __name__ == "__main__":
    main()