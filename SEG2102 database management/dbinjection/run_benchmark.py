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
    security_results_all.csv         same rows, appended across every run/label
    performance_results_<label>.csv  one row per individual timed request
    performance_summary.csv          aggregated mean/median/p95/QPS, appended across labels
"""
import argparse
import csv
import statistics
import time

import psycopg
from pymongo import MongoClient

from dbinjection import config
from dbinjection import handlers as h
from dbinjection.payloads import payload_list


# --------------------------------------------------------------------- #
# Connection / dispatch helpers
# --------------------------------------------------------------------- #

class Backends:
    def __init__(self):
        self.pg_admin = psycopg.connect(config.PG_DSN_ADMIN, autocommit=True)
        self.pg_full = psycopg.connect(config.PG_DSN_FULL, autocommit=True)
        self.pg_hardened = psycopg.connect(config.PG_DSN_HARDENED, autocommit=True)
        mongo = MongoClient(config.MONGO_URI)[config.MONGO_DB]
        self.mongo_users = mongo.users
        self.mongo_users_safe = mongo.users_safe
        self.mongo_products = mongo.products

    def pg_conn_for(self, cfg):
        return self.pg_hardened if cfg == "d" else self.pg_full

    def mongo_users_col_for(self, cfg, operation):
        if cfg == "d" and operation == "lookup":
            return self.mongo_users_safe
        return self.mongo_users

    def close(self):
        self.pg_admin.close()
        self.pg_full.close()
        self.pg_hardened.close()


def dispatch(backends: Backends, db_kind, cfg, operation, args):
    if db_kind == "sql":
        conn = backends.pg_conn_for(cfg)
        if operation in ("login", "lookup"):
            fn = h.PG_REGISTRY[(operation, cfg)]
        elif operation == "search":
            fn = h.PG_REGISTRY[("search", cfg)]
            conn = backends.pg_conn_for(cfg)
        else:  # profile
            fn = h.PG_REGISTRY[("profile", cfg)]
        return fn(conn, *args)
    else:
        col = (
            backends.mongo_products
            if operation == "search"
            else backends.mongo_users_col_for(cfg, operation)
        )
        fn = h.MONGO_REGISTRY[(operation, cfg)]
        return fn(col, *args)


def timed_dispatch(backends, db_kind, cfg, operation, args):
    t0 = time.perf_counter()
    result = dispatch(backends, db_kind, cfg, operation, args)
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

def run_security_suite(backends, ids, label):
    rows = []
    for db_kind in ("sql", "nosql"):
        for cfg in config.CONFIGS:
            for operation in ("login", "search", "lookup", "profile"):
                for name, category, args, is_benign, expected, verify in payload_list(db_kind, operation, ids):
                    if operation == "profile":
                        reset_target(backends, ids)

                    result, elapsed_ms = timed_dispatch(backends, db_kind, cfg, operation, args)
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
                        "config": cfg,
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
                    print(f"[{db_kind}/{cfg}/{operation}] {name:45s} -> {tag} (status={status})")

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    scale_path = config.RESULTS_DIR / f"security_results_{label}.csv"
    with open(scale_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    all_path = config.RESULTS_DIR / "security_results_all.csv"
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
        for cfg in config.CONFIGS:
            subset = [r for r in rows if r["db_kind"] == db_kind and r["config"] == cfg]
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
                f"  {db_kind}/{cfg}: ABR={abr:5.1f}% BPR={bpr:5.1f}% "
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
            for cfg in config.CONFIGS:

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
                    dispatch(backends, db_kind, cfg, operation, make_args(0))

                latencies = []
                oks = 0
                for i in range(n_requests):
                    result, ms = timed_dispatch(backends, db_kind, cfg, operation, make_args(i))
                    latencies.append(ms)
                    oks += int(result["status"] == "ok")
                    rows.append({
                        "scale_label": label, "db_kind": db_kind, "config": cfg,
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
                    "scale_label": label, "db_kind": db_kind, "config": cfg, "operation": operation,
                    "n": n_requests, "mean_ms": round(mean, 3), "median_ms": round(median, 3),
                    "p95_ms": round(p95, 3), "qps": round(qps, 1), "ok_count": oks,
                })
                print(
                    f"[{label}] {db_kind}/{cfg}/{operation}: "
                    f"mean={mean:.3f}ms median={median:.3f}ms p95={p95:.3f}ms qps~={qps:.1f} ok={oks}/{n_requests}"
                )

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.RESULTS_DIR / f"performance_results_{label}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    summary_path = config.RESULTS_DIR / "performance_summary.csv"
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