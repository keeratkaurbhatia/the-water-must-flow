"""Blocked forecast years and issue dates; no row-wise random splitting."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml


def load_splits(path: str | Path = "config/splits.yaml") -> dict[str, Any]:
    config = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    names = ("fit", "validation", "calibration", "test", "replay")
    blocks = [set(range(config[name][0], config[name][1] + 1)) for name in names]
    if any(left & right for i, left in enumerate(blocks) for right in blocks[i + 1:]):
        raise ValueError("forecast year blocks overlap")
    return config


def issue_dates(times: Any, years: list[int], config: dict[str, Any]) -> list[date]:
    """Assert every seven-day history and three-day future exists within each year."""
    import numpy as np

    present = {date.fromisoformat(str(value)[:10]) for value in np.asarray(times)}
    window = config["issue_window"]
    result = []
    for year in years:
        day = date(year, window["start_month"], window["start_day"])
        end = date(year, window["end_month"], window["end_day"])
        while day <= end:
            needed = [day + timedelta(days=offset) for offset in
                      range(1 - config["lookback_days"], max(config["leads"]) + 1)]
            if any(value.year != year or value not in present for value in needed):
                raise ValueError(f"missing lookback or target near issue date {day}")
            result.append(day)
            day += timedelta(days=1)
    return result


def years_for(config: dict[str, Any], block: str) -> list[int]:
    first, last = config[block]
    return list(range(first, last + 1))
