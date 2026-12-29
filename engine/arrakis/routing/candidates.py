"""Penalise reused edges between approximate candidate searches."""
from __future__ import annotations

import numpy as np

from arrakis.routing.graph import RoadGraph
from arrakis.routing.td_dijkstra import estimated_weights, free_flow, static_route


def candidate_routes(graph: RoadGraph, origin: int, destination: int, hour: float,
                     edge_tail: np.ndarray, config: dict,
                     arrival: np.ndarray | None = None) -> list[list[int]]:
    arrival = free_flow(graph, origin) if arrival is None else arrival
    weights = estimated_weights(graph, arrival, hour, edge_tail, config["tie_time_weight"])
    found: list[list[int]] = []
    seen: set[tuple[int, ...]] = set()
    for _ in range(config["candidate_count"]):
        route = static_route(graph, origin, destination, weights)
        if route is None or graph.hours[route].sum() > config["max_road_hours"]:
            break
        key = tuple(route)
        if key not in seen:
            found.append(route)
            seen.add(key)
        weights[route] *= config["penalty_factor"]
    return found
