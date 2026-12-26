"""Regenerate the clearly marked PR-03 50 by 50 mock risk-grid response."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[1]


def make_grid(config_path: Path, output_path: Path) -> int:
    config: dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    grid = config["grid"]
    step = float(grid["step"])
    latitude_first = float(grid["lat_first"])
    longitude_first = float(grid["lon_first"])
    latitude_count = int(grid["n_lat"])
    longitude_count = int(grid["n_lon"])
    if grid["lat_order"] != "descending":
        raise ValueError("ERA5 mock grid requires descending latitude order")

    cells = []
    for row in range(latitude_count):
        for column in range(longitude_count):
            cells.append(
                {
                    "lat": round(latitude_first - row * step, 6),
                    "lon": round(longitude_first + column * step, 6),
                    "p_heatwave": round(((row * 37 + column * 19) % 100) / 100, 2),
                    "interval_width": round(1 + ((row + column) % 12), 2),
                }
            )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    old = json.loads(output_path.read_text(encoding="utf-8")) if output_path.exists() else {}
    payload = {
        "mock": True,
        "data_as_of": old.get("data_as_of", "2026-01-01T00:00:00Z"),
        "cells": cells,
    }
    output_path.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")
    return len(cells)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "config/era5.yaml")
    parser.add_argument("--output", type=Path, default=ROOT / "api/mock_fixtures/risk-grid.json")
    args = parser.parse_args()
    count = make_grid(args.config, args.output)
    print(f"Wrote {count} explicitly mock grid cells to {args.output}")


if __name__ == "__main__":
    main()
