"""Temperature based hourly harm planning rate; thresholds are configurable."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import yaml


def hourly_harm_rate(temperature_c: Any, config: dict[str, Any] | None = None) -> Any:
    """Return the configured step rate for scalar or array temperatures."""
    settings = config or yaml.safe_load(Path("config/harm.yaml").read_text(encoding="utf-8"))
    bands = np.asarray(settings["bands_c"], dtype=float)
    rates = np.asarray(settings["hourly_rates"], dtype=float)
    if len(rates) != len(bands) + 1 or np.any(np.diff(bands) <= 0):
        raise ValueError("harm config needs one more rate than ascending temperature bands")
    result = np.asarray(rates[np.digitize(temperature_c, bands, right=False)])
    return float(result) if result.ndim == 0 else result
