"""Small PR-09 report artifacts, written only by the notebook verification cell."""
from __future__ import annotations

from pathlib import Path
from typing import Any


def write_coverage(result: dict[str, Any], destination: Path) -> tuple[Path, Path]:
    import matplotlib.pyplot as plt

    destination.mkdir(parents=True, exist_ok=True)
    lines = ["# Conformal coverage", "",
             "Scale fit: 2022-2023 validation residuals. Quantiles: 2024 calibration season.",
             "2025 test and 2026 replay are reported separately. Neighbouring cells are correlated;",
             "effective calibration sample size is closer to days than cell-days. The calibration",
             "year is one season, so nominal cell-day coverage does not guarantee daily coverage.",
             "These bounds are exploratory: use measured coverage below, not the nominal label,",
             "when judging whether they are suitable for a decision.", "",
             "| Block | Lead | Nominal | Group | Coverage | Mean width (C) | Cells |",
             "|---|---:|---:|---|---:|---:|---:|"]
    for row in result["table"]:
        lines.append(f"| {row['block']} | {row['lead']} | {row['nominal']:.0%} | "
                     f"{row['group']} | {row['coverage']:.3%} | "
                     f"{row['mean_width_c']:.3f} | {row['count']} |")
    lines.extend(["", f"2025 overall 90% coverage: {result['test_90_coverage']:.3%}.",
                  f"2024 distinct complete residual maps by lead: {result['scenario_maps_per_lead']}.",
                  f"{result['scenario_count']} scenarios per forecast, sampled with replacement.",
                  f"Replay scenario 5th-95th versus conformal 90% bound mean absolute mismatch: "
                  f"{result['scenario_mismatch_mean_c']:.3f} C."])
    if result["month_split_90_coverage"] is not None:
        lines.append(f"Month-split 2025 90% coverage: {result['month_split_90_coverage']:.3%}. "
                     f"Restored target: {result['month_split_restored']}. Seasonal residual scale can make a pooled "
                     "quantile miscalibrated by month; "
                     "this diagnostic leaves the primary pooled result unchanged.")
    report = destination / "coverage.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    fig, ax = plt.subplots(figsize=(5, 5))
    for block, marker in (("test", "o"), ("replay", "s")):
        for lead in (1, 2, 3):
            rows = [row for row in result["table"] if row["block"] == block and
                    row["lead"] == lead and row["group"] == "overall"]
            ax.plot([row["nominal"] for row in rows], [row["coverage"] for row in rows],
                    marker=marker, label=f"{block} lead {lead}")
    ax.plot([0.8, 0.9], [0.8, 0.9], "--", color="black", label="nominal")
    ax.set(xlabel="Nominal coverage", ylabel="Observed cell-day coverage",
           title="Conformal reliability", xlim=(0.75, 0.95), ylim=(0, 1))
    ax.legend(fontsize=7)
    fig.tight_layout()
    plot = destination / "reliability.png"
    fig.savefig(plot)
    plt.close(fig)
    return report, plot
