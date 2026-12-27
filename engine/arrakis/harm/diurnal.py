"""Approximate hourly temperature from daily extrema and monthly mean range."""
from __future__ import annotations

from typing import Any

import numpy as np


def hourly_temperature(tmax_c: Any, climatological_range_c: Any,
                       hour_local: Any) -> Any:
    """Cosine cycle with minimum at 03:00 and peak at 15:00 local IST.

    The minimum is not forecast: climatological monthly mean (daily max-min)
    from the verified ERA5-Land daily store supplies the range.
    """
    maximum, daily_range, hour = np.broadcast_arrays(tmax_c, climatological_range_c, hour_local)
    if np.any(daily_range < 0):
        raise ValueError("climatological diurnal range cannot be negative")
    minimum = maximum - daily_range
    mean = (maximum + minimum) / 2
    amplitude = daily_range / 2
    result = mean + amplitude * np.cos(2 * np.pi * (hour - 15) / 24)
    return float(result) if result.ndim == 0 else result


def monthly_diurnal_range(dataset: Any, base_years: list[int]) -> Any:
    """Mean of daily tmax-tmin by calendar month, computed from verified store."""
    selected = dataset.sel(time=slice(f"{base_years[0]}-01-01", f"{base_years[1]}-12-31"))
    daily_range = selected.tmax - selected.tmin
    return daily_range.groupby("time.month").mean("time").load()
