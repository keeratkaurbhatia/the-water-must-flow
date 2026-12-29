"""Two-pass candidate search; final route scoring uses exact per-edge arrival times.

Pass 1 computes free-flow node arrivals in SciPy's C Dijkstra. Pass 2 fixes each
edge's tail harm at that estimated hour and solves a static shortest path. This
is an APPROXIMATION to time-dependent search. The planner evaluates every
candidate by exact scenario CVaR with its true per-edge arrival times.
"""
from __future__ import annotations

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

from arrakis.routing.graph import RoadGraph


def fifo(travel_hours: np.ndarray, departures: np.ndarray) -> bool:
    return bool(np.all(np.diff(departures + travel_hours) >= 0))


def tail_rate(rates: np.ndarray, fraction: float) -> np.ndarray:
    if rates.ndim != 3 or not 0 < fraction <= 1:
        raise ValueError("rates must be scenario x hour x cell and fraction in (0,1]")
    count = max(1, int(np.ceil(len(rates) * fraction)))
    return np.partition(rates, len(rates) - count, axis=0)[-count:].mean(axis=0)


def _matrix(graph: RoadGraph, weights: np.ndarray) -> csr_matrix:
    return csr_matrix((weights, (graph.source, graph.target)),
                      shape=(len(graph.node_id), len(graph.node_id)))


def free_flow(graph: RoadGraph, origin: int) -> np.ndarray:
    return np.asarray(dijkstra(_matrix(graph, graph.hours), directed=True,
                               indices=origin), dtype=float)


def _route(graph: RoadGraph, predecessor: np.ndarray, origin: int,
           destination: int) -> list[int] | None:
    if origin == destination:
        return []
    edges = []
    node = destination
    while node != origin:
        parent = int(predecessor[node])
        if parent < 0:
            return None
        matches = np.flatnonzero(graph.target[graph.offsets[parent]:graph.offsets[parent + 1]] == node)
        if not len(matches):
            raise ValueError("SciPy predecessor is absent from road graph")
        edges.append(int(graph.offsets[parent] + matches[0]))
        node = parent
    return edges[::-1]


def static_route(graph: RoadGraph, origin: int, destination: int,
                 weights: np.ndarray) -> list[int] | None:
    _, predecessor = dijkstra(_matrix(graph, weights), directed=True,
                              indices=origin, return_predecessors=True)
    return _route(graph, predecessor, origin, destination)


def estimated_weights(graph: RoadGraph, arrival: np.ndarray, departure_hour: float,
                      edge_tail: np.ndarray, tie_time_weight: float) -> np.ndarray:
    estimated = departure_hour + arrival[graph.source] + graph.hours
    hours = np.floor(np.where(np.isfinite(estimated), estimated, 0)).astype(int)
    valid = np.isfinite(estimated) & (hours >= 0) & (hours < len(edge_tail))
    weights = np.full(len(graph.source), np.inf)
    chosen = np.flatnonzero(valid)
    weights[chosen] = graph.hours[chosen] * (
        edge_tail[hours[chosen], graph.cell[chosen]] + tie_time_weight)
    return weights


def shortest(graph: RoadGraph, origin: int, destination: int, departure_hour: float,
             edge_tail: np.ndarray, limit_hours: float, tie_time_weight: float,
             penalty: np.ndarray | None = None,
             arrival: np.ndarray | None = None) -> tuple[list[int], float] | None:
    arrival = free_flow(graph, origin) if arrival is None else arrival
    weights = estimated_weights(graph, arrival, departure_hour, edge_tail, tie_time_weight)
    if penalty is not None:
        weights = weights * penalty
    route = static_route(graph, origin, destination, weights)
    if route is None:
        return None
    duration = float(graph.hours[route].sum())
    return (route, duration) if duration <= limit_hours else None
