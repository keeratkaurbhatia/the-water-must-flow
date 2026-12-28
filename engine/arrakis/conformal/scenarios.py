"""Whole-day standardized residual maps preserve within-day spatial correlation."""
from __future__ import annotations

import numpy as np


def calibration_maps(dates: np.ndarray, cells: np.ndarray, scores: np.ndarray,
                     shape: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """Require complete, unique north-first maps; never fill missing cells."""
    days = np.unique(dates)
    maps = np.empty((len(days), *shape), dtype=float)
    width = shape[1]
    for index, day in enumerate(days):
        selected = dates == day
        ids = cells[selected].astype(int)
        if len(ids) != shape[0] * width or not np.array_equal(np.sort(ids),
                                                              np.arange(shape[0] * width)):
            raise ValueError(f"incomplete calibration residual map for {day}")
        maps[index, ids // width, ids % width] = scores[selected]
    if not np.isfinite(maps).all():
        raise ValueError("calibration residual maps contain non-finite values")
    return days, maps


def draw_scenarios(forecast: np.ndarray, spread: np.ndarray, maps: np.ndarray,
                   count: int, seed: int) -> np.ndarray:
    if forecast.shape != spread.shape or maps.ndim != 3 or maps.shape[1:] != forecast.shape:
        raise ValueError("scenario grid shapes disagree")
    if count < 1 or not len(maps):
        raise ValueError("scenario count and calibration maps must be positive")
    picked = np.random.default_rng(seed).integers(len(maps), size=count)
    return forecast[None, :, :] + spread[None, :, :] * maps[picked]
