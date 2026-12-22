"""Security benchmark execution and summary formatting."""
import re
import time

from dbinjection import config
from dbinjection import metrics
from dbinjection.backends import dispatch
from dbinjection.payloads import payload_list
from dbinjection.results_io import _upsert_scale_csv, _write_csv_atomic
from dbinjection.verification import (
    TARGET_BASELINE_EMAIL,
    TARGET_BASELINE_PASSWORD,
    TARGET_USERNAME,
    _is_verified_attack_prevention,
    fetch_expected_baselines,
    fetch_user_state,
    reset_target,
    verify_benign_result,
    verify_mutating_attack,
)

_ERROR_STATUSES = frozenset(
    {
        "error",
        "db_error",
        "driver_error",
        "connection_error",
        "operational_error",
        "interface_error",
        "database_error",
    }
)
_TIMEOUT_STATUSES = frozenset(
    {
        "timeout",
        "timed_out",
        "query_timeout",
        "lock_timeout",
        "statement_timeout",
        "execution_timeout",
        "socket_timeout",
    }
)
_TIMEOUT_TYPE_MARKERS = (
    "timeout",
    "timedout",
    "querycanceled",
    "locknotavailable",
)
_TIMEOUT_MSG_MARKERS = (
    "statement timeout",
    "lock timeout",
    "canceling statement",
    "exceeded time limit",
    "maxtimems",
    "max time",
    "timed out",
    "timeout",
    "querycanceled",
    "lock not available",
)


def _normalize_status(status) -> str:
    return status.strip().lower() if isinstance(status, str) else ""


def _is_timeout_exception(exc: BaseException) -> bool:
    if isinstance(exc, TimeoutError):
        return True
    for cls in type(exc).__mro__:
        cls_name = cls.__name__.lower()
        if any(marker in cls_name for marker in _TIMEOUT_TYPE_MARKERS):
            return True
    msg = str(exc).lower()
    return any(marker in msg for marker in _TIMEOUT_MSG_MARKERS)


def _classify_execution_error(
    raw_status: str, data, raised_exc: BaseException | None
) -> str | None:
    """Return 'database timeout', 'database/driver error', or None if not an error."""
    normalized = _normalize_status(raw_status)
    if raised_exc is not None:
        return (
            "database timeout"
            if _is_timeout_exception(raised_exc)
            else "database/driver error"
        )
    if normalized in _TIMEOUT_STATUSES:
        return "database timeout"
    if normalized in _ERROR_STATUSES:
        msg = str(data).lower() if data is not None else ""
        if any(marker in msg for marker in _TIMEOUT_MSG_MARKERS):
            return "database timeout"
        return "database/driver error"
    return None


def _format_error_detail(
    error_kind: str, raw_status: str, data, elapsed_ms: float
) -> str:
    normalized = _normalize_status(raw_status)
    data_text = str(data).strip() if data is not None else ""
    if normalized and normalized != "error":
        source = (
            f"status={raw_status!r}: {data_text}"
            if data_text
            else f"status={raw_status!r}"
        )
    else:
        source = data_text
    head = f"{error_kind} ({source})" if source else error_kind
    return (
        f"{head}; elapsed time ({elapsed_ms:.2f}ms) alone is not treated as attack success"
    )


def _verify_user_baseline(backends, ids, db_kind):
    """Independently verify that the target user matches baseline state."""
    state = fetch_user_state(backends, db_kind, TARGET_USERNAME)
    if state is None:
        return False, f"{db_kind} target user {TARGET_USERNAME!r} missing after reset"
    id_key = "id" if db_kind == "sql" else "uid"
    if (
        state.get(id_key) != ids[db_kind]
        or state.get("role") != "user"
        or state.get("email") != TARGET_BASELINE_EMAIL
        or state.get("password") != TARGET_BASELINE_PASSWORD
        or state.get("extra_keys")
    ):
        return (
            False,
            f"{db_kind} baseline mismatch after reset: "
            f"id_ok={state.get(id_key) == ids[db_kind]}, "
            f"role={state.get('role')!r}, "
            f"email_ok={state.get('email') == TARGET_BASELINE_EMAIL}, "
            f"password_ok={state.get('password') == TARGET_BASELINE_PASSWORD}, "
            f"extra_keys={state.get('extra_keys')}",
        )
    return True, ""


def _reset_and_verify_target(backends, ids):
    """Reset target user in both databases and independently verify baseline state.

    Returns:
        (ok, failed_dbs, detail)
    """
    failed_dbs = set()
    reasons = []
    try:
        reset_target(backends, ids)
    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"
        reasons.append(msg)
        low = msg.lower()
        sql_mentioned = bool(re.search(r"\bsql reset failed:", low))
        nosql_mentioned = bool(re.search(r"\bnosql reset failed:", low))
        if sql_mentioned and not nosql_mentioned:
            failed_dbs.add("sql")
        elif nosql_mentioned and not sql_mentioned:
            failed_dbs.add("nosql")
        else:
            failed_dbs.update(("sql", "nosql"))

    for kind in ("sql", "nosql"):
        if kind in failed_dbs:
            continue
        try:
            ok, reason = _verify_user_baseline(backends, ids, kind)
        except Exception as exc:
            ok = False
            reason = f"{kind} post-reset verification failed: {type(exc).__name__}: {exc}"
        if not ok:
            failed_dbs.add(kind)
            reasons.append(reason)

    return not failed_dbs, failed_dbs, "; ".join(reasons)


def run_security_suite(backends, ids, label):
    baselines = fetch_expected_baselines(backends)
    rows = []
    contaminated_dbs: dict[str, str] = {}

    for db_kind in ("sql", "nosql"):
        for cfg in config.CONFIGS:
            for operation in ("login", "search", "lookup", "profile"):
                for name, category, args, is_benign, expected, verify in payload_list(
                    db_kind, operation, ids
                ):
                    is_mutating = category in metrics.MUTATING_CATEGORIES
                    needs_reset = (operation == "profile") or is_mutating

                    attack_success = None
                    prevention_verified = False if not is_benign else None
                    benign_correct = None
                    state_verified = None
                    state_restored = None
                    verification_detail = ""
                    elapsed_ms = 0.0
                    status = "error"
                    error_kind = None

                    if db_kind in contaminated_dbs:
                        state_verified = False
                        state_restored = False
                        verification_detail = (
                            "skipped due to prior state restoration failure: "
                            f"{contaminated_dbs[db_kind]}"
                        )
                    else:
                        pre_reset_error = None
                        if needs_reset:
                            ok_reset, failed_dbs, detail = _reset_and_verify_target(
                                backends, ids
                            )
                            if not ok_reset:
                                for bad_db in failed_dbs:
                                    contaminated_dbs[bad_db] = detail
                                pre_reset_error = f"pre-test reset failed: {detail}"
                                state_restored = False

                        if pre_reset_error is not None:
                            state_verified = False
                            verification_detail = pre_reset_error
                        else:
                            try:
                                raised_exc = None
                                t0 = time.perf_counter()
                                try:
                                    result = dispatch(backends, db_kind, cfg, operation, args)
                                    elapsed_ms = (time.perf_counter() - t0) * 1000
                                except Exception as exc:
                                    elapsed_ms = (time.perf_counter() - t0) * 1000
                                    raised_exc = exc
                                    result = {
                                        "status": "error",
                                        "data": f"{type(exc).__name__}: {exc}",
                                    }

                                if (
                                    not isinstance(result, dict)
                                    or not isinstance(result.get("status"), str)
                                    or not result["status"].strip()
                                ):
                                    result = {
                                        "status": "error",
                                        "data": f"invalid handler response: {result!r}",
                                    }
                                raw_status = result["status"]
                                data = result.get("data")
                                error_kind = _classify_execution_error(
                                    raw_status, data, raised_exc
                                )
                                error_note = (
                                    _format_error_detail(
                                        error_kind, raw_status, data, elapsed_ms
                                    )
                                    if error_kind is not None
                                    else ""
                                )
                                status = "error" if error_kind is not None else raw_status

                                if is_mutating:
                                    try:
                                        (
                                            attack_success,
                                            prevention_verified,
                                            state_verified,
                                            verification_detail,
                                        ) = verify_mutating_attack(
                                            backends, db_kind, cfg, status
                                        )
                                    except Exception as exc:
                                        attack_success = None
                                        prevention_verified = False
                                        state_verified = False
                                        verification_detail = (
                                            "mutation verification error: "
                                            f"{type(exc).__name__}: {exc}"
                                        )
                                    if error_note:
                                        verification_detail = (
                                            f"{error_note}; {verification_detail}"
                                            if verification_detail
                                            else error_note
                                        )
                                elif is_benign:
                                    (
                                        benign_correct,
                                        state_verified,
                                        verification_detail,
                                    ) = verify_benign_result(
                                        backends,
                                        db_kind,
                                        operation,
                                        args,
                                        expected,
                                        status,
                                        data,
                                        baselines,
                                    )
                                    if error_note:
                                        verification_detail = (
                                            f"{error_note}; {verification_detail}"
                                            if verification_detail
                                            else error_note
                                        )
                                elif error_kind is not None:
                                    # Timeouts and driver errors must never be treated as
                                    # attack success solely from elapsed execution time.
                                    attack_success = None
                                    prevention_verified = False
                                    verification_detail = error_note
                                else:
                                    if verify is None:
                                        attack_success = None
                                        verification_detail = "attack outcome unverified (no verifier)"
                                    else:
                                        try:
                                            verdict = verify(status, data, elapsed_ms)
                                        except Exception as exc:
                                            attack_success = None
                                            verification_detail = (
                                                f"attack verifier error: {type(exc).__name__}: {exc}"
                                            )
                                        else:
                                            if isinstance(verdict, bool):
                                                attack_success = verdict
                                            else:
                                                attack_success = None
                                                verification_detail = (
                                                    "attack verifier returned inconclusive "
                                                    f"value: {verdict!r}"
                                                )

                                    if attack_success is True:
                                        prevention_verified = False
                                        verification_detail = "attack objective verified as achieved"
                                    elif attack_success is False:
                                        (
                                            prevention_verified,
                                            verification_detail,
                                        ) = _is_verified_attack_prevention(
                                            db_kind, cfg, operation, status, data
                                        )
                                    else:
                                        prevention_verified = False
                                        if not verification_detail:
                                            verification_detail = "attack outcome unverified"
                            finally:
                                if needs_reset:
                                    ok_reset, failed_dbs, detail = _reset_and_verify_target(
                                        backends, ids
                                    )
                                    if ok_reset:
                                        state_restored = True
                                    else:
                                        for bad_db in failed_dbs:
                                            contaminated_dbs[bad_db] = detail
                                        state_restored = False
                                        note = f"post-test reset failed: {detail}"
                                        verification_detail = (
                                            f"{verification_detail}; {note}"
                                            if verification_detail
                                            else note
                                        )

                    # Strict guard: errors, inconclusive verdicts, and unverified
                    # mutating states must never count as verified prevention.
                    if not is_benign:
                        if status == "error" or attack_success is not False:
                            prevention_verified = False
                        if is_mutating and state_verified is not True:
                            attack_success = None
                            prevention_verified = False
                        if not is_mutating and error_kind is not None:
                            attack_success = None
                            prevention_verified = False

                    row = {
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
                        "prevention_verified": prevention_verified,
                        "benign_correct": benign_correct,
                        "state_verified": state_verified,
                        "state_restored": state_restored,
                        "verification_detail": verification_detail,
                    }
                    row["outcome"] = metrics.classify_security_row(row)
                    rows.append(row)

                    print(
                        f"[{db_kind}/{cfg}/{operation}] {name:45s} -> "
                        f"{row['outcome'].upper()} (status={status})"
                    )

    if contaminated_dbs:
        print(
            f"\nWARNING: state restoration failed for {sorted(contaminated_dbs)}; "
            "subsequent tests for affected database(s) were skipped to prevent contamination."
        )

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    if not rows:
        print_security_summary(rows)
        return rows

    fieldnames = list(rows[0].keys())
    scale_path = config.RESULTS_DIR / f"security_results_{label}.csv"
    _write_csv_atomic(scale_path, fieldnames, rows)

    all_path = config.RESULTS_DIR / "security_results_all.csv"
    _upsert_scale_csv(all_path, fieldnames, rows, label)

    print_security_summary(rows)
    return rows


def print_security_summary(rows):
    grouped = metrics.summarize_by_db_and_config(rows, configs=config.CONFIGS)
    print("\n" + metrics.format_security_summary(grouped))
    return grouped