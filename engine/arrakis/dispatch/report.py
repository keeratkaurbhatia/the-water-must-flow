"""Summarise saved dispatch results without recomputing routes."""
from __future__ import annotations

from typing import Any


def interpretation(summary: dict[str, Any]) -> str:
    rows = summary["rows"]
    lines = ["# PR-12 dispatch result interpretation", "",
             "This analysis uses the saved replay results; it does not rerun routing.",
             "Scenario CVaR is a planning score, not an observed health outcome.",
             "When CVaR is zero, person-days per unit of CVaR is undefined.",
             "The ten-village PR-11 cache limits the evaluation sample.", "",
             "| Fleet per depot | Variant | Total person-days | Days with positive CVaR | Total CVaR harm | Total realised harm | Unknown-population assignments |",
             "|---:|---|---:|---:|---:|---:|---:|"]
    if all("positive_need_candidates" in row for row in rows):
        counts = [int(row["positive_need_candidates"]) for row in rows]
        maximum = max(float(row["max_cached_heat_probability"]) for row in rows)
        lines[7:7] = [f"Cached villages with positive heat-weighted need: {min(counts)}–{max(counts)} per issue day.",
                      f"Largest cached heat-wave probability: {maximum:.6f}.", ""]
    sizes = sorted({int(row["fleet_per_depot"]) for row in rows})
    for size in sizes:
        for variant in ("nearest_fastest", "planner"):
            group = [row for row in rows if row["fleet_per_depot"] == size and row["variant"] == variant]
            if not group:
                raise ValueError(f"missing {variant} results for fleet size {size}")
            delivered = sum(float(row["person_days"]) for row in group)
            positive = sum(float(row["cvar_harm"]) > 0 for row in group)
            cvar = sum(float(row["cvar_harm"]) for row in group)
            realised = sum(float(row["realised_harm"]) for row in group)
            unknown = sum(float(row["population_unknown_assignments"]) for row in group)
            lines.append(f"| {size} | {variant} | {delivered:.3f} | {positive}/{len(group)} | "
                         f"{cvar:.6f} | {realised:.6f} | {unknown:.0f} |")
        baseline = [row for row in rows if row["fleet_per_depot"] == size and row["variant"] == "nearest_fastest"]
        planner = [row for row in rows if row["fleet_per_depot"] == size and row["variant"] == "planner"]
        base_delivery = sum(float(row["person_days"]) for row in baseline)
        plan_delivery = sum(float(row["person_days"]) for row in planner)
        if all("heat_weighted_person_days" in row for row in baseline + planner):
            base_weighted = sum(float(row["heat_weighted_person_days"]) for row in baseline)
            plan_weighted = sum(float(row["heat_weighted_person_days"]) for row in planner)
            lines.append(f"\nAt {size} tanker(s) per depot, forecast heat-weighted delivery was "
                         f"{base_weighted:.3f} for the baseline and {plan_weighted:.3f} for the planner "
                         "person-days. This is a planning measure, not an observed health outcome.")
        base_harm = sum(float(row["realised_harm"]) for row in baseline)
        plan_harm = sum(float(row["realised_harm"]) for row in planner)
        if plan_delivery <= base_delivery and plan_harm > base_harm:
            lines.append(f"\nAt {size} tanker(s) per depot, the planner delivered no more water and "
                         f"had {plan_harm - base_harm:.6f} more realised harm. It did not beat the baseline.")
        else:
            lines.append(f"\nAt {size} tanker(s) per depot, delivery difference was "
                         f"{plan_delivery - base_delivery:.3f} person-days and realised harm difference "
                         f"was {plan_harm - base_harm:.6f}; inspect both values before claiming a gain.")
    lines.extend(["", "PR-09's nominal 90% intervals covered 80.74% in the 2025 test season; "
                  "scenario-tail scores are exploratory.", ""])
    return "\n".join(lines)
