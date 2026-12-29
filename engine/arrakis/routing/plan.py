"""Choose route/hour by exact scenario CVaR and return time-harm Pareto options."""
from __future__ import annotations

from typing import Any

import numpy as np

from arrakis.routing.candidates import candidate_routes
from arrakis.routing.cvar import cvar, route_harms
from arrakis.routing.graph import RoadGraph, corridor
from arrakis.routing.td_dijkstra import shortest, tail_rate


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
         config: dict[str, Any], n_scenarios: int | None = None) -> dict[str, Any]:
    """Evaluate each hourly departure; no realised weather enters the choice."""
    count = n_scenarios or len(rates)
    if count > len(rates):
        raise ValueError("requested more scenarios than available")
    rates = rates[:count]
    small, start, end = corridor(graph, origin, destination, config["corridor_stretch"],
                                  config["corridor_padding_km"], config["km_per_degree"])
    edge_tail = tail_rate(rates, config["edge_tail_fraction"])
    options = []
    fastest = []
    candidate_counts = []
    # Constant road speeds make the fastest path independent of departure hour.
    quick = shortest(small, start, end, 0, edge_tail, config["max_road_hours"],
                     config["time_bin_minutes"], config["tie_time_weight"], risk_weight=0.0)
    if quick is None:
        raise ValueError("no route within road-time limit in the configured corridor")
    for hour in range(config["departure_hours"]):
        fastest_harms, quick_hours = route_harms(small, quick[0], hour, rates)
        fastest.append({"departure_hour": hour, "arrival_hour": hour + quick_hours,
                        "cvar_harm": cvar(fastest_harms, config["alpha"]),
                        "route": quick[0], "road_hours": quick_hours})
        routes = candidate_routes(small, start, end, hour, edge_tail, config)
        if quick[0] not in routes:
            routes.append(quick[0])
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
    return {"graph": small, "fastest_hour": best_fast, "timing_only": best_time,
            "timing_and_path": best_risk, "pareto": pareto(options),
            "candidate_count_used": min(candidate_counts)}
