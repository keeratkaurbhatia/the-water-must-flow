"""Time-expanded Dijkstra on a pruned graph; road travel times are constant and FIFO."""
from __future__ import annotations

import heapq

import numpy as np

from arrakis.routing.graph import RoadGraph


def fifo(travel_hours: np.ndarray, departures: np.ndarray) -> bool:
    """Later starts cannot arrive earlier on a constant-speed edge."""
    return bool(np.all(np.diff(departures + travel_hours) >= 0))


def tail_rate(rates: np.ndarray, fraction: float) -> np.ndarray:
    """Worst scenario fraction at each UTC hour and ERA5 cell."""
    if rates.ndim != 3 or not 0 < fraction <= 1:
        raise ValueError("rates must be scenario x hour x cell and fraction in (0,1]")
    count = max(1, int(np.ceil(len(rates) * fraction)))
    return np.partition(rates, len(rates) - count, axis=0)[-count:].mean(axis=0)


def shortest(graph: RoadGraph, origin: int, destination: int, departure_hour: int,
             edge_tail: np.ndarray, limit_hours: float, bin_minutes: int,
             tie_time_weight: float, penalty: np.ndarray | None = None,
             risk_weight: float = 1.0) -> tuple[list[int], float] | None:
    """Minimise arrival-hour edge risk over node/time bins; return edge IDs and road hours."""
    if bin_minutes <= 0 or edge_tail.ndim != 2 or penalty is not None and len(penalty) != len(graph.source):
        raise ValueError("invalid time bins, risk field, or edge penalties")
    heap = [(0.0, 0.0, origin, -1, -1)]
    best: dict[tuple[int, int], float] = {}
    labels: list[tuple[int, int, float, int]] = []
    while heap:
        cost, elapsed, node, parent, edge = heapq.heappop(heap)
        bucket = int(elapsed * 60 // bin_minutes)
        key = (node, bucket)
        if cost >= best.get(key, float("inf")):
            continue
        best[key] = cost
        label = len(labels)
        labels.append((parent, edge, elapsed, node))
        if node == destination:
            route = []
            while label >= 0:
                parent, edge, _, _ = labels[label]
                if edge >= 0:
                    route.append(edge)
                label = parent
            return route[::-1], elapsed
        for index in range(int(graph.offsets[node]), int(graph.offsets[node + 1])):
            arrival = elapsed + float(graph.hours[index])
            hour = int(np.floor(departure_hour + arrival))
            if arrival > limit_hours or hour >= edge_tail.shape[0] or hour < 0:
                continue
            next_cost = cost + graph.hours[index] * (
                risk_weight * edge_tail[hour, graph.cell[index]] + tie_time_weight)
            if penalty is not None:
                next_cost += float(penalty[index])
            next_node = int(graph.target[index])
            next_key = (next_node, int(arrival * 60 // bin_minutes))
            if next_cost < best.get(next_key, float("inf")):
                heapq.heappush(heap, (float(next_cost), arrival, next_node, label, index))
    return None
