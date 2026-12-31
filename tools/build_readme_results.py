"""Refresh the README results table using measured report JSON only."""
from __future__ import annotations

import json
from pathlib import Path


def value(path: str, *keys: str) -> str:
    try:
        result = json.loads(Path(path).read_text(encoding="utf-8"))
        for key in keys:
            result = result[key]
        return f"{result:.3f}" if isinstance(result, float) else str(result)
    except (OSError, KeyError, TypeError, ValueError):
        return "NOT MEASURED"


def build() -> None:
    rows = [
        ("2025 nominal 90% interval coverage", value("reports/pr09_summary.json", "result", "test_90_coverage")),
        ("2026 route path gain beyond timing", value("reports/pr11_summary.json", "path_gain_over_timing_median")),
        ("PR-05b population coverage", value("reports/pr05b_summary.json", "summary", "population_known_share")),
    ]
    table = "| Measure | Result |\n|---|---:|\n" + "".join(f"| {name} | {result} |\n" for name, result in rows)
    readme = Path("README.md")
    content = readme.read_text(encoding="utf-8")
    before, rest = content.split("<!-- RESULTS START -->", 1)
    _, after = rest.split("<!-- RESULTS END -->", 1)
    readme.write_text(before + "<!-- RESULTS START -->\n" + table + "<!-- RESULTS END -->" + after,
                      encoding="utf-8")
    print(table, end="")


if __name__ == "__main__":
    build()
