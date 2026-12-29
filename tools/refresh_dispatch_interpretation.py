"""Regenerate a small, honest PR-12 interpretation from the saved summary only."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from arrakis.dispatch.report import interpretation
from arrakis.integrity.manifest import add_entry, load_verified, read_manifest, verify


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", type=Path, default=Path("reports/pr12_summary.json"))
    parser.add_argument("--manifest", type=Path, default=Path("data/MANIFEST.json"))
    parser.add_argument("--output", type=Path, default=Path("reports/dispatch_eval_interpretation.md"))
    args = parser.parse_args()
    summary = json.loads(load_verified(args.summary, args.manifest).read_text(encoding="utf-8"))
    content = interpretation(summary)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        if args.output.read_text(encoding="utf-8") != content:
            raise ValueError("existing interpretation differs; preserve it and inspect the new summary")
        verify(args.output)
    else:
        args.output.write_text(content, encoding="utf-8", newline="\n")
        if args.output.as_posix() not in {e["path"] for e in read_manifest().get("entries", [])}:
            stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
            add_entry(args.output,
                      "https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_DAILY_AGGR",
                      "Copernicus Licence", stamp, "N29.5 W69.5 S24.5 E74.5",
                      "2026-05-20/2026-05-29")
    print(args.output)


if __name__ == "__main__":
    main()
