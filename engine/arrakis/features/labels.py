"""IMD-style per-cell labels; this is a grid approximation to the rule requiring
two stations in a subdivision for two days. A heat-wave day is flagged on the
second day of a qualifying run, matching IMD declaration on the second
consecutive day; the first day is not itself flagged. Grid row indexing follows
descending latitude (29.45 N first); flat cell id is i_lat * 50 + i_lon.
"""
from __future__ import annotations

from typing import Any


def label_heatwaves(tmax: Any, anomaly: Any) -> tuple[Any, Any]:
    candidate = ((tmax >= 40) & (anomaly >= 4.5)) | (tmax >= 45)
    severe = (anomaly > 6.4) | (tmax >= 47)
    confirmed = candidate & candidate.shift(time=1, fill_value=False)
    return confirmed, severe & confirmed


def cell_id(latitude: float, longitude: float, grid: dict[str, Any], box: dict[str, float]) -> int:
    if not (box["south"] <= latitude <= box["north"] and box["west"] <= longitude <= box["east"]):
        raise ValueError("point outside study box")
    row = round((grid["lat_first"] - latitude) / grid["step"])
    col = round((longitude - grid["lon_first"]) / grid["step"])
    return max(0, min(grid["n_lat"]-1, row))*grid["n_lon"] + max(0, min(grid["n_lon"]-1, col))
