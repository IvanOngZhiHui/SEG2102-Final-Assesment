"""Validate final performance measurements and export comparison tables/PNGs.

Run: python scripts/generate_performance_charts.py
Reads CSVs only; does not run database requests.
"""
from __future__ import annotations

import argparse
import csv
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

SCALES = ("1k", "10k", "100k")
ENGINES = ("sql", "nosql")
CONFIGS = ("a", "b", "c", "d")
OPERATIONS = ("login", "search", "lookup", "profile")
ENGINE_NAMES = {"sql": "PostgreSQL", "nosql": "MongoDB"}
OP_NAMES = {"login": "Login", "search": "Search", "lookup": "Lookup",
            "profile": "Profile update"}
COLORS = {"sql": "#2563a6", "nosql": "#258462"}
KEY_FIELDS = ("scale_label", "db_kind", "config", "operation")
METRICS = ("mean_ms", "median_ms", "p95_ms", "qps")
N = 1000
WARMUP = 10


def group_key(row):
    return tuple(row[field] for field in KEY_FIELDS)


def expected_keys():
    return {(s, e, c, o) for s in SCALES for e in ENGINES
            for c in CONFIGS for o in OPERATIONS}


def read_csv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = set(required) - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path.name}: missing columns {sorted(missing)}")
        return list(reader)


def boolean(value):
    normalized = value.strip().lower()
    if normalized not in ("true", "false"):
        raise ValueError(f"Invalid request_ok value: {value!r}")
    return normalized == "true"


def finite_nonnegative(value):
    result = float(value)
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"Invalid latency/metric: {value!r}")
    return result


def percentile(values, proportion=0.95):
    ordered = sorted(values)
    position = proportion * (len(ordered) - 1)
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def validate(results):
    """Cross-check all reported measurements against the saved raw CSVs."""
    required = (*KEY_FIELDS, "n", "warmup_n", "ok_count", "failed_count",
                "error_count", "blocked_count", *METRICS)
    summary_rows = read_csv(results / "performance_summary.csv", required)
    summary = {}
    excluded = 0
    for row in summary_rows:
        if row["scale_label"] == "smoke":
            excluded += 1
            continue
        key = group_key(row)
        if key in summary:
            raise ValueError(f"Duplicate summary group: {key}")
        summary[key] = row
    if set(summary) != expected_keys():
        raise ValueError("Final summary must contain all 96 scale/engine/config/operation groups.")

    groups = defaultdict(list)
    for scale in SCALES:
        raw = read_csv(results / f"performance_results_{scale}.csv",
                       (*KEY_FIELDS, "request_index", "status", "request_ok", "latency_ms"))
        if len(raw) != N * len(ENGINES) * len(CONFIGS) * len(OPERATIONS):
            raise ValueError(f"{scale}: expected 32,000 measured requests; got {len(raw)}")
        seen = set()
        for row in raw:
            key = group_key(row)
            if key not in summary or row["scale_label"] != scale:
                raise ValueError(f"{scale}: unexpected raw group {key}")
            index = int(row["request_index"])
            if (key, index) in seen:
                raise ValueError(f"Duplicate raw request: {key}, index {index}")
            seen.add((key, index))
            ok = boolean(row["request_ok"])
            latency = finite_nonnegative(row["latency_ms"])
            groups[key].append((ok, latency, row["status"]))

    clean = {}
    total = total_ok = 0
    for key, row in summary.items():
        measurements = groups[key]
        n = len(measurements)
        latencies = [latency for ok, latency, _ in measurements if ok]
        ok = len(latencies)
        errors = sum(status == "error" for _, _, status in measurements)
        blocked = sum(status == "blocked" for _, _, status in measurements)
        counts = {"n": n, "warmup_n": WARMUP, "ok_count": ok,
                  "failed_count": n - ok, "error_count": errors,
                  "blocked_count": blocked}
        if n != N:
            raise ValueError(f"{key}: expected {N} measured requests, got {n}")
        for field, expected in counts.items():
            if int(row[field]) != expected:
                raise ValueError(f"{key}: incorrect {field}; expected {expected}")
        if not latencies:
            raise ValueError(f"{key}: no successful requests for calculating latency")
        mean = statistics.fmean(latencies)
        median = statistics.median(latencies)
        p95 = percentile(latencies)
        if mean <= 0:
            raise ValueError(f"{key}: mean latency must be positive")
        exact = {"mean_ms": mean, "median_ms": median,
                 "p95_ms": p95, "qps": 1000.0 / mean}
        # Raw and summary latency are each rounded to 0.001 ms. Estimated QPS
        # is rounded to one decimal place and amplifies small rounding differences.
        for metric, value in exact.items():
            reported = finite_nonnegative(row[metric])
            tolerance = 0.00100001
            if metric == "qps":
                tolerance = 0.05000001 + 1000 * 0.0005 / (mean * max(mean - 0.0005, 1e-12))
            if abs(reported - value) > tolerance:
                raise ValueError(f"{key}: {metric} differs from raw measurements")
        clean[key] = {
            **dict(zip(KEY_FIELDS, key)), **counts,
            "success_rate_pct": 100 * ok / n,
            **{metric: float(row[metric]) for metric in METRICS},
        }
        total += n
        total_ok += ok
    return clean, total, total_ok, excluded


def comparison_rows(data):
    rows = []
    for scale in SCALES:
        for engine in ENGINES:
            for op in OPERATIONS:
                baseline = data[(scale, engine, "a", op)]["mean_ms"]
                for config in CONFIGS:
                    row = data[(scale, engine, config, op)].copy()
                    row["mean_change_vs_a_pct"] = (
                        100 * (row["mean_ms"] / baseline - 1) if baseline > 0 else None
                    )
                    rows.append(row)
    return rows


def write_tables(directory, rows):
    with (directory / "performance_comparison.csv").open(
        "w", newline="", encoding="utf-8"
    ) as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({
                k: (f"{v:.4f}" if k.endswith("_pct") and v is not None else v)
                for k, v in row.items()
            })

    lines = [
        "# Performance comparison",
        "",
        "Measured successful requests only contribute to latency and estimated QPS.",
        "Estimated QPS is 1,000 / mean latency in milliseconds, not measured throughput.",
        "Mean change vs A is an observed relative difference against the same database,",
        "operation and dataset size; it does not isolate the causal cost of a defence.",
        "",
    ]
    for scale in SCALES:
        lines += [
            f"## {scale} users", "",
            "| Database | Config | Operation | Successful / measured | Mean (ms) | "
            "Median (ms) | P95 (ms) | Est. QPS | Mean change vs A |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|",
        ]
        for r in rows:
            if r["scale_label"] != scale:
                continue
            change = r["mean_change_vs_a_pct"]
            change_text = "N/A" if change is None else f"{change:+.1f}%"
            lines.append(
                f"| {ENGINE_NAMES[r['db_kind']]} | {r['config'].upper()} | "
                f"{OP_NAMES[r['operation']]} | {r['ok_count']}/{r['n']} | "
                f"{r['mean_ms']:.3f} | {r['median_ms']:.3f} | "
                f"{r['p95_ms']:.3f} | {r['qps']:.1f} | {change_text} |"
            )
        lines.append("")
    (directory / "performance_comparison.md").write_text("\n".join(lines), encoding="utf-8")


def make_figures(directory, data):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import MaxNLocator

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 11,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.titleweight": "bold", "figure.facecolor": "white",
        "savefig.facecolor": "white",
    })
    metrics = (
        ("mean_ms", "Mean latency", "Milliseconds (lower is better)", "mean_latency", 2),
        ("median_ms", "Median latency", "Milliseconds (lower is better)", "median_latency", 2),
        ("p95_ms", "P95 latency", "Milliseconds (lower is better)", "p95_latency", 2),
        ("qps", "Estimated QPS", "Requests/s (higher is better)", "estimated_qps", 0),
    )

    for metric, title, ylabel, stem, decimals in metrics:
        for scale in SCALES:
            fig, axes = plt.subplots(2, 2, figsize=(12.4, 8.0), layout="constrained")
            subtitle = ("1,000 / mean latency (ms); not measured throughput"
                        if metric == "qps" else "Successful measured requests")
            fig.suptitle(f"{title} — {scale} users\n{subtitle}",
                         fontsize=15, fontweight="bold")
            for ax, op in zip(axes.flat, OPERATIONS):
                # Keep a common y-axis limit for this operation across all sizes.
                # Different operations retain their own scales for legibility.
                bound = max(data[(s, e, c, op)][metric]
                            for s in SCALES for e in ENGINES for c in CONFIGS)
                ax.set_ylim(0, max(bound * 1.18, 1e-6))
                for i, engine in enumerate(ENGINES):
                    offset = -0.19 if i == 0 else 0.19
                    x = [j + offset for j in range(len(CONFIGS))]
                    vals = [data[(scale, engine, c, op)][metric] for c in CONFIGS]
                    bars = ax.bar(x, vals, width=0.36, color=COLORS[engine],
                                  label=ENGINE_NAMES[engine], zorder=3)
                    ax.bar_label(bars, labels=[f"{v:.{decimals}f}" for v in vals],
                                 padding=3, fontsize=9)
                ax.set_title(OP_NAMES[op], loc="left")
                ax.set_xticks(range(len(CONFIGS)), [c.upper() for c in CONFIGS])
                ax.set_xlabel("Configuration")
                ax.set_ylabel(ylabel)
                ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
                ax.grid(axis="y", alpha=0.22, zorder=0)
            handles, labels = axes.flat[0].get_legend_handles_labels()
            fig.legend(handles, labels, loc="outside lower center", ncol=2, frameon=False)
            fig.savefig(directory / f"{stem}_{scale}.png", dpi=180,
                        bbox_inches="tight", pad_inches=0.2)
            plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path,
                        default=Path(__file__).resolve().parents[1] / "results")
    args = parser.parse_args()
    results = args.results_dir.resolve()
    data, total, ok, excluded = validate(results)
    rows = comparison_rows(data)
    tables, figures = results / "tables", results / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    write_tables(tables, rows)
    make_figures(figures, data)
    print("Phase 6B - performance analysis complete")
    print(f"Final measured requests: {total}")
    print(f"Successful requests: {ok}")
    print(f"Failed requests: {total - ok}")
    print(f"Excluded smoke summary rows: {excluded}")
    print(f"Comparison table rows: {len(rows)}")
    print("CSV tables: 1 | Markdown tables: 1 | PNG figures: 12")
    print(f"Tables: {tables}")
    print(f"Figures: {figures}")


if __name__ == "__main__":
    main()
