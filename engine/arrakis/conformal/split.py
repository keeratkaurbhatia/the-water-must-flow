"""Split conformal per lead: scale on 2022-23, scores on 2024, test on 2025.

Neighbouring grid cells are correlated. Effective calibration sample size is closer
to days than cell-days; the 2024 calibration set is only one season of days.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import numpy as np


def scale_features(issue_dates: np.ndarray, cells: np.ndarray, prediction: np.ndarray,
                   n_lon: int) -> np.ndarray:
    """Features available in PR-08 residual rows and at forecast issue time."""
    days = np.array([date.fromisoformat(str(value)[:10]).timetuple().tm_yday
                     for value in issue_dates])
    angle = 2 * np.pi * (days - 1) / 365.25
    return np.column_stack((np.sin(angle), np.cos(angle), cells // n_lon,
                            cells % n_lon, prediction)).astype(np.float32)


def fit_scale(residuals: Any, lead: int, config: dict[str, Any], n_lon: int,
              model_path: Path) -> Any:
    """Fit absolute out-of-sample residuals from PR-08 validation years only."""
    import lightgbm as lgb

    rows = residuals.loc[residuals.lead == lead]
    years = rows.issue_date.astype(str).str[:4].astype(int)
    if rows.empty or not years.isin((2022, 2023)).all():
        raise ValueError("scale fit requires only 2022-2023 validation residuals")
    x = scale_features(rows.issue_date.to_numpy(), rows.cell_id.to_numpy(),
                       rows.prediction.to_numpy(), n_lon)
    y = np.abs(rows.residual.to_numpy(dtype=float))
    valid = np.isfinite(x).all(axis=1) & np.isfinite(y)
    indices = np.flatnonzero(valid)
    if not len(indices):
        raise ValueError(f"lead {lead}: no valid scale training rows")
    if len(indices) > config["scale_fit_rows"]:
        indices = np.sort(np.random.default_rng(config["seed"] + lead).choice(
            indices, config["scale_fit_rows"], replace=False))
    model = lgb.LGBMRegressor(n_estimators=config["scale_trees"],
                              learning_rate=config["scale_learning_rate"],
                              num_leaves=config["scale_leaves"], random_state=config["seed"],
                              n_jobs=-1, verbosity=-1)
    model.fit(x[indices], y[indices])
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model.booster_.save_model(str(model_path))
    return model.booster_


def sigma(booster: Any, x: np.ndarray, floor: float) -> np.ndarray:
    result = np.maximum(np.asarray(booster.predict(x), dtype=float), floor)
    if not np.isfinite(result).all():
        raise ValueError("scale prediction contains non-finite values")
    return result


def corrected_quantile(scores: np.ndarray, alpha: float) -> float:
    """Order statistic at ceil((n+1)(1-alpha)); infinity if rank exceeds n."""
    values = np.sort(np.asarray(scores, dtype=float).ravel())
    values = values[np.isfinite(values)]
    if not 0 < alpha < 1 or not len(values):
        raise ValueError("alpha and finite calibration scores are required")
    rank = int(np.ceil((len(values) + 1) * (1 - alpha)))
    return float(values[rank - 1]) if rank <= len(values) else float("inf")


def interval(prediction: np.ndarray, spread: np.ndarray, quantile: float) -> tuple[np.ndarray, np.ndarray]:
    radius = quantile * spread
    return prediction - radius, prediction + radius


def coverage(actual: np.ndarray, lower: np.ndarray, upper: np.ndarray) -> float:
    valid = np.isfinite(actual) & np.isfinite(lower) & np.isfinite(upper)
    if not valid.any():
        raise ValueError("no valid held-out values")
    return float(np.mean((actual[valid] >= lower[valid]) & (actual[valid] <= upper[valid])))
