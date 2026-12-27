"""Small helpers for a UTC-day hourly versus cosine diagnostic."""
from __future__ import annotations

from typing import Any

import numpy as np


def diurnal_errors(hourly: Any, predicted: Any, utc_hours: Any) -> dict[str, Any]:
    """Return mean absolute error, RMSE and worst absolute error grouped by UTC hour."""
    actual = np.asarray(hourly, dtype=float)
    estimate = np.asarray(predicted, dtype=float)
    if actual.shape != estimate.shape or actual.ndim != 1:
        raise ValueError("hourly and predicted temperatures must be equal-length one-dimensional arrays")
    valid = np.isfinite(actual) & np.isfinite(estimate)
    if not valid.any():
        raise ValueError("diurnal comparison has no finite paired temperatures")
    error = estimate[valid] - actual[valid]
    hour = np.asarray(utc_hours, dtype=int)
    if hour.shape != actual.shape:
        raise ValueError("utc_hours must match the temperature arrays")
    per_hour = {str(value): float(np.max(np.abs(error[hour[valid] == value])))
                for value in np.unique(hour[valid])}
    return {"mean_error_c": float(np.mean(error)), "mae_c": float(np.mean(np.abs(error))),
            "rmse_c": float(np.sqrt(np.mean(error**2))),
            "worst_error_c": float(np.max(np.abs(error))), "worst_error_by_hour_c": per_hour}


def compare_hourly(daily_path: Any, hourly_path: Any, config: dict[str, Any]) -> dict[str, Any]:
    """Compare all cells on matching UTC calendar days, with IST clock hours."""
    import xarray as xr

    from arrakis.harm.diurnal import hourly_temperature, monthly_diurnal_range
    from arrakis.ingest.era5 import load_era5
    from arrakis.integrity.manifest import load_verified

    daily = load_era5(daily_path)
    hourly = xr.open_dataset(load_verified(hourly_path))
    observed = hourly["temperature_2m"]
    if observed.attrs.get("units") not in {"degC", "C", "°C"}:
        raise ValueError("hourly temperature must be Celsius")
    if not np.array_equal(daily.latitude.values, hourly.latitude.values) or not np.array_equal(
        daily.longitude.values, hourly.longitude.values
    ):
        raise ValueError("hourly and daily grids differ")
    times = observed.time.values.astype("datetime64[h]")
    days = times.astype("datetime64[D]")
    available = daily.time.values.astype("datetime64[D]")
    positions = np.searchsorted(available, days)
    if np.any(positions >= len(available)) or not np.array_equal(available[positions], days):
        raise ValueError("hourly file has UTC days missing from the daily store")
    ranges = monthly_diurnal_range(daily, config["range_base_years"])
    months = days.astype("datetime64[M]").astype(int) % 12 + 1
    daily_max = daily.tmax.load().values[positions]
    daily_range = ranges.sel(month=xr.DataArray(months, dims="time")).values
    utc_hours = times.astype(int) % 24
    local_hours = (utc_hours + config["local_utc_offset_hours"]) % 24
    predicted = hourly_temperature(daily_max, daily_range, local_hours[:, None, None])
    broadcast_hours = np.broadcast_to(utc_hours[:, None, None], predicted.shape)
    return diurnal_errors(observed.load().values.ravel(), predicted.ravel(), broadcast_hours.ravel())
