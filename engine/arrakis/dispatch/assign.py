"""Deterministic, prefix-stable single-trip tanker assignment."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any, Protocol

class MultiStopPlanner(Protocol):
    """Future OR-Tools multi-stop implementation; intentionally unimplemented."""

    def plan(self, *args: Any, **kwargs: Any) -> dict[str, Any]: ...


def preferred_trip(trip: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Discard a cached route dominated by its fastest-path alternative."""
    fastest = trip.get("fastest_hour")
    if (fastest is not None
            and float(fastest["cvar_road_harm"]) <= float(trip["cvar_road_harm"])
            and float(fastest["road_hours"]) <= float(trip["road_hours"])):
        return fastest, True
    return trip, False


def assign(villages: Any, routes: dict[str, Any], issue_date: str,
           depots: list[str], fleet_per_depot: int, water: dict[str, Any],
           fleet: dict[str, Any], *, baseline: bool = False) -> dict[str, Any]:
    """Score only cached, reachable trips; allocate depots round-robin.

    `baseline=True` requires a separately scored fastest-hour route in each
    cache entry. It refuses to substitute the optimised route silently.
    """
    if fleet_per_depot < 0:
        raise ValueError("fleet size must be nonnegative")
    rows = villages.copy()
    rows["village_id"] = rows["village_id"].astype(str)
    if rows.village_id.duplicated().any():
        raise ValueError("duplicate village IDs")
    rows = rows.set_index("village_id", drop=False)
    remaining = (rows.water_demand_litres / water["litres_per_person_day"]).to_dict()
    cache = {(str(e["issue_date"]), str(e["depot"]), str(e["village_id"])): e
             for e in routes["entries"]}
    selected: dict[str, list[str]] = {}
    for depot in depots:
        available = [vid for vid in rows.index if (issue_date, depot, vid) in cache]
        available.sort(key=lambda vid: (-float(rows.loc[vid, "need_score"]),
                                        -float(rows.loc[vid, "water_demand_litres"]), vid))
        selected[depot] = available[:int(fleet["top_villages_per_depot"])]
    assignments = []
    capacity = min(float(fleet["person_days_per_tanker"]),
                   float(water["tanker_capacity_litres"] / water["litres_per_person_day"]))
    for index in range(fleet_per_depot):
        for depot in depots:
            options = []
            for vid in selected[depot]:
                trip = cache[(issue_date, depot, vid)]
                route = trip.get("fastest_hour") if baseline else preferred_trip(trip)[0]
                if route is None:
                    if baseline:
                        raise ValueError("cache lacks fastest-hour baseline; generate it from verified road and weather inputs")
                    continue
                if float(route["road_hours"]) > fleet["max_road_hours"]:
                    continue
                delivered = min(capacity, float(remaining[vid]))
                if delivered <= 0:
                    continue
                harm = float(route["cvar_road_harm"])
                if baseline:
                    key = (float(route["road_hours"]), vid)
                else:
                    key = (-delivered / max(harm, fleet["harm_floor"]),
                           -float(rows.loc[vid, "need_score"]),
                           float(route["road_hours"]), vid)
                options.append((key, vid, route, delivered, harm))
            if not options:
                continue
            _, vid, route, delivered, harm = min(options)
            remaining[vid] -= delivered
            departure = datetime.combine(date.fromisoformat(issue_date) + timedelta(days=1),
                                         datetime.min.time(), timezone.utc) + timedelta(hours=float(route["departure_hour"]))
            assignments.append({"tanker": f"{depot}-{index + 1}", "depot": depot,
                                "village": vid, "depart_utc": departure.isoformat().replace("+00:00", "Z"),
                                "person_days": delivered, "cvar_harm": harm})
    return {"mock": False, "data_as_of": issue_date + "T00:00:00Z",
            "assignments": assignments,
            "totals": {"person_days": sum(a["person_days"] for a in assignments),
                       "cvar_harm": sum(a["cvar_harm"] for a in assignments),
                       "heat_weighted_person_days": sum(
                           a["person_days"] * float(rows.loc[a["village"], "p_any_heatwave"])
                           for a in assignments),
                       "population_unknown_assignments": float(sum(
                           not bool(rows.loc[a["village"], "population_known"])
                           for a in assignments))}}


def plan_json(plan: dict[str, Any]) -> bytes:
    return (json.dumps(plan, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()
