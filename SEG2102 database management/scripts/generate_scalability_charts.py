"""Generate dataset-size scalability comparisons from validated performance results.

Run: python scripts/generate_scalability_charts.py
Reads saved CSVs only; does not execute database requests.
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

SCALES = ("1k", "10k", "100k")
SIZES = (1000, 10000, 100000)
ENGINES = ("sql", "nosql")
CONFIGS = ("a", "b", "c", "d")
OPERATIONS = ("login", "search", "lookup", "profile")
ENGINE_NAMES = {"sql": "PostgreSQL", "nosql": "MongoDB"}
OP_NAMES = {"login": "Login", "search": "Search", "lookup": "Lookup",
            "profile": "Profile update"}
KEY_FIELDS = ("scale_label", "db_kind", "config", "operation")
METRICS = ("mean_ms", "median_ms", "p95_ms", "qps")
STYLES = {
    "a": ("#64748b", "o", "-"),
    "b": ("#2563a6", "s", "--"),
    "c": ("#c07a18", "^", "-."),
    "d": ("#258462", "D", ":"),
}


def load_results(path):
    required = {*KEY_FIELDS, "n", "ok_count", "failed_count", *METRICS}
    expected = {(s, e, c, o) for s in SCALES for e in ENGINES
                for c in CONFIGS for o in OPERATIONS}
    records = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Missing required columns: {sorted(missing)}")
        for row in reader:
            if row["scale_label"] == "smoke":
                continue
            key = tuple(row[k] for k in KEY_FIELDS)
            if key not in expected:
                raise ValueError(f"Unexpected experimental group: {key}")
            if key in records:
                raise ValueError(f"Duplicate summary group: {key}")
            n, ok, failed = (int(row[k]) for k in ("n", "ok_count", "failed_count"))
            if n != 1000 or not 0 < ok <= n or ok + failed != n:
                raise ValueError(f"Invalid request counts: {key}")
            values = {k: float(row[k]) for k in METRICS}
            if any(not math.isfinite(v) or v < 0 for v in values.values()):
                raise ValueError(f"Invalid metric: {key}")
            if any(values[k] <= 0 for k in ("mean_ms", "p95_ms", "qps")):
                raise ValueError(f"Relative changes require positive metrics: {key}")
            records[key] = values
    if set(records) != expected:
        raise ValueError(f"Missing summary groups: {sorted(expected - set(records))}")
    return records


def make_rows(data):
    rows = []
    for engine in ENGINES:
        for config in CONFIGS:
            for op in OPERATIONS:
                row = {"db_kind": engine, "config": config, "operation": op}
                for metric in METRICS:
                    values = [data[(s, engine, config, op)][metric] for s in SCALES]
                    for scale, value in zip(SCALES, values):
                        row[f"{metric}_{scale}"] = value
                    row[f"{metric}_ratio_100k_to_1k"] = (
                        values[-1] / values[0] if values[0] else None
                    )
                    row[f"{metric}_change_100k_vs_1k_pct"] = (
                        100 * (values[-1] / values[0] - 1) if values[0] else None
                    )
                rows.append(row)
    return rows


def write_tables(directory, rows):
    with (directory / "scalability_summary.csv").open(
        "w", encoding="utf-8", newline=""
    ) as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({
            k: (f"{v:.4f}" if isinstance(v, float) else v)
            for k, v in row.items()
        } for row in rows)
    lines = [
        "# Dataset scalability comparison", "",
        "Measurements at 1,000, 10,000 and 100,000 users are compared for "
        "the same database, configuration and operation.",
        "Products also increase from 100 to 500 to 5,000, so the study measures "
        "combined dataset scaling, not the isolated effect of user count.",
        "Ratios greater than 1 indicate an increase; a higher latency is worse.",
        "Estimated QPS is a reciprocal-latency estimate, not measured throughput.",
        "Results are descriptive observations from the recorded runs.",
        "",
        "| Database | Config | Operation | Mean 1k (ms) | Mean 10k (ms) | "
        "Mean 100k (ms) | Mean ratio (100k/1k) | P95 ratio | Est. QPS ratio |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            f"| {ENGINE_NAMES[row['db_kind']]} | {row['config'].upper()} | "
            f"{OP_NAMES[row['operation']]} | {row['mean_ms_1k']:.3f} | "
            f"{row['mean_ms_10k']:.3f} | {row['mean_ms_100k']:.3f} | "
            f"{row['mean_ms_ratio_100k_to_1k']:.2f}x | "
            f"{row['p95_ms_ratio_100k_to_1k']:.2f}x | "
            f"{row['qps_ratio_100k_to_1k']:.2f}x |"
        )
    lines.append("")
    (directory / "scalability_summary.md").write_text("\n".join(lines), encoding="utf-8")


def make_figures(directory, data):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FixedLocator, FixedFormatter, MaxNLocator, NullLocator

    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 11,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.titleweight": "bold", "figure.facecolor": "white",
        "savefig.facecolor": "white",
    })
    specs = (
        ("mean_ms", "Mean latency", "Latency (ms)", "scalability_mean_latency.png"),
        ("median_ms", "Median latency", "Latency (ms)", "scalability_median_latency.png"),
        ("p95_ms", "P95 latency", "Latency (ms)", "scalability_p95_latency.png"),
        ("qps", "Estimated QPS", "Estimated requests/s", "scalability_estimated_qps.png"),
    )
    for metric, title, ylabel, filename in specs:
        fig, axes = plt.subplots(2, 4, figsize=(17.5, 7.7), layout="constrained",
                                 sharey="col")
        subtitle = (
            "Estimated as 1,000 / mean latency (ms), not measured throughput"
            if metric == "qps" else "Successful measured requests; lower is better"
        )
        fig.suptitle(f"{title} across dataset sizes\n{subtitle}",
                     fontsize=17, fontweight="bold")
        for j, op in enumerate(OPERATIONS):
            bound = max(data[(s, e, c, op)][metric]
                        for s in SCALES for e in ENGINES for c in CONFIGS)
            for i, engine in enumerate(ENGINES):
                ax = axes[i, j]
                for config in CONFIGS:
                    color, marker, linestyle = STYLES[config]
                    values = [data[(s, engine, config, op)][metric] for s in SCALES]
                    ax.plot(SIZES, values, label=f"Configuration {config.upper()}",
                            color=color, marker=marker, linestyle=linestyle,
                            markersize=6, linewidth=2, zorder=3)
                ax.set_title(f"{ENGINE_NAMES[engine]} · {OP_NAMES[op]}",
                             fontsize=11.5, loc="left")
                ax.set_xscale("log")
                ax.set_xlim(850, 118000)
                ax.xaxis.set_major_locator(FixedLocator(SIZES))
                ax.xaxis.set_major_formatter(FixedFormatter(SCALES))
                ax.xaxis.set_minor_locator(NullLocator())
                ax.set_ylim(0, bound * 1.13)
                ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
                ax.tick_params(labelleft=True)
                if j == 0:
                    ax.set_ylabel(ylabel)
                ax.set_xlabel("User records (log scale)" if i == 1 else "")
                ax.grid(axis="y", alpha=0.23, zorder=0)
        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(handles, labels, loc="outside lower center", ncol=4, frameon=False)
        fig.savefig(directory / filename, dpi=180, bbox_inches="tight", pad_inches=0.20)
        plt.close(fig)

    # Focused cross-engine comparison of the hardened search workload.
    fig, ax = plt.subplots(figsize=(8.7, 5.0), layout="constrained")
    for engine, color, marker in (("sql", "#2563a6", "o"), ("nosql", "#258462", "s")):
        vals = [data[(s, engine, "d", "search")]["mean_ms"] for s in SCALES]
        ax.plot(SIZES, vals, color=color, marker=marker, linewidth=2.5,
                label=ENGINE_NAMES[engine])
        for x, y in zip(SIZES, vals):
            # Keep the label clear of the steep segment leading to 100k.
            shift = (-8, 8) if x == 10000 else (0, 8)
            align = "right" if x == 10000 else "center"
            ax.annotate(f"{y:.3f}", (x, y), xytext=shift, textcoords="offset points",
                        ha=align, fontsize=10, color=color)
    ax.set_xscale("log")
    ax.set_xlim(780, 130000)
    ax.xaxis.set_major_locator(FixedLocator(SIZES))
    ax.xaxis.set_major_formatter(FixedFormatter(SCALES))
    ax.xaxis.set_minor_locator(NullLocator())
    bound = max(data[(s, e, "d", "search")]["mean_ms"] for s in SCALES for e in ENGINES)
    ax.set_ylim(0, bound * 1.2)
    ax.set_title("Hardened search (D) — mean latency", loc="left", pad=12)
    ax.set_xlabel("User records (log scale)")
    ax.set_ylabel("Latency (ms)")
    ax.grid(axis="y", alpha=0.23)
    ax.legend(loc="upper left", frameon=False)
    fig.savefig(directory / "scalability_hardened_search.png", dpi=200,
                bbox_inches="tight", pad_inches=0.20)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path,
                        default=Path(__file__).resolve().parents[1] / "results")
    results = parser.parse_args().results_dir.resolve()
    records = load_results(results / "performance_summary.csv")
    rows = make_rows(records)
    tables, figures = results / "tables", results / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    write_tables(tables, rows)
    make_figures(figures, records)
    print("Phase 6C - scalability analysis complete")
    print(f"Validated performance summary rows: {len(records)}")
    print("Dataset sizes: 1k, 10k, 100k")
    print(f"Scalability comparison rows: {len(rows)}")
    print("CSV tables: 1 | Markdown tables: 1 | PNG figures: 5")
    print(f"Tables: {tables}")
    print(f"Figures: {figures}")


if __name__ == "__main__":
    main()
