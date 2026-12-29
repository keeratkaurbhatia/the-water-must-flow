"""Refresh PR-11 evidence counts from its saved real ablation rows; no rerouting."""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

from arrakis.routing.ablation import add_evidence_counts, write_report


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--drive-root", type=Path, required=True)
    args = parser.parse_args()
    root = args.drive_root
    summary_path = root / "pr11/pr11_summary.json"
    report_path = root / "pr11/routing_ablation.md"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    rows = summary["rows"]
    if len(rows) != summary["evaluated_pairs"]:
        raise ValueError("saved ablation row count differs from summary")
    add_evidence_counts(summary, rows)
    summary_path.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n",
                            encoding="utf-8")
    write_report(summary, report_path)
    archive = root / "pr11_handoff.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in (summary_path, report_path, root / "pr11/roads_graph_major_manifest.json"):
            bundle.write(path, arcname=path.name)
    print(f"positive baseline: {summary['positive_baseline_pair_days']}/{len(rows)}")
    print(f"path better than timing: {summary['path_better_than_timing_pair_days']}/{len(rows)}")
    print(f"nonzero realised fastest harm: {summary['nonzero_realised_fastest_pair_days']}/{len(rows)}")
    print(f"Updated {summary_path}, {report_path}, and {archive}")


if __name__ == "__main__":
    main()
