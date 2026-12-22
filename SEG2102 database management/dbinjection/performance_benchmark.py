"""Performance benchmark workload, latency statistics, and execution."""
import logging
import math
import statistics
import time

from dbinjection import config
from dbinjection.backends import Backends, dispatch
from dbinjection.results_io import _upsert_scale_csv, _write_csv_atomic
from dbinjection.verification import (
    EXPECTED_MONGO_USER_KEYS,
    _fetch_expected_products,
    _is_non_bool_int,
    fetch_user_state,
)

logger = logging.getLogger(__name__)

DEFAULT_PERF_REQUESTS = 1000
DEFAULT_PERF_WARMUP = 10
PERF_OPERATIONS = ("login", "search", "lookup", "profile")
PERF_RAW_FIELDS = [
    "scale_label",
    "db_kind",
    "config",
    "operation",
    "request_index",
    "status",
    "request_ok",
    "latency_ms",
    "error_detail",
]
PERF_SUMMARY_FIELDS = [
    "scale_label",
    "db_kind",
    "config",
    "operation",
    "n",
    "warmup_n",
    "ok_count",
    "failed_count",
    "error_count",
    "blocked_count",
    "mean_ms",
    "median_ms",
    "p95_ms",
    "qps",
]
PERF_WARMUP_FAILURE_FIELDS = [
    "scale_label",
    "db_kind",
    "config",
    "operation",
    "warmup_index",
    "status",
    "error_detail",
]


def compute_percentile(values: list[float], percentile: float) -> float | None:
    """Compute percentile using linear interpolation (inclusive, type 7)."""
    if not values:
        return None
    if not 0.0 <= percentile <= 100.0:
        raise ValueError(f"percentile must be in [0, 100], got {percentile!r}")
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    pos = (percentile / 100.0) * (len(ordered) - 1)
    lo = int(pos)
    hi = min(lo + 1, len(ordered) - 1)
    frac = pos - lo
    return float(ordered[lo] + frac * (ordered[hi] - ordered[lo]))


def compute_latency_stats(records: list[dict]) -> dict:
    """Aggregate latency and outcome counts; failed requests are excluded from latency/QPS."""
    n = len(records)
    ok_latencies = [float(r["latency_ms"]) for r in records if r["request_ok"]]
    ok_count = len(ok_latencies)
    failed_count = n - ok_count
    error_count = sum(1 for r in records if r["status"] == "error")
    blocked_count = sum(1 for r in records if r["status"] == "blocked")

    if ok_latencies:
        mean_ms = statistics.fmean(ok_latencies)
        median_ms = statistics.median(ok_latencies)
        p95_ms = compute_percentile(ok_latencies, 95.0)
        qps = (1000.0 / mean_ms) if mean_ms > 0 else None
    else:
        mean_ms = None
        median_ms = None
        p95_ms = None
        qps = None

    return {
        "n": n,
        "ok_count": ok_count,
        "failed_count": failed_count,
        "error_count": error_count,
        "blocked_count": blocked_count,
        "mean_ms": mean_ms,
        "median_ms": median_ms,
        "p95_ms": p95_ms,
        "qps": qps,
    }


def _make_perf_email(entry: dict) -> str:
    candidate = f"{entry['username']}.perf@lab.local"
    if candidate == entry["email"]:
        return f"{entry['username']}.perf2@lab.local"
    return candidate


def _normalize_product_row(row, db_kind: str):
    """Validate product dict schema/types and return a canonical sortable tuple."""
    expected_keys = (
        {"id", "name", "category", "price"}
        if db_kind == "sql"
        else {"name", "category", "price"}
    )
    if not isinstance(row, dict) or set(row.keys()) != expected_keys:
        return None
    if not isinstance(row["name"], str) or not isinstance(row["category"], str):
        return None
    price = row["price"]
    if (
        not isinstance(price, (int, float))
        or isinstance(price, bool)
        or not math.isfinite(price)
    ):
        return None
    if db_kind == "sql":
        if not _is_non_bool_int(row["id"]):
            return None
        return (row["name"], row["id"], row["category"], float(price))
    return (row["name"], row["category"], float(price))


def _check_user_matches(state, db_kind: str, entry: dict, expected_email: str):
    id_key = "id" if db_kind == "sql" else "uid"
    expected_id = entry["sql_id"] if db_kind == "sql" else entry["nosql_uid"]
    if state is None:
        return False, f"user={entry['username']!r} missing"
    if (
        state.get(id_key) == expected_id
        and state.get("email") == expected_email
        and state.get("role") == entry["role"]
        and state.get("password") == entry["password"]
        and not state.get("extra_keys")
    ):
        return True, ""
    return (
        False,
        f"id_ok={state.get(id_key) == expected_id}, "
        f"email={state.get('email')!r} (expected {expected_email!r}), "
        f"role={state.get('role')!r}, "
        f"password_changed={state.get('password') != entry['password']}, "
        f"extra_keys={state.get('extra_keys')}",
    )


def fetch_performance_workload(
    backends: Backends, max_users: int = 500, max_products: int = 50
) -> dict:
    """Load equivalent logical users and product keywords present in both databases."""
    with backends.pg_admin.cursor() as cur:
        cur.execute(
            "SELECT id, username, password, email, role FROM users "
            "WHERE role = 'user' ORDER BY id LIMIT %s",
            (max_users,),
        )
        pg_rows = cur.fetchall()
        if not pg_rows:
            cur.execute(
                "SELECT id, username, password, email, role FROM users "
                "ORDER BY id LIMIT %s",
                (max_users,),
            )
            pg_rows = cur.fetchall()

    usernames = [r[1] for r in pg_rows]
    mongo_docs = {}
    if usernames:
        for doc in backends.mongo_users.find(
            {"username": {"$in": usernames}},
            {"_id": 0, "uid": 1, "username": 1, "password": 1, "email": 1, "role": 1},
        ):
            mongo_docs[doc["username"]] = doc

    users = []
    for pg_id, username, password, email, role in pg_rows:
        doc = mongo_docs.get(username)
        if doc is None:
            continue
        if (
            doc.get("password") != password
            or doc.get("email") != email
            or doc.get("role") != role
        ):
            continue
        users.append({
            "username": username,
            "password": password,
            "email": email,
            "role": role,
            "sql_id": pg_id,
            "nosql_uid": doc["uid"],
        })
    if not users:
        raise RuntimeError(
            "No equivalent common users found in PostgreSQL and MongoDB for performance suite."
        )

    with backends.pg_admin.cursor() as cur:
        cur.execute("SELECT name FROM products ORDER BY id LIMIT %s", (max_products,))
        pg_names = list(dict.fromkeys(r[0] for r in cur.fetchall()))

    mongo_names = set()
    if pg_names:
        for doc in backends.mongo_products.find(
            {"name": {"$in": pg_names}},
            {"_id": 0, "name": 1},
        ):
            mongo_names.add(doc["name"])

    keywords = [name for name in pg_names if name in mongo_names]
    if not keywords:
        raise RuntimeError(
            "No equivalent common product keywords found in PostgreSQL and MongoDB for performance suite."
        )

    sql_counts = {}
    nosql_counts = {}
    sql_results = {}
    nosql_results = {}
    for kw in keywords:
        sql_rows = _fetch_expected_products(backends, "sql", kw)
        nosql_rows = _fetch_expected_products(backends, "nosql", kw)
        if not sql_rows:
            raise RuntimeError(
                f"Search keyword {kw!r} matched 0 PostgreSQL products."
            )
        sql_norm = [_normalize_product_row(r, "sql") for r in sql_rows]
        nosql_norm = [_normalize_product_row(r, "nosql") for r in nosql_rows]
        if any(n is None for n in sql_norm) or any(n is None for n in nosql_norm):
            raise RuntimeError(
                f"Invalid baseline product record schema/types for keyword {kw!r}."
            )
        sql_logical = sorted((n[0], n[2], n[3]) for n in sql_norm)
        nosql_logical = sorted((n[0], n[1], n[2]) for n in nosql_norm)
        if sql_logical != nosql_logical:
            raise RuntimeError(
                f"Search workload content mismatch for keyword {kw!r}: "
                f"sql_count={len(sql_rows)}, nosql_count={len(nosql_rows)}"
            )
        sql_counts[kw] = len(sql_rows)
        nosql_counts[kw] = len(nosql_rows)
        sql_results[kw] = sql_rows
        nosql_results[kw] = nosql_rows

    return {
        "users": users,
        "keywords": keywords,
        "expected_search_counts": {"sql": sql_counts, "nosql": nosql_counts},
        "expected_search_results": {"sql": sql_results, "nosql": nosql_results},
    }


def make_perf_request(workload: dict, db_kind: str, operation: str, idx: int):
    """Build equivalent handler args for the requested logical record index."""
    entry = workload["users"][idx % len(workload["users"])]
    kw = workload["keywords"][idx % len(workload["keywords"])]

    if operation == "login":
        return (entry["username"], entry["password"]), entry
    if operation == "search":
        args = (kw,) if db_kind == "sql" else ({"keyword": kw},)
        return args, kw
    if operation == "lookup":
        target_id = entry["sql_id"] if db_kind == "sql" else entry["nosql_uid"]
        return (target_id,), entry
    if operation == "profile":
        target_id = entry["sql_id"] if db_kind == "sql" else entry["nosql_uid"]
        perf_email = _make_perf_email(entry)
        args = (
            (target_id, perf_email)
            if db_kind == "sql"
            else (target_id, {"email": perf_email})
        )
        return args, entry
    raise ValueError(f"Unsupported performance operation: {operation!r}")


def restore_perf_user(backends: Backends, db_kind: str, entry: dict) -> None:
    """Restore a single user's baseline attributes and verify persisted state."""
    if db_kind == "sql":
        with backends.pg_admin.cursor() as cur:
            cur.execute(
                "UPDATE users SET role = %s, email = %s, password = %s WHERE id = %s",
                (entry["role"], entry["email"], entry["password"], entry["sql_id"]),
            )
            rowcount = getattr(cur, "rowcount", None)
            if rowcount is not None and rowcount != 1:
                raise RuntimeError(
                    f"sql restore affected {rowcount} row(s) for "
                    f"user={entry['username']!r} (id={entry['sql_id']!r})"
                )
    else:
        doc = backends.mongo_users.find_one({"uid": entry["nosql_uid"]})
        if doc is None:
            raise RuntimeError(
                f"nosql restore target missing for "
                f"user={entry['username']!r} (uid={entry['nosql_uid']!r})"
            )
        unset_fields = {
            k: "" for k in doc.keys() if k not in EXPECTED_MONGO_USER_KEYS
        }
        update_doc = {
            "$set": {
                "role": entry["role"],
                "email": entry["email"],
                "password": entry["password"],
            }
        }
        if unset_fields:
            update_doc["$unset"] = unset_fields
        result = backends.mongo_users.update_one({"uid": entry["nosql_uid"]}, update_doc)
        matched_count = getattr(result, "matched_count", None)
        if matched_count is not None and matched_count != 1:
            raise RuntimeError(
                f"nosql restore matched {matched_count} document(s) for "
                f"user={entry['username']!r} (uid={entry['nosql_uid']!r})"
            )

    state = fetch_user_state(backends, db_kind, entry["username"])
    ok, detail = _check_user_matches(state, db_kind, entry, entry["email"])
    if not ok:
        raise RuntimeError(
            f"{db_kind} restore verification failed for user={entry['username']!r}: {detail}"
        )


def _verify_profile_persisted(
    backends: Backends, db_kind: str, entry: dict, expected_email: str
) -> tuple[bool, bool, str]:
    """Verify persisted profile update before restoring baseline data.

    Returns:
        (ok, verification_errored, detail)
    """
    try:
        state = fetch_user_state(backends, db_kind, entry["username"])
    except Exception as exc:
        return (
            False,
            True,
            f"profile db verification failed: {type(exc).__name__}: {exc}",
        )

    ok, detail = _check_user_matches(state, db_kind, entry, expected_email)
    if ok:
        return True, False, ""
    return False, False, f"profile persisted state mismatch: {detail}"


def _is_perf_request_ok(db_kind: str, operation: str, target, result, workload: dict):
    """Validate response status and logical content for one performance request."""
    if (
        not isinstance(result, dict)
        or not isinstance(result.get("status"), str)
        or not result["status"].strip()
    ):
        return False, "error", f"invalid handler response: {result!r}"
    status = result["status"]
    data = result.get("data")
    if status != "ok":
        detail = str(data) if data is not None else f"unexpected status={status}"
        return False, status, detail

    if operation == "login":
        id_key = "id" if db_kind == "sql" else "uid"
        expected_id = target["sql_id"] if db_kind == "sql" else target["nosql_uid"]
        expected = {
            id_key: expected_id,
            "username": target["username"],
            "role": target["role"],
        }
        if (
            isinstance(data, dict)
            and set(data.keys()) == {id_key, "username", "role"}
            and _is_non_bool_int(data[id_key])
            and data == expected
        ):
            return True, status, ""
        return False, status, f"login data mismatch: expected {expected!r}, got {data!r}"

    if operation == "search":
        expected_rows = (
            workload.get("expected_search_results", {})
            .get(db_kind, {})
            .get(target)
        )
        if expected_rows is None:
            return (
                False,
                status,
                f"missing baseline search records for keyword={target!r}",
            )
        expected_norm = [_normalize_product_row(r, db_kind) for r in expected_rows]
        if any(k is None for k in expected_norm):
            return (
                False,
                status,
                f"invalid baseline search records for keyword={target!r}",
            )
        if not isinstance(data, list):
            return (
                False,
                status,
                f"search mismatch for keyword={target!r}: expected list, got {type(data).__name__}",
            )
        actual_norm = [_normalize_product_row(r, db_kind) for r in data]
        if any(k is None for k in actual_norm):
            return (
                False,
                status,
                f"search schema/type mismatch for keyword={target!r}",
            )
        if sorted(actual_norm) == sorted(expected_norm):
            return True, status, ""
        return (
            False,
            status,
            f"search content mismatch for keyword={target!r}: "
            f"expected {len(expected_rows)} exact matching record(s)",
        )

    if operation == "lookup":
        id_key = "id" if db_kind == "sql" else "uid"
        expected_id = target["sql_id"] if db_kind == "sql" else target["nosql_uid"]
        expected = {
            id_key: expected_id,
            "username": target["username"],
            "email": target["email"],
            "role": target["role"],
        }
        if (
            isinstance(data, list)
            and len(data) == 1
            and isinstance(data[0], dict)
            and set(data[0].keys()) == set(expected.keys())
            and _is_non_bool_int(data[0][id_key])
            and data[0] == expected
        ):
            return True, status, ""
        return False, status, f"lookup data mismatch: expected [{expected!r}], got {data!r}"

    if operation == "profile":
        if db_kind == "sql":
            ok = (
                isinstance(data, dict)
                and _is_non_bool_int(data.get("rows_affected"))
                and data.get("rows_affected") == 1
            )
        else:
            ok = (
                isinstance(data, dict)
                and _is_non_bool_int(data.get("matched"))
                and _is_non_bool_int(data.get("modified"))
                and data.get("matched") == 1
                and data.get("modified") == 1
            )
        if ok:
            return True, status, ""
        return False, status, f"unexpected profile update response: {data!r}"

    return False, status, f"unsupported operation: {operation!r}"


def _verify_request_result(
    backends: Backends,
    db_kind: str,
    operation: str,
    req_args,
    target,
    result,
    workload: dict,
):
    """Validate response content and (for profile) persisted DB state outside timing."""
    request_ok, status, error_detail = _is_perf_request_ok(
        db_kind, operation, target, result, workload
    )
    if operation != "profile":
        return request_ok, status, error_detail

    expected_email = req_args[1] if db_kind == "sql" else req_args[1]["email"]
    if request_ok:
        ok_state, verify_errored, state_err = _verify_profile_persisted(
            backends, db_kind, target, expected_email
        )
        if not ok_state:
            request_ok = False
            error_detail = state_err
            if verify_errored:
                status = "error"
        return request_ok, status, error_detail

    # Non-ok profile response: check for unexpected mutation before restoring.
    try:
        state = fetch_user_state(backends, db_kind, target["username"])
        ok_baseline, baseline_detail = _check_user_matches(
            state, db_kind, target, target["email"]
        )
        if not ok_baseline:
            error_detail = (
                f"{error_detail}; unexpected persisted DB mutation "
                f"despite status={status!r} ({baseline_detail})"
            )
    except Exception as exc:
        error_detail = (
            f"{error_detail}; profile db check failed: {type(exc).__name__}: {exc}"
        )
    return request_ok, status, error_detail


def _flush_warmup_failures(label: str, warmup_failures: list[dict]) -> None:
    warmup_path = config.RESULTS_DIR / f"performance_warmup_failures_{label}.csv"
    if warmup_failures:
        _write_csv_atomic(warmup_path, PERF_WARMUP_FAILURE_FIELDS, warmup_failures)
    elif warmup_path.exists():
        warmup_path.unlink(missing_ok=True)


def _restore_or_abort(
    backends: Backends,
    db_kind: str,
    cfg: str,
    operation: str,
    target: dict,
    label: str,
    phase: str,
    idx: int,
    warmup_failures: list[dict],
) -> None:
    try:
        restore_perf_user(backends, db_kind, target)
    except Exception as exc:
        _flush_warmup_failures(label, warmup_failures)
        msg = (
            f"Aborting performance suite [{label}] {db_kind}/{cfg}/{operation} "
            f"({phase}[{idx}]): state restoration failed for "
            f"user={target['username']!r}: {type(exc).__name__}: {exc}"
        )
        logger.error(msg)
        raise RuntimeError(msg) from exc


def _fmt_metric(value: float | None, decimals: int = 3, suffix: str = "") -> str:
    return "N/A" if value is None else f"{value:.{decimals}f}{suffix}"


def run_performance_suite(
    backends,
    ids=None,
    label: str = "default",
    n_requests: int = DEFAULT_PERF_REQUESTS,
    n_warmup: int = DEFAULT_PERF_WARMUP,
):
    if n_requests < 1:
        raise ValueError(f"n_requests must be >= 1, got {n_requests}")
    if n_warmup < 0:
        raise ValueError(f"n_warmup must be >= 0, got {n_warmup}")

    workload = fetch_performance_workload(backends)
    rows = []
    summary_rows = []
    warmup_failures = []

    for operation in PERF_OPERATIONS:
        for db_kind in ("sql", "nosql"):
            for cfg in config.CONFIGS:
                restored_before_use = set()
                combo_warmup_failures = 0

                # Warm-up requests are verified, restored, and excluded from reported latency/QPS.
                for w_idx in range(n_warmup):
                    req_args, target = make_perf_request(workload, db_kind, operation, w_idx)
                    if operation == "profile" and target["username"] not in restored_before_use:
                        _restore_or_abort(
                            backends,
                            db_kind,
                            cfg,
                            operation,
                            target,
                            label,
                            "warmup_pre_reset",
                            w_idx,
                            warmup_failures,
                        )
                        restored_before_use.add(target["username"])

                    try:
                        try:
                            result = dispatch(backends, db_kind, cfg, operation, req_args)
                        except Exception as exc:
                            result = {
                                "status": "error",
                                "data": f"{type(exc).__name__}: {exc}",
                            }
                        warmup_ok, warmup_status, warmup_detail = _verify_request_result(
                            backends, db_kind, operation, req_args, target, result, workload
                        )
                        if not warmup_ok:
                            combo_warmup_failures += 1
                            warmup_failures.append({
                                "scale_label": label,
                                "db_kind": db_kind,
                                "config": cfg,
                                "operation": operation,
                                "warmup_index": w_idx,
                                "status": warmup_status,
                                "error_detail": warmup_detail,
                            })
                            msg = (
                                f"[{label}] WARNING {db_kind}/{cfg}/{operation} "
                                f"warmup[{w_idx}] failed (status={warmup_status}): {warmup_detail}"
                            )
                            logger.warning(msg)
                            print(msg)
                    finally:
                        if operation == "profile":
                            _restore_or_abort(
                                backends,
                                db_kind,
                                cfg,
                                operation,
                                target,
                                label,
                                "warmup_restore",
                                w_idx,
                                warmup_failures,
                            )

                op_records = []
                for req_idx in range(n_requests):
                    req_args, target = make_perf_request(workload, db_kind, operation, req_idx)
                    if operation == "profile" and target["username"] not in restored_before_use:
                        _restore_or_abort(
                            backends,
                            db_kind,
                            cfg,
                            operation,
                            target,
                            label,
                            "measured_pre_reset",
                            req_idx,
                            warmup_failures,
                        )
                        restored_before_use.add(target["username"])

                    # Measure only the operation dispatch; verification and restoration stay outside.
                    t0 = time.perf_counter()
                    try:
                        result = dispatch(backends, db_kind, cfg, operation, req_args)
                        elapsed_ms = (time.perf_counter() - t0) * 1000
                    except Exception as exc:
                        elapsed_ms = (time.perf_counter() - t0) * 1000
                        result = {
                            "status": "error",
                            "data": f"{type(exc).__name__}: {exc}",
                        }

                    try:
                        request_ok, status, error_detail = _verify_request_result(
                            backends, db_kind, operation, req_args, target, result, workload
                        )
                    finally:
                        if operation == "profile":
                            _restore_or_abort(
                                backends,
                                db_kind,
                                cfg,
                                operation,
                                target,
                                label,
                                "measured_restore",
                                req_idx,
                                warmup_failures,
                            )

                    op_records.append({
                        "status": status,
                        "request_ok": request_ok,
                        "latency_ms": elapsed_ms,
                    })
                    rows.append({
                        "scale_label": label,
                        "db_kind": db_kind,
                        "config": cfg,
                        "operation": operation,
                        "request_index": req_idx,
                        "status": status,
                        "request_ok": request_ok,
                        "latency_ms": round(elapsed_ms, 3),
                        "error_detail": error_detail,
                    })

                stats = compute_latency_stats(op_records)
                summary_rows.append({
                    "scale_label": label,
                    "db_kind": db_kind,
                    "config": cfg,
                    "operation": operation,
                    "n": stats["n"],
                    "warmup_n": n_warmup,
                    "ok_count": stats["ok_count"],
                    "failed_count": stats["failed_count"],
                    "error_count": stats["error_count"],
                    "blocked_count": stats["blocked_count"],
                    "mean_ms": round(stats["mean_ms"], 3) if stats["mean_ms"] is not None else None,
                    "median_ms": round(stats["median_ms"], 3) if stats["median_ms"] is not None else None,
                    "p95_ms": round(stats["p95_ms"], 3) if stats["p95_ms"] is not None else None,
                    "qps": round(stats["qps"], 1) if stats["qps"] is not None else None,
                })
                fail_note = (
                    f" WARNING: {stats['failed_count']}/{stats['n']} failed"
                    if stats["failed_count"]
                    else ""
                )
                warmup_note = (
                    f" WARMUP_FAILED: {combo_warmup_failures}/{n_warmup}"
                    if combo_warmup_failures
                    else ""
                )
                print(
                    f"[{label}] {db_kind}/{cfg}/{operation}: "
                    f"mean={_fmt_metric(stats['mean_ms'], 3, 'ms')} "
                    f"median={_fmt_metric(stats['median_ms'], 3, 'ms')} "
                    f"p95={_fmt_metric(stats['p95_ms'], 3, 'ms')} "
                    f"qps~={_fmt_metric(stats['qps'], 1)} "
                    f"ok={stats['ok_count']}/{stats['n']}{fail_note}{warmup_note}"
                )

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = config.RESULTS_DIR / f"performance_results_{label}.csv"
    _write_csv_atomic(raw_path, PERF_RAW_FIELDS, rows)

    summary_path = config.RESULTS_DIR / "performance_summary.csv"
    _upsert_scale_csv(summary_path, PERF_SUMMARY_FIELDS, summary_rows, label)

    _flush_warmup_failures(label, warmup_failures)

    return rows, summary_rows