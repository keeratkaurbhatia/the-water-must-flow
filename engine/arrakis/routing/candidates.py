"""Repeated time-dependent searches with penalties for already used edges."""
from __future__ import annotations

import numpy as np

from arrakis.routing.graph import RoadGraph
from arrakis.routing.td_dijkstra import shortest


def candidate_routes(graph: RoadGraph, origin: int, destination: int, hour: int,
                     edge_tail: np.ndarray, config: dict) -> list[list[int]]:
    penalties = np.zeros(len(graph.source), dtype=float)
    found: list[list[int]] = []
    seen: set[tuple[int, ...]] = set()
    for _ in range(config["candidate_count"]):
        result = shortest(graph, origin, destination, hour, edge_tail,
                          config["max_road_hours"], config["time_bin_minutes"],
                          config["tie_time_weight"], penalties)
        if result is None:
            break
        route, _ = result
        key = tuple(route)
        if key not in seen:
            found.append(route)
            seen.add(key)
        penalties[route] += config["penalty_step"] * graph.hours[route]
    return found
