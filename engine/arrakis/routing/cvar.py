"""Score complete routes by scenario harm; never sum edge-wise CVaRs."""
from __future__ import annotations

import numpy as np

from arrakis.routing.graph import RoadGraph


def route_harms(graph: RoadGraph, route: list[int], departure_hour: int,
                rates: np.ndarray) -> tuple[np.ndarray, float]:
    if rates.ndim != 3:
        raise ValueError("rates must be scenario x hour x cell")
    harms = np.zeros(len(rates), dtype=float)
    elapsed = 0.0
    for edge in route:
        elapsed += float(graph.hours[edge])
        hour = int(np.floor(departure_hour + elapsed))
        if hour < 0 or hour >= rates.shape[1]:
            raise ValueError("route runs beyond scenario time horizon")
        harms += graph.hours[edge] * rates[:, hour, graph.cell[edge]]
    return harms, elapsed


def cvar(harms: np.ndarray, alpha: float) -> float:
    values = np.asarray(harms, dtype=float)
    if values.ndim != 1 or not len(values) or not np.isfinite(values).all() or not 0 <= alpha < 1:
        raise ValueError("CVaR requires finite scenario harms and alpha in [0,1)")
    count = max(1, int(np.ceil((1 - alpha) * len(values))))
    return float(np.partition(values, len(values) - count)[-count:].mean())
