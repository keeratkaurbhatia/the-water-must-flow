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


def select_replay_window(calendar: Any, year: int = 2026) -> dict[str, Any]:
    """Choose the max-total contiguous seven-day window plus its three prior days.

    Equal totals keep the earliest window. The requested ten-day replay must be
    fully present; gaps raise instead of being silently filled.
    """
    import pandas as pd

    frame = calendar.loc[calendar["year"] == year, ["date", "flagged_cells"]].copy()
    frame["date"] = pd.to_datetime(frame["date"]).dt.strftime("%Y-%m-%d")
    frame = frame.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    if len(frame) < 10:
        raise ValueError("replay selection requires at least ten observed days")
    dates = pd.to_datetime(frame["date"])
    if not np.all(np.diff(dates.values).astype("timedelta64[D]") == np.timedelta64(1, "D")):
        raise ValueError("observed replay dates contain a gap; refusing to fill missing days")
    totals = frame["flagged_cells"].rolling(7, min_periods=7).sum()
    end_position = int(totals.idxmax())
    start_position = end_position - 6
    replay_start = start_position - 3
    if replay_start < 0:
        raise ValueError("three observed days before the selected seven-day window are unavailable")
    return {"dates": frame.loc[replay_start:end_position, "date"].tolist(),
            "seven_day_total": int(totals.iloc[end_position]),
            "seven_day_start": frame.loc[start_position, "date"],
            "seven_day_end": frame.loc[end_position, "date"],
            "year": year}


def busiest_day(flag_counts: Any) -> str:
    """Return earliest date with the largest non-NaN flagged_cells count."""
    import pandas as pd

    frame = flag_counts[["date", "flagged_cells"]].copy()
    frame["date"] = pd.to_datetime(frame["date"]).dt.strftime("%Y-%m-%d")
    frame["flagged_cells"] = pd.to_numeric(frame["flagged_cells"], errors="coerce")
    frame = frame.dropna(subset=["flagged_cells"]).sort_values("date", kind="stable")
    if frame.empty:
        raise ValueError("no non-NaN flagged_cells values")
    return str(frame.loc[frame["flagged_cells"].idxmax(), "date"])


def draw_busiest_day_map(tmax: Any, flagged: Any, date: str, flagged_cells: int) -> Any:
    """Draw daily max temperature with heat-wave cells marked; latitude is north-up."""
    import matplotlib.pyplot as plt
    import numpy as np

    temperature = np.asarray(tmax)
    mask = np.asarray(flagged, dtype=bool)
    lat = np.asarray(tmax.latitude.values)
    lon = np.asarray(tmax.longitude.values)
    fig, axis = plt.subplots()
    image = axis.pcolormesh(lon, lat, temperature, shading="auto", cmap="inferno")
    if lat.size > 1 and lat[0] > lat[-1]:
        axis.invert_yaxis()
    axis.contour(lon, lat, mask.astype(float), levels=[0.5], colors=["#fff8f2"], linewidths=0.8)
    colorbar = fig.colorbar(image, ax=axis)
    colorbar.set_label("Daily maximum temperature (C)")
    axis.set_title(f"{date} · {flagged_cells} flagged cells")
    axis.set_xlabel("Longitude (E)")
    axis.set_ylabel("Latitude (N)")
    return fig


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
