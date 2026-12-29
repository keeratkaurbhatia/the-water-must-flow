"""Time-expanded Dijkstra on a pruned graph; road travel times are constant and FIFO."""
from __future__ import annotations

import heapq

import numpy as np

from arrakis.routing.graph import RoadGraph

try:
    from numba import njit
except ImportError:  # The optional routing extra is absent in lightweight CI.
    njit = None


def fifo(travel_hours: np.ndarray, departures: np.ndarray) -> bool:
    """Later starts cannot arrive earlier on a constant-speed edge."""
    return bool(np.all(np.diff(departures + travel_hours) >= 0))


def tail_rate(rates: np.ndarray, fraction: float) -> np.ndarray:
    """Worst scenario fraction at each UTC hour and ERA5 cell."""
    if rates.ndim != 3 or not 0 < fraction <= 1:
        raise ValueError("rates must be scenario x hour x cell and fraction in (0,1]")
    count = max(1, int(np.ceil(len(rates) * fraction)))
    return np.partition(rates, len(rates) - count, axis=0)[-count:].mean(axis=0)


def _search_arrays(offsets: np.ndarray, target: np.ndarray, travel: np.ndarray,
                   cell: np.ndarray, origin: int, destination: int, departure_hour: int,
                   edge_tail: np.ndarray, limit_hours: float, bin_minutes: int,
                   tie_time_weight: float, penalty: np.ndarray,
                   risk_weight: float) -> tuple[list[int], float]:
    heap = [(0.0, 0.0, origin, 0)]
    best: dict[tuple[int, int], float] = {(origin, 0): 0.0}
    parents = [-1]
    edges = [-1]
    while heap:
        cost, elapsed, node, label = heapq.heappop(heap)
        bucket = int(elapsed * 60 // bin_minutes)
        key = (node, bucket)
        if cost > best[key]:
            continue
        if node == destination:
            route = []
            while label >= 0:
                parent, edge = parents[label], edges[label]
                if edge >= 0:
                    route.append(edge)
                label = parent
            return route[::-1], elapsed
        for index in range(int(offsets[node]), int(offsets[node + 1])):
            arrival = elapsed + float(travel[index])
            hour = int(np.floor(departure_hour + arrival))
            if arrival > limit_hours or hour >= edge_tail.shape[0] or hour < 0:
                continue
            next_cost = cost + travel[index] * (
                risk_weight * edge_tail[hour, cell[index]] + tie_time_weight) + penalty[index]
            next_node = int(target[index])
            next_key = (next_node, int(arrival * 60 // bin_minutes))
            if next_cost < best.get(next_key, float("inf")):
                best[next_key] = float(next_cost)
                next_label = len(parents)
                parents.append(label)
                edges.append(index)
                heapq.heappush(heap, (float(next_cost), arrival, next_node, next_label))
    return [-1], -1.0


_compiled_search = njit(cache=True)(_search_arrays) if njit is not None else _search_arrays


def shortest(graph: RoadGraph, origin: int, destination: int, departure_hour: int,
             edge_tail: np.ndarray, limit_hours: float, bin_minutes: int,
             tie_time_weight: float, penalty: np.ndarray | None = None,
             risk_weight: float = 1.0) -> tuple[list[int], float] | None:
    """Minimise arrival-hour edge risk; Numba compiles this when routing extra is installed."""
    if bin_minutes <= 0 or edge_tail.ndim != 2 or penalty is not None and len(penalty) != len(graph.source):
        raise ValueError("invalid time bins, risk field, or edge penalties")
    penalties = np.zeros(len(graph.source), dtype=np.float64) if penalty is None else penalty
    route, elapsed = _compiled_search(graph.offsets, graph.target, graph.hours, graph.cell,
                                      origin, destination, departure_hour, edge_tail,
                                      limit_hours, bin_minutes, tie_time_weight,
                                      penalties, risk_weight)
    return (list(route), elapsed) if elapsed >= 0 else None


def warm_search(graph: RoadGraph, edge_tail: np.ndarray, config: dict) -> float:
    """Compile the optional search on real graph arrays; return warm-up seconds."""
    if njit is None:
        return 0.0
    import time

    started = time.perf_counter()
    shortest(graph, 0, 0, 0, edge_tail, config["max_road_hours"],
             config["time_bin_minutes"], config["tie_time_weight"])
    return time.perf_counter() - started
