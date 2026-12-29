"""Choose route/hour by exact scenario CVaR and return time-harm Pareto options."""
from __future__ import annotations

from typing import Any

import numpy as np

from arrakis.routing.candidates import candidate_routes
from arrakis.routing.cvar import cvar, route_harms
from arrakis.routing.graph import RoadGraph, corridor
from arrakis.routing.td_dijkstra import free_flow, static_route, tail_rate


def pareto(options: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(options, key=lambda item: (item["arrival_hour"], item["cvar_harm"]))
    result: list[dict[str, Any]] = []
    least_harm = float("inf")
    for item in ordered:
        if item["cvar_harm"] < least_harm:
            result.append(item)
            least_harm = item["cvar_harm"]
    return result


def plan(graph: RoadGraph, origin: int, destination: int, rates: np.ndarray,
         config: dict[str, Any], n_scenarios: int | None = None,
         risk_tail: np.ndarray | None = None) -> dict[str, Any]:
    """Evaluate 12 three-hour departures; exact scenario CVaR decides the route."""
    count = n_scenarios or len(rates)
    if count > len(rates):
        raise ValueError("requested more scenarios than available")
    rates = rates[:count]
    small, start, end = corridor(graph, origin, destination, config["corridor_stretch"],
                                  config["corridor_padding_km"], config["km_per_degree"])
    edge_tail = tail_rate(rates, config["edge_tail_fraction"]) if risk_tail is None else risk_tail
    options = []
    fastest = []
    candidate_counts = []
    # Free-flow pass is reused for all departures; road speeds are constant.
    arrival = free_flow(small, start)
    quick = static_route(small, start, end, small.hours)
    if quick is None or small.hours[quick].sum() > config["max_road_hours"]:
        raise ValueError("no route within road-time limit in the configured corridor")
    for hour in range(0, config["departure_hours"], config["departure_step_hours"]):
        fastest_harms, quick_hours = route_harms(small, quick, hour, rates)
        fastest.append({"departure_hour": hour, "arrival_hour": hour + quick_hours,
                        "cvar_harm": cvar(fastest_harms, config["alpha"]),
                        "route": quick, "road_hours": quick_hours})
        routes = candidate_routes(small, start, end, hour, edge_tail, config, arrival)
        if quick not in routes:
            routes.append(quick)
        candidate_counts.append(len(routes))
        scored = []
        for route in routes:
            harms, duration = route_harms(small, route, hour, rates)
            scored.append({"departure_hour": hour, "arrival_hour": hour + duration,
                           "cvar_harm": cvar(harms, config["alpha"]),
                           "route": route, "road_hours": duration})
        options.append(min(scored, key=lambda item: (item["cvar_harm"], item["arrival_hour"])))
    if not options or not fastest:
        raise ValueError("no route within road-time limit in the configured corridor")
    best_fast = min(fastest, key=lambda item: (item["arrival_hour"], item["departure_hour"]))
    best_time = min(fastest, key=lambda item: (item["cvar_harm"], item["arrival_hour"]))
    best_risk = min(options, key=lambda item: (item["cvar_harm"], item["arrival_hour"]))
    return {"graph": small, "corridor_origin": start,
            "fastest_hour": best_fast, "timing_only": best_time,
            "timing_and_path": best_risk, "pareto": pareto(options),
            "candidate_count_used": min(candidate_counts),
            "corridor_nodes": len(small.node_id), "corridor_edges": len(small.source)}
