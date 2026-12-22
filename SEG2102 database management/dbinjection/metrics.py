"""Security outcome classification and metric calculations aligned with Section III.D.

All malicious outcomes are mutually exclusive and share n_attack (including
mutating tests) as their denominator:
    - blocked      : verified deliberate prevention (never inferred merely
                     because an attack did not succeed)
    - bypassed     : attacker objective verified as achieved
    - error        : driver/database exception without verified attack success
                     (includes errors raised during mutating tests)
    - inconclusive : unsuccessful or unverified attempt without verified
                     prevention

All benign outcomes are mutually exclusive and share n_benign as denominator:
    - benign_ok           : benign control matched expected outcome (non-error)
    - false_positive      : benign control failed or was unexpectedly rejected
    - benign_inconclusive : missing or contradictory benign verification state

Undefined rates (zero denominator) return None rather than 0.0.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

OUTCOME_BLOCKED = "blocked"
OUTCOME_BYPASSED = "bypassed"
OUTCOME_ERROR = "error"
OUTCOME_INCONCLUSIVE = "inconclusive"
ATTACK_OUTCOMES = (
    OUTCOME_BLOCKED,
    OUTCOME_BYPASSED,
    OUTCOME_ERROR,
    OUTCOME_INCONCLUSIVE,
)

OUTCOME_BENIGN_OK = "benign_ok"
OUTCOME_FALSE_POSITIVE = "false_positive"
OUTCOME_BENIGN_INCONCLUSIVE = "benign_inconclusive"
BENIGN_OUTCOMES = (
    OUTCOME_BENIGN_OK,
    OUTCOME_FALSE_POSITIVE,
    OUTCOME_BENIGN_INCONCLUSIVE,
)

MUTATING_CATEGORIES = frozenset({"stacked_query", "mass_assignment"})
DEFAULT_DB_KINDS = ("sql", "nosql")
DEFAULT_CONFIGS = ("a", "b", "c", "d")


def _to_optional_bool(value: Any, field_name: str) -> bool | None:
    """Parse an optional boolean from native Python values or CSV strings."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized == "":
            return None
        if normalized == "true":
            return True
        if normalized == "false":
            return False
    raise ValueError(f"Expected boolean or None for {field_name!r}, got {value!r}")


def _normalize_status(value: Any) -> str | None:
    if isinstance(value, str):
        return value.strip().lower() or None
    return None


def _is_mutating_category(value: Any) -> bool:
    return isinstance(value, str) and value.strip().lower() in MUTATING_CATEGORIES


def _pct(numerator: int, denominator: int) -> float | None:
    if denominator <= 0:
        return None
    return 100.0 * numerator / denominator


def classify_attack_outcome(row: Mapping[str, Any]) -> str:
    """Classify one malicious test record into a mutually exclusive outcome.

    Precedence:
        1. bypassed     if attack_success is True (even if status is error/blocked)
        2. error        if status == "error" (includes mutating tests)
        3. blocked      if attack_success is False AND (
                            prevention_verified is True OR
                            (prevention_verified is None AND status == "blocked")
                        )
        4. inconclusive otherwise
    """
    status = _normalize_status(row.get("status"))
    attack_success = _to_optional_bool(row.get("attack_success"), "attack_success")
    prevention_verified = _to_optional_bool(
        row.get("prevention_verified"), "prevention_verified"
    )

    if attack_success is True:
        return OUTCOME_BYPASSED
    if status == "error":
        return OUTCOME_ERROR
    if attack_success is False:
        if prevention_verified is True:
            return OUTCOME_BLOCKED
        if prevention_verified is None and status == "blocked":
            return OUTCOME_BLOCKED
    return OUTCOME_INCONCLUSIVE


def classify_benign_outcome(row: Mapping[str, Any]) -> str:
    """Classify one benign control record into a mutually exclusive outcome."""
    status = _normalize_status(row.get("status"))
    benign_correct = _to_optional_bool(row.get("benign_correct"), "benign_correct")

    if benign_correct is False:
        return OUTCOME_FALSE_POSITIVE
    if benign_correct is True and status != "error":
        return OUTCOME_BENIGN_OK
    return OUTCOME_BENIGN_INCONCLUSIVE


def classify_security_row(row: Mapping[str, Any]) -> str:
    """Classify a security test record as either an attack or benign outcome."""
    is_benign = _to_optional_bool(row.get("is_benign"), "is_benign")
    if is_benign is None:
        raise ValueError("Record is missing required boolean field 'is_benign'")
    if is_benign:
        return classify_benign_outcome(row)
    return classify_attack_outcome(row)


def compute_security_metrics(rows: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute mutually exclusive outcome counts and rates for a set of records."""
    attack_counts = {outcome: 0 for outcome in ATTACK_OUTCOMES}
    mutating_counts = {outcome: 0 for outcome in ATTACK_OUTCOMES}
    benign_counts = {outcome: 0 for outcome in BENIGN_OUTCOMES}
    n_benign_error = 0

    for row in rows:
        is_benign = _to_optional_bool(row.get("is_benign"), "is_benign")
        if is_benign is None:
            raise ValueError("Record is missing required boolean field 'is_benign'")

        if is_benign:
            outcome = classify_benign_outcome(row)
            benign_counts[outcome] += 1
            if _normalize_status(row.get("status")) == "error":
                n_benign_error += 1
        else:
            outcome = classify_attack_outcome(row)
            attack_counts[outcome] += 1
            if _is_mutating_category(row.get("category")):
                mutating_counts[outcome] += 1

    n_attack = sum(attack_counts.values())
    n_benign = sum(benign_counts.values())
    n_mutating = sum(mutating_counts.values())

    return {
        "n_total": n_attack + n_benign,
        "n_attack": n_attack,
        "n_benign": n_benign,
        "n_blocked": attack_counts[OUTCOME_BLOCKED],
        "n_bypassed": attack_counts[OUTCOME_BYPASSED],
        "n_error": attack_counts[OUTCOME_ERROR],
        "n_inconclusive": attack_counts[OUTCOME_INCONCLUSIVE],
        "n_mutating": n_mutating,
        "n_mutating_blocked": mutating_counts[OUTCOME_BLOCKED],
        "n_mutating_bypassed": mutating_counts[OUTCOME_BYPASSED],
        "n_mutating_error": mutating_counts[OUTCOME_ERROR],
        "n_mutating_inconclusive": mutating_counts[OUTCOME_INCONCLUSIVE],
        "n_benign_ok": benign_counts[OUTCOME_BENIGN_OK],
        "n_false_positive": benign_counts[OUTCOME_FALSE_POSITIVE],
        "n_benign_inconclusive": benign_counts[OUTCOME_BENIGN_INCONCLUSIVE],
        "n_benign_error": n_benign_error,
        "abr": _pct(attack_counts[OUTCOME_BLOCKED], n_attack),
        "bpr": _pct(attack_counts[OUTCOME_BYPASSED], n_attack),
        "error_rate": _pct(attack_counts[OUTCOME_ERROR], n_attack),
        "inconclusive_rate": _pct(attack_counts[OUTCOME_INCONCLUSIVE], n_attack),
        "fpr": _pct(benign_counts[OUTCOME_FALSE_POSITIVE], n_benign),
        "benign_ok_rate": _pct(benign_counts[OUTCOME_BENIGN_OK], n_benign),
        "benign_inconclusive_rate": _pct(
            benign_counts[OUTCOME_BENIGN_INCONCLUSIVE], n_benign
        ),
    }


def summarize_by_db_and_config(
    rows: Iterable[Mapping[str, Any]],
    db_kinds: Iterable[str] = DEFAULT_DB_KINDS,
    configs: Iterable[str] = DEFAULT_CONFIGS,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Group records by (db_kind, config) and compute metrics per pair."""
    buckets: dict[tuple[str, str], list[Mapping[str, Any]]] = {
        (db, cfg): [] for db in db_kinds for cfg in configs
    }
    for row in rows:
        key = (row.get("db_kind"), row.get("config"))
        if key in buckets:
            buckets[key].append(row)
    return {key: compute_security_metrics(items) for key, items in buckets.items()}


def _format_rate(value: float | None) -> str:
    return "   N/A" if value is None else f"{value:5.1f}%"


def format_security_summary(
    grouped: Mapping[tuple[str, str], Mapping[str, Any]],
) -> str:
    """Format grouped security metrics for terminal reporting."""
    lines = [
        "=== Security summary (ABR / BPR / ErrorRate / InconclusiveRate / FPR) ==="
    ]
    for (db_kind, cfg), m in grouped.items():
        lines.append(
            f"  {db_kind}/{cfg}: "
            f"ABR={_format_rate(m['abr'])} "
            f"BPR={_format_rate(m['bpr'])} "
            f"ErrorRate={_format_rate(m['error_rate'])} "
            f"InconclusiveRate={_format_rate(m['inconclusive_rate'])} "
            f"FPR={_format_rate(m['fpr'])} "
            f"(attacks={m['n_attack']}, mutating_errors={m['n_mutating_error']}, "
            f"benign={m['n_benign']})"
        )
    return "\n".join(lines)