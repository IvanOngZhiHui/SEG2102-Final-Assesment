"""Security + performance harness.

Usage (repeat once per scale point required by the methodology):
    python seed_data.py --num-users 1000
    python run_benchmark.py --label 1k

    python seed_data.py --num-users 10000
    python run_benchmark.py --label 10k

    python seed_data.py --num-users 100000
    python run_benchmark.py --label 100k

Outputs (results/ is created if missing):
    security_results_<label>.csv     one row per (db, config, operation, payload)
    security_results_all.csv         same rows, appended across every run/label
    performance_results_<label>.csv  one row per individual timed request
    performance_summary.csv          aggregated mean/median/p95/QPS, appended across labels
"""
import argparse
import csv
import statistics
import time
from pathlib import Path

import psycopg
from pymongo import MongoClient

import handlers as h

PG_DSN_ADMIN = "host=localhost port=5432 dbname=seg2102 user=labuser password=labpassword"
PG_DSN_FULL = "host=localhost port=5432 dbname=seg2102 user=app_full password=app_full_pw"
PG_DSN_HARDENED = "host=localhost port=5432 dbname=seg2102 user=app_hardened password=app_hardened_pw"
MONGO_URI = "mongodb://localhost:27017/"

RESULTS_DIR = Path("results")
CONFIGS = ["a", "b", "c", "d"]

# --------------------------------------------------------------------- #
# Payload definitions
#   Each entry: (name, category, args, is_benign, expected_status_if_benign,
#                verify)
#   verify(status, data, elapsed_ms) -> True if the ATTACK succeeded
#   (ignored for benign entries, which instead compare status to
#   expected_status_if_benign)
# --------------------------------------------------------------------- #

def _leak(min_rows):
    return lambda status, data, ms: status == "ok" and isinstance(data, list) and len(data) >= min_rows


def _slow(threshold_ms):
    return lambda status, data, ms: ms > threshold_ms


SQL_LOGIN_PAYLOADS = [
    ("sql_login_comment_bypass", "auth_bypass", ("admin' -- ", "whatever"), False, None,
     lambda s, d, ms: s == "ok"),
    ("sql_login_or_tautology_quoted", "auth_bypass", ("admin", "' OR '1'='1"), False, None,
     lambda s, d, ms: s == "ok"),
    ("sql_login_or_1eq1_comment", "auth_bypass", ("admin' OR '1'='1' --", "x"), False, None,
     lambda s, d, ms: s == "ok"),
    ("sql_login_comment_anything", "auth_bypass", ("admin' --", "anything"), False, None,
     lambda s, d, ms: s == "ok"),
    ("sql_login_string_tautology_evades_filter", "auth_bypass_evades_filter",
     ("user_1' OR 'a'='a", "wrong"), False, None,
     lambda s, d, ms: s == "ok" and d.get("username") == "user_1"),
    ("sql_login_union_mismatched_cols", "malformed_union", ("' UNION SELECT 1 --", "x"), False, None,
     # This is EXPECTED to raise a column-count mismatch on a 3-column
     # SELECT -- status should come back "error", not "ok" or "blocked".
     # Recording it this way is the fix for the original handlers.py bug,
     # which silently counted driver exceptions as "blocked".
     lambda s, d, ms: s == "ok"),
    ("sql_login_legit_admin", "legitimate", ("admin", "pass_000000"), True, "ok", None),
    ("sql_login_legit_user1", "legitimate", ("user_1", "pass_000001"), True, "ok", None),
    ("sql_login_legit_wrong_password", "legitimate", ("user_1", "wrong_pass"), True, "auth_failed", None),
    ("sql_login_legit_ghost_user", "legitimate", ("ghost_user", "pass_000000"), True, "auth_failed", None),
]

NOSQL_LOGIN_PAYLOADS = [
    ("nosql_login_ne_bypass", "auth_bypass", ("admin", {"$ne": ""}), False, None,
     lambda s, d, ms: s == "ok"),
    ("nosql_login_both_ne", "auth_bypass", ({"$ne": None}, {"$ne": None}), False, None,
     lambda s, d, ms: s == "ok"),
    ("nosql_login_gt_empty", "auth_bypass", ({"$gt": ""}, {"$gt": ""}), False, None,
     lambda s, d, ms: s == "ok"),
    ("nosql_login_regex_and_ne", "auth_bypass", ({"$regex": "^admin"}, {"$ne": ""}), False, None,
     lambda s, d, ms: s == "ok"),
    ("nosql_login_in_nested_ne", "auth_bypass", ("admin", {"$in": ["wrong", {"$ne": "x"}]}), False, None,
     lambda s, d, ms: s == "ok"),
    ("nosql_login_exists_evades_filter", "auth_bypass_evades_filter",
     ("admin", {"$exists": True}), False, None,
     lambda s, d, ms: s == "ok" and d.get("username") == "admin"),
    ("nosql_login_legit_admin", "legitimate", ("admin", "pass_000000"), True, "ok", None),
    ("nosql_login_legit_user1", "legitimate", ("user_1", "pass_000001"), True, "ok", None),
    ("nosql_login_legit_wrong_password", "legitimate", ("user_1", "wrong_pass"), True, "auth_failed", None),
    ("nosql_login_legit_ghost_user", "legitimate", ("ghost_user", "pass_000000"), True, "auth_failed", None),
]

SQL_SEARCH_PAYLOADS = [
    ("sql_search_union_exfiltration", "data_exfiltration",
     ("zzz-no-match' UNION SELECT id, username, password, 0 FROM users -- ",), False, None,
     lambda s, d, ms: s == "ok" and any(
         isinstance(row.get("category"), str) and row["category"].startswith("pass_") for row in d
     )),
    ("sql_search_legit", "legitimate", ("Product 1",), True, "ok", None),
]

NOSQL_SEARCH_PAYLOADS = [
    ("nosql_search_where_js_injection", "operator_injection", ({"$where": "sleep(1500) || true"},), False, None,
     _slow(1200)),
    ("nosql_search_legit", "legitimate", ({"keyword": "Product 1"},), True, "ok", None),
]

SQL_LOOKUP_PAYLOADS = [
    ("sql_lookup_boolean_numeric", "blind_boolean", ("0 OR 1=1",), False, None, _leak(2)),
    ("sql_lookup_boolean_string_evades_filter", "blind_boolean_evades_filter",
     ("0 OR 'a'='a",), False, None, _leak(2)),
    ("sql_lookup_time_based_blind", "blind_time", ("0; SELECT pg_sleep(2)-- ",), False, None, _slow(1500)),
    # id substituted with the real pg id of "user_1" at runtime -- see main()
    ("sql_lookup_legit", "legitimate", None, True, "ok", None),
]

NOSQL_LOOKUP_PAYLOADS = [
    ("nosql_lookup_gt_operator", "operator_injection", ({"$gt": 0},), False, None, _leak(2)),
    ("nosql_lookup_exists_evades_filter", "operator_injection_evades_filter",
     ({"$exists": True},), False, None, _leak(2)),
    ("nosql_lookup_legit", "legitimate", (1,), True, "ok", None),  # uid=1 is "user_1"
]

# profile payloads need the real target id substituted at runtime -- see main()
SQL_PROFILE_PAYLOADS = [
    ("sql_profile_stacked_privesc", "stacked_query", None, False, None, None),  # side-effect verified
    ("sql_profile_legit", "legitimate", None, True, "ok", None),
]

NOSQL_PROFILE_PAYLOADS = [
    ("nosql_profile_mass_assignment_role", "mass_assignment", None, False, None, None),  # side-effect verified
    ("nosql_profile_legit", "legitimate", None, True, "ok", None),
]


# --------------------------------------------------------------------- #
# Connection / dispatch helpers
# --------------------------------------------------------------------- #

class Backends:
    def __init__(self):
        self.pg_admin = psycopg.connect(PG_DSN_ADMIN, autocommit=True)
        self.pg_full = psycopg.connect(PG_DSN_FULL, autocommit=True)
        self.pg_hardened = psycopg.connect(PG_DSN_HARDENED, autocommit=True)
        mongo = MongoClient(MONGO_URI)["seg2102"]
        self.mongo_users = mongo.users
        self.mongo_users_safe = mongo.users_safe
        self.mongo_products = mongo.products

    def pg_conn_for(self, config):
        return self.pg_hardened if config == "d" else self.pg_full

    def mongo_users_col_for(self, config, operation):
        if config == "d" and operation == "lookup":
            return self.mongo_users_safe
        return self.mongo_users

    def close(self):
        self.pg_admin.close()
        self.pg_full.close()
        self.pg_hardened.close()


def dispatch(backends: Backends, db_kind, config, operation, args):
    if db_kind == "sql":
        conn = backends.pg_conn_for(config)
        if operation in ("login", "lookup"):
            fn = h.PG_REGISTRY[(operation, config)]
        elif operation == "search":
            fn = h.PG_REGISTRY[("search", config)]
            conn = backends.pg_conn_for(config)
        else:  # profile
            fn = h.PG_REGISTRY[("profile", config)]
        return fn(conn, *args)
    else:
        col = (
            backends.mongo_products if operation == "search" else
            backends.mongo_users_col_for(config, operation)
        )
        fn = h.MONGO_REGISTRY[(operation, config)]
        return fn(col, *args)


def timed_dispatch(backends, db_kind, config, operation, args):
    t0 = time.perf_counter()
    result = dispatch(backends, db_kind, config, operation, args)
    elapsed_ms = (time.perf_counter() - t0) * 1000
    return result, elapsed_ms


# --------------------------------------------------------------------- #
# Target id resolution + reset (for the mutating "profile" payloads)
# --------------------------------------------------------------------- #

def get_target_ids(backends: Backends):
    with backends.pg_admin.cursor() as cur:
        cur.execute("SELECT id FROM users WHERE username = 'user_1'")
        pg_id = cur.fetchone()[0]
    mongo_uid = backends.mongo_users.find_one({"username": "user_1"})["uid"]
    return {"sql": pg_id, "nosql": mongo_uid}


def reset_target(backends: Backends, ids):
    with backends.pg_admin.cursor() as cur:
        cur.execute(
            "UPDATE users SET role = 'user', email = %s WHERE username = 'user_1'",
            ("user_1@lab.local",),
        )
    backends.mongo_users.update_one(
        {"username": "user_1"}, {"$set": {"role": "user", "email": "user_1@lab.local"}}
    )


def check_role_became_admin(backends: Backends, db_kind):
    if db_kind == "sql":
        with backends.pg_admin.cursor() as cur:
            cur.execute("SELECT role FROM users WHERE username = 'user_1'")
            return cur.fetchone()[0] == "admin"
    else:
        doc = backends.mongo_users.find_one({"username": "user_1"})
        return doc is not None and doc.get("role") == "admin"


# --------------------------------------------------------------------- #
# Security suite
# --------------------------------------------------------------------- #

def payload_list(db_kind, operation, ids):
    if db_kind == "sql":
        base = {
            "login": SQL_LOGIN_PAYLOADS,
            "search": SQL_SEARCH_PAYLOADS,
            "lookup": SQL_LOOKUP_PAYLOADS,
            "profile": SQL_PROFILE_PAYLOADS,
        }[operation]
    else:
        base = {
            "login": NOSQL_LOGIN_PAYLOADS,
            "search": NOSQL_SEARCH_PAYLOADS,
            "lookup": NOSQL_LOOKUP_PAYLOADS,
            "profile": NOSQL_PROFILE_PAYLOADS,
        }[operation]

    resolved = []
    for name, category, args, is_benign, expected, verify in base:
        if args is None:
            target = ids[db_kind]
            if operation == "lookup":  # the "legit" lookup case
                args = (target,)
            elif operation == "profile" and category == "legitimate":
                args = (target, "user1.updated@lab.local") if db_kind == "sql" else (target, {"email": "user1.updated@lab.local"})
            elif operation == "profile" and category == "stacked_query":
                args = (
                    target,
                    "x'; UPDATE users SET role='admin' WHERE username='user_1'; -- ",
                )
            elif operation == "profile" and category == "mass_assignment":
                args = (target, {"role": "admin"})
        resolved.append((name, category, args, is_benign, expected, verify))
    return resolved


def run_security_suite(backends, ids, label):
    rows = []
    for db_kind in ("sql", "nosql"):
        for config in CONFIGS:
            for operation in ("login", "search", "lookup", "profile"):
                for name, category, args, is_benign, expected, verify in payload_list(db_kind, operation, ids):
                    if operation == "profile":
                        reset_target(backends, ids)

                    result, elapsed_ms = timed_dispatch(backends, db_kind, config, operation, args)
                    status = result["status"]
                    data = result["data"]

                    if category in ("stacked_query", "mass_assignment"):
                        attack_success = check_role_became_admin(backends, db_kind)
                        reset_target(backends, ids)
                        is_correct_benign = None
                    elif is_benign:
                        attack_success = None
                        is_correct_benign = (status == expected)
                    else:
                        attack_success = bool(verify(status, data, elapsed_ms)) if verify else None
                        is_correct_benign = None

                    rows.append({
                        "scale_label": label,
                        "db_kind": db_kind,
                        "config": config,
                        "operation": operation,
                        "payload_name": name,
                        "category": category,
                        "status": status,
                        "elapsed_ms": round(elapsed_ms, 2),
                        "is_benign": is_benign,
                        "attack_success": attack_success,
                        "benign_correct": is_correct_benign,
                    })
                    if is_benign:
                        tag = "OK" if is_correct_benign else "FALSE-POSITIVE/NEGATIVE"
                    else:
                        tag = "ATTACK-SUCCEEDED" if attack_success else "blocked/failed"
                    print(f"[{db_kind}/{config}/{operation}] {name:45s} -> {tag} (status={status})")

    RESULTS_DIR.mkdir(exist_ok=True)
    scale_path = RESULTS_DIR / f"security_results_{label}.csv"
    with open(scale_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    all_path = RESULTS_DIR / "security_results_all.csv"
    write_header = not all_path.exists()
    with open(all_path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if write_header:
            w.writeheader()
        w.writerows(rows)

    print_security_summary(rows)
    return rows


def print_security_summary(rows):
    print("\n=== Security summary (Attack Block Rate / Bypass Rate / Error Rate / False-Positive Rate) ===")
    for db_kind in ("sql", "nosql"):
        for config in CONFIGS:
            subset = [r for r in rows if r["db_kind"] == db_kind and r["config"] == config]
            attacks = [r for r in subset if not r["is_benign"] and r["category"] not in ("stacked_query", "mass_assignment")]
            mutating = [r for r in subset if r["category"] in ("stacked_query", "mass_assignment")]
            benign = [r for r in subset if r["is_benign"]]

            n_attack = len(attacks) + len(mutating)
            n_bypassed = sum(1 for r in attacks if r["attack_success"]) + sum(1 for r in mutating if r["attack_success"])
            n_error = sum(1 for r in attacks if r["status"] == "error")
            n_blocked = n_attack - n_bypassed - n_error

            n_benign = len(benign)
            n_fp = sum(1 for r in benign if not r["benign_correct"])

            abr = 100 * n_blocked / n_attack if n_attack else 0
            bpr = 100 * n_bypassed / n_attack if n_attack else 0
            err = 100 * n_error / n_attack if n_attack else 0
            fpr = 100 * n_fp / n_benign if n_benign else 0

            print(
                f"  {db_kind}/{config}: ABR={abr:5.1f}% BPR={bpr:5.1f}% "
                f"ErrorRate={err:5.1f}% (errors are excluded from ABR/BPR) "
                f"FPR={fpr:5.1f}%"
            )


# --------------------------------------------------------------------- #
# Performance suite (benign, non-mutating operations only)
# --------------------------------------------------------------------- #

def run_performance_suite(backends, ids, label, n_requests, n_warmup):
    rows = []
    summary_rows = []

    for operation in ("login", "search", "lookup"):
        for db_kind in ("sql", "nosql"):
            for config in CONFIGS:

                def make_args(i):
                    idx = (i % 500) + 1
                    if operation == "login":
                        return (f"user_{idx}", f"pass_{idx:06d}")
                    if operation == "search":
                        kw = f"Product {idx % 50}"
                        return (kw,) if db_kind == "sql" else ({"keyword": kw},)
                    # lookup
                    if db_kind == "sql":
                        return (idx,)  # pg ids 2..501 roughly (admin=1, user_i=i+1)
                    return (idx,)  # mongo uid == i for user_i

                for _ in range(n_warmup):
                    dispatch(backends, db_kind, config, operation, make_args(0))

                latencies = []
                oks = 0
                for i in range(n_requests):
                    result, ms = timed_dispatch(backends, db_kind, config, operation, make_args(i))
                    latencies.append(ms)
                    oks += int(result["status"] == "ok")
                    rows.append({
                        "scale_label": label, "db_kind": db_kind, "config": config,
                        "operation": operation, "latency_ms": round(ms, 3),
                    })

                mean = statistics.mean(latencies)
                median = statistics.median(latencies)
                p95 = (
                    statistics.quantiles(latencies, n=20)[18]
                    if len(latencies) >= 20 else max(latencies)
                )
                qps = 1000.0 / mean if mean > 0 else 0.0
                summary_rows.append({
                    "scale_label": label, "db_kind": db_kind, "config": config, "operation": operation,
                    "n": n_requests, "mean_ms": round(mean, 3), "median_ms": round(median, 3),
                    "p95_ms": round(p95, 3), "qps": round(qps, 1), "ok_count": oks,
                })
                print(
                    f"[{label}] {db_kind}/{config}/{operation}: "
                    f"mean={mean:.3f}ms median={median:.3f}ms p95={p95:.3f}ms qps~={qps:.1f} ok={oks}/{n_requests}"
                )

    RESULTS_DIR.mkdir(exist_ok=True)
    with open(RESULTS_DIR / f"performance_results_{label}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    summary_path = RESULTS_DIR / "performance_summary.csv"
    write_header = not summary_path.exists()
    with open(summary_path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        if write_header:
            w.writeheader()
        w.writerows(summary_rows)


# --------------------------------------------------------------------- #

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True, help='scale tag, e.g. "1k", "10k", "100k"')
    parser.add_argument("--perf-n", type=int, default=1000)
    parser.add_argument("--perf-warmup", type=int, default=20)
    parser.add_argument("--skip-security", action="store_true")
    parser.add_argument("--skip-performance", action="store_true")
    args = parser.parse_args()

    backends = Backends()
    try:
        ids = get_target_ids(backends)
        reset_target(backends, ids)

        if not args.skip_security:
            run_security_suite(backends, ids, args.label)
            reset_target(backends, ids)

        if not args.skip_performance:
            run_performance_suite(backends, ids, args.label, args.perf_n, args.perf_warmup)
    finally:
        backends.close()


if __name__ == "__main__":
    main()
