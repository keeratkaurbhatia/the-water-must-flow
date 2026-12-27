"""Per-cell ERA5-Land day-of-year normals and anomalies.

The 2010-2020 normals use only 11 years and are noisy; 2021-2026 are outside
the base period, while 2010-2020 anomalies are slightly in-sample.
"""
from __future__ import annotations

from typing import Any

import numpy as np


def _clim_day(times: Any) -> np.ndarray:
    dates = np.asarray(times).astype("datetime64[D]")
    output = []
    for value in dates:
        text = np.datetime_as_string(value, unit="D")
        month, day = int(text[5:7]), int(text[8:10])
        canonical = np.datetime64(f"2001-{month:02d}-{min(day, 28) if month == 2 else day:02d}")
        output.append(int((canonical - np.datetime64("2001-01-01")).astype(int)) + 1)
    return np.asarray(output)


def season_coverage(dataset: Any) -> dict[int, dict[str, Any]]:
    """Discover each year's observed date bounds and missing calendar days."""
    times = np.asarray(dataset.time.values).astype("datetime64[D]")
    result: dict[int, dict[str, Any]] = {}
    for year in sorted({int(str(day)[:4]) for day in times}):
        present = np.unique(times[np.char.startswith(times.astype(str), str(year))])
        expected = np.arange(np.datetime64(f"{year}-01-01"), np.datetime64(f"{year+1}-01-01"))
        gaps = np.setdiff1d(expected[(expected >= present.min()) & (expected <= present.max())], present)
        result[year] = {"first": str(present.min()), "last": str(present.max()),
                        "gaps": [str(day) for day in gaps],
                        "year_round": len(present) == len(expected) and not len(gaps)}
    return result


def climatology(dataset: Any, coverage: dict[int, dict[str, Any]], base_start: int = 2010,
                base_end: int = 2020, window: int = 15) -> tuple[Any, Any, dict[str, Any]]:
    """Return smoothed per-cell normals and anomalies; clip seasonal edges, wrap only full years."""
    import xarray as xr

    observed = dataset["tmax"]
    base = observed.where((observed.time.dt.year >= base_start) &
                          (observed.time.dt.year <= base_end), drop=True)
    doy = _clim_day(base.time.values)
    samples = base.assign_coords(clim_day=("time", doy)).groupby("clim_day").mean("time")
    available = set(int(day) for day in samples.clim_day.values)
    full = all(coverage[y]["year_round"] for y in range(base_start, base_end + 1) if y in coverage)
    radius = window // 2
    values = []
    for day in range(1, 366):
        indices = np.arange(day-radius, day+radius+1)
        if full:
            indices = ((indices - 1) % 365) + 1
        else:
            indices = indices[(indices >= 1) & (indices <= 365)]
        indices = np.asarray([index for index in indices if int(index) in available])
        if not len(indices):
            values.append(samples.isel(clim_day=0, drop=True) * np.nan)
        else:
            values.append(samples.sel(clim_day=indices).mean("clim_day"))
    normal = xr.concat(values, dim=xr.IndexVariable("clim_day", np.arange(1, 366)))
    obs_day = xr.DataArray(_clim_day(observed.time.values), dims="time", coords={"time": observed.time})
    anomaly = observed - normal.sel(clim_day=obs_day)
    return normal, anomaly, {"base_start": base_start, "base_end": base_end,
                             "base_years": base_end-base_start+1,
                             "edge_handling": "circular wrap" if full else "clipped and renormalized"}
