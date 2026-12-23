"""Generate security comparison tables and figures from the final lab CSV.

Run from the repository with:
    python scripts/generate_security_charts.py

The script reads saved results only. It does not connect to databases.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

SCALES = ("1k", "10k", "100k")
ENGINES = ("sql", "nosql")
CONFIGS = ("a", "b", "c", "d")
ENGINE_NAMES = {"sql": "PostgreSQL", "nosql": "MongoDB"}
ATTACK_OUTCOMES = ("blocked", "bypassed", "error", "inconclusive")
BENIGN_OUTCOMES = ("benign_ok", "false_positive", "benign_inconclusive")
EXPECTED_COUNTS = {"sql": (11, 7), "nosql": (10, 7)}
COLORS = {"sql": "#2563a6", "nosql": "#258462"}


def read_groups(path: Path):
    """Read only final scales and reject incomplete or inconsistent results."""
    groups = defaultdict(list)
    seen = set()
    excluded = 0
    required = {
        "scale_label", "db_kind", "config", "operation", "payload_name",
        "is_benign", "outcome",
    }
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"Missing CSV columns: {', '.join(sorted(missing))}")
        for row in reader:
            scale, engine, config = (
                row["scale_label"], row["db_kind"], row["config"]
            )
            if scale == "smoke":
                excluded += 1
                continue
            if scale not in SCALES or engine not in ENGINES or config not in CONFIGS:
                raise ValueError(f"Unexpected experimental group: {(scale, engine, config)}")
            key = (scale, engine, config, row["operation"], row["payload_name"])
            if key in seen:
                raise ValueError(f"Duplicate security record: {key}")
            seen.add(key)
            flag = row["is_benign"].strip().lower()
            if flag not in ("true", "false"):
                raise ValueError(f"Invalid is_benign value in {key}")
            allowed = BENIGN_OUTCOMES if flag == "true" else ATTACK_OUTCOMES
            if row["outcome"] not in allowed:
                raise ValueError(f"Invalid outcome in {key}: {row['outcome']}")
            groups[(scale, engine, config)].append(row)

    for scale in SCALES:
        for engine in ENGINES:
            for config in CONFIGS:
                rows = groups[(scale, engine, config)]
                benign = sum(row["is_benign"].strip().lower() == "true" for row in rows)
                observed = (len(rows) - benign, benign)
                if observed != EXPECTED_COUNTS[engine]:
                    raise ValueError(
                        f"{scale}/{engine}/{config}: expected "
                        f"{EXPECTED_COUNTS[engine]} attack/benign rows, got {observed}"
                    )
    # Every configuration and scale should evaluate the same cases per engine.
    for engine in ENGINES:
        reference = {
            (row["operation"], row["payload_name"], row["is_benign"].lower())
            for row in groups[(SCALES[0], engine, CONFIGS[0])]
        }
        for scale in SCALES:
            for config in CONFIGS:
                cases = {
                    (row["operation"], row["payload_name"], row["is_benign"].lower())
                    for row in groups[(scale, engine, config)]
                }
                if cases != reference:
                    raise ValueError(f"Test-case mismatch in {scale}/{engine}/{config}")
    return groups, excluded


def summarize(rows, scale, engine, config):
    counts = Counter(row["outcome"] for row in rows)
    attacks = sum(counts[x] for x in ATTACK_OUTCOMES)
    benign = sum(counts[x] for x in BENIGN_OUTCOMES)

    def percent(count, denominator):
        return 100.0 * count / denominator

    return {
        "scale_label": scale, "db_kind": engine, "config": config,
        "attack_count": attacks, "benign_count": benign,
        "blocked": counts["blocked"], "bypassed": counts["bypassed"],
        "errors": counts["error"], "inconclusive": counts["inconclusive"],
        "benign_ok": counts["benign_ok"], "false_positives": counts["false_positive"],
        "benign_inconclusive": counts["benign_inconclusive"],
        "abr_pct": percent(counts["blocked"], attacks),
        "bpr_pct": percent(counts["bypassed"], attacks),
        "error_rate_pct": percent(counts["error"], attacks),
        "inconclusive_rate_pct": percent(counts["inconclusive"], attacks),
        "fpr_pct": percent(counts["false_positive"], benign),
        "benign_inconclusive_rate_pct": percent(counts["benign_inconclusive"], benign),
    }


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: f"{value:.4f}" if key.endswith("_pct") else value
                for key, value in row.items()
            })


def write_markdown(path, rows):
    lines = [
        "# Security comparison across 1k, 10k and 100k datasets",
        "",
        "Rates pool the recorded test outcomes across all three scales; "
        "these are repeated test cases, not independent attack types.",
        "",
        "| Database | Config | Attacks | Benign | ABR | BPR | Error rate | "
        "Inconclusive rate | FPR | Benign inconclusive |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        rates = " | ".join(
            f"{row[key]:.2f}%"
            for key in (
                "abr_pct", "bpr_pct", "error_rate_pct", "inconclusive_rate_pct",
                "fpr_pct", "benign_inconclusive_rate_pct",
            )
        )
        lines.append(
            f"| {ENGINE_NAMES[row['db_kind']]} | {row['config'].upper()} | "
            f"{row['attack_count']} | {row['benign_count']} | {rates} |"
        )
    lines += [
        "",
        "ABR, BPR, error rate and inconclusive rate divide their respective "
        "attack outcome counts by all attack attempts; they sum to 100% "
        "before rounding. FPR and benign inconclusive rate use benign attempts.",
        "Errors are not counted as blocked attacks. Smoke-test rows are excluded.",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def make_figures(directory, pooled):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.titleweight": "bold",
        "savefig.facecolor": "white",
        "figure.facecolor": "white",
    })
    index = {(row["db_kind"], row["config"]): row for row in pooled}
    subtitle = "Pooled 1k, 10k and 100k test results | A–D configurations"

    def rate_axis(ax, metric, title, ylabel):
        for i, engine in enumerate(ENGINES):
            offset = -0.19 if i == 0 else 0.19
            x = [j + offset for j in range(len(CONFIGS))]
            values = [index[(engine, config)][metric] for config in CONFIGS]
            bars = ax.bar(x, values, width=0.36, color=COLORS[engine],
                          label=ENGINE_NAMES[engine], zorder=3)
            ax.bar_label(bars, labels=[f"{v:.1f}%" for v in values],
                         padding=4, fontsize=10)
        ax.set_title(title, loc="left", pad=12)
        ax.set_xticks(range(len(CONFIGS)), [x.upper() for x in CONFIGS])
        ax.set_xlabel("Configuration")
        ax.set_ylabel(ylabel)
        ax.set_ylim(0, 112)
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.grid(axis="y", alpha=0.22, zorder=0)
        ax.legend(frameon=False, loc="upper center",
                  bbox_to_anchor=(0.5, -0.14), ncol=2)

    def save(fig, filename):
        fig.savefig(directory / filename, dpi=200, bbox_inches="tight", pad_inches=0.2)
        plt.close(fig)

    for metric, title, ylabel, filename in (
        ("abr_pct", "Attack blocking rate (ABR)", "Share of attack attempts",
         "attack_blocking_rate.png"),
        ("bpr_pct", "Bypass rate (BPR)", "Share of attack attempts",
         "bypass_rate.png"),
        ("fpr_pct", "False positive rate (FPR)", "Share of benign attempts",
         "false_positive_rate.png"),
    ):
        fig, ax = plt.subplots(figsize=(8.2, 4.8), layout="constrained")
        fig.suptitle(subtitle, fontsize=11, color="#475569")
        rate_axis(ax, metric, title, ylabel)
        save(fig, filename)

    fig, axes = plt.subplots(1, 2, figsize=(12.1, 4.8), layout="constrained")
    fig.suptitle(subtitle, fontsize=11, color="#475569")
    rate_axis(axes[0], "error_rate_pct", "Attack error rate", "Share of attack attempts")
    rate_axis(axes[1], "inconclusive_rate_pct", "Inconclusive attack rate",
              "Share of attack attempts")
    save(fig, "error_inconclusive_rates.png")

    fig, axes = plt.subplots(1, 2, figsize=(12.1, 5.1), sharey=True,
                             layout="constrained")
    fig.suptitle("Attack outcome distribution | Pooled across all three scales",
                 fontsize=14, fontweight="bold")
    categories = (
        ("abr_pct", "Blocked", "#258462"),
        ("bpr_pct", "Bypassed", "#c44c42"),
        ("error_rate_pct", "Error", "#e1a63a"),
        ("inconclusive_rate_pct", "Inconclusive", "#848b98"),
    )
    for ax, engine in zip(axes, ENGINES):
        bottom = [0.0] * len(CONFIGS)
        for metric, label, color in categories:
            values = [index[(engine, config)][metric] for config in CONFIGS]
            ax.bar(range(len(CONFIGS)), values, bottom=bottom, width=0.65,
                   color=color, label=label, zorder=3)
            for i, (base, value) in enumerate(zip(bottom, values)):
                if value >= 8:
                    ax.text(i, base + value / 2, f"{value:.1f}%", ha="center",
                            va="center", color="#182230" if label == "Error" else "white",
                            fontsize=9, fontweight="bold")
            bottom = [a + b for a, b in zip(bottom, values)]
        ax.set_title(ENGINE_NAMES[engine], loc="left")
        ax.set_xticks(range(len(CONFIGS)), [x.upper() for x in CONFIGS])
        ax.set_xlabel("Configuration")
        ax.set_ylim(0, 100)
        ax.yaxis.set_major_formatter(PercentFormatter(100, decimals=0))
        ax.grid(axis="y", alpha=0.22, zorder=0)
    axes[0].set_ylabel("Share of attack attempts")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncol=4, frameon=False)
    save(fig, "attack_outcome_distribution.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path,
                        default=Path(__file__).resolve().parents[1] / "results")
    args = parser.parse_args()
    target = args.results_dir.resolve()
    groups, excluded = read_groups(target / "security_results_all.csv")
    by_scale = [
        summarize(groups[(scale, engine, config)], scale, engine, config)
        for scale in SCALES for engine in ENGINES for config in CONFIGS
    ]
    pooled = [
        summarize(
            [row for scale in SCALES for row in groups[(scale, engine, config)]],
            "all", engine, config,
        )
        for engine in ENGINES for config in CONFIGS
    ]
    # Generate PNGs without a GUI, and retain exact count denominators in tables.
    tables, figures = target / "tables", target / "figures"
    tables.mkdir(parents=True, exist_ok=True)
    figures.mkdir(parents=True, exist_ok=True)
    write_csv(tables / "security_summary.csv", pooled)
    write_csv(tables / "security_summary_by_scale.csv", by_scale)
    write_markdown(tables / "security_summary.md", pooled)
    make_figures(figures, pooled)

    print("Phase 6A - security analysis complete")
    print(f"Final security rows: {sum(len(rows) for rows in groups.values())}")
    print(f"Excluded smoke rows: {excluded}")
    print(f"Pooled summary rows: {len(pooled)}")
    print(f"Per-scale summary rows: {len(by_scale)}")
    print("CSV tables: 2 | Markdown tables: 1 | PNG figures: 5")
    print(f"Tables: {tables}")
    print(f"Figures: {figures}")


if __name__ == "__main__":
    main()
