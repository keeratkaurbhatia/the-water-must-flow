"""Manifest-verified local replay state and read-only engine-backed responses."""
from __future__ import annotations

import json
import math
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import geopandas as gpd
import yaml

from arrakis.dispatch.assign import assign
from arrakis.dispatch.need import village_needs
from arrakis.geo.villages import era5_cell_id
from arrakis.integrity.manifest import load_verified
from arrakis.routing.cache import get_route
from arrakis.routing.graph import load_graph


@lru_cache(maxsize=1)
def state() -> dict[str, Any]:
    cfg = yaml.safe_load(Path("config/api.yaml").read_text(encoding="utf-8"))
    era5 = yaml.safe_load(Path("config/era5.yaml").read_text(encoding="utf-8"))
    with np.load(load_verified(cfg["replay_cache"]), allow_pickle=False) as source:
        replay = {name: source[name] for name in source.files}
    if replay["latitude"][0] <= replay["latitude"][-1]:
        raise ValueError("replay latitude must be north-first")
    graph = load_graph(cfg["road_graph"], era5["grid"], era5["study_box"])
    villages = gpd.read_parquet(load_verified(cfg["village_table"])).copy()
    population = pd.read_parquet(load_verified(cfg["population_table"]))
    if population.village_id.astype(str).duplicated().any():
        raise ValueError("duplicate verified population village IDs")
    villages["village_id"] = villages.OBJECTID.astype(str)
    villages["cell_id"] = villages.era5_cell_id.astype(int)
    villages["population_worldpop"] = villages.village_id.map(
        population.set_index(population.village_id.astype(str)).population_worldpop)
    cache = json.loads(load_verified(cfg["route_cache"]).read_text(encoding="utf-8"))
    if cache.get("format") != "arrakis.routes.v1":
        raise ValueError("unsupported verified route cache")
    return {"config": cfg, "era5": era5, "replay": replay, "graph": graph,
            "node_index": {int(value): index for index, value in enumerate(graph.node_id)},
            "villages": villages, "routes": cache}


def day_index(day: str) -> int:
    dates = state()["replay"]["dates"].astype(str).tolist()
    if day not in dates:
        raise ValueError(f"date {day} is outside the verified replay window")
    return dates.index(day)


@lru_cache(maxsize=30)
def grid(day: str) -> dict[str, Any]:
    data = state()["replay"]
    index = day_index(day)
    cells = []
    for row, lat in enumerate(data["latitude"]):
        for column, lon in enumerate(data["longitude"]):
            cells.append({"lat": float(lat), "lon": float(lon),
                          "p_heatwave": float(data["p_any"][index, row, column]),
                          "interval_width": float(data["upper"][index, 0, row, column] -
                                                  data["lower"][index, 0, row, column])})
    return {"mock": False, "data_as_of": day + "T00:00:00Z", "cells": cells}


def forecast(day: str, lead: int, lat: float, lon: float, alpha: float) -> dict[str, Any]:
    bundle = state()
    cell = era5_cell_id(lat, lon, bundle["era5"]["grid"], bundle["era5"]["study_box"])
    index = day_index(day)
    row, column = divmod(cell, bundle["era5"]["grid"]["n_lon"])
    data = bundle["replay"]
    if alpha not in (0.1, 0.2):
        raise ValueError("forecast cache supports alpha 0.1 or 0.2")
    lower, upper = ("lower80", "upper80") if alpha == 0.2 else ("lower", "upper")
    return {"mock": False, "data_as_of": day + "T00:00:00Z", "date": day, "alpha": alpha,
            "lead_days": lead, "cell": {"lat": float(data["latitude"][row]),
            "lon": float(data["longitude"][column]),
            "tmax_pred": float(data["forecast"][index, lead - 1, row, column]),
            "lower": float(data[lower][index, lead - 1, row, column]),
            "upper": float(data[upper][index, lead - 1, row, column]),
            "p_heatwave": float(data["p_any"][index, row, column])}}


def route(day: str, depot: str, village_id: str) -> dict[str, Any]:
    bundle = state()
    day_index(day)
    entry = get_route(bundle["routes"], day, depot, village_id)
    graph = bundle["graph"]
    indices = [bundle["node_index"][int(node)] for node in entry["osm_node_path"]]
    departure = datetime.combine(date.fromisoformat(day) + timedelta(days=1),
                                 datetime.min.time(), timezone.utc) + timedelta(
                                     hours=float(entry["departure_hour"]))
    arrival = departure + timedelta(hours=float(entry["arrival_hour"] - entry["departure_hour"]))
    variant = {"path": {"type": "LineString", "coordinates": [
        [float(graph.lon[node]), float(graph.lat[node])] for node in indices]},
        "depart_utc": departure.isoformat().replace("+00:00", "Z"),
        "arrive_utc": arrival.isoformat().replace("+00:00", "Z"), "expected_harm": None,
        "cvar_harm": float(entry["cvar_road_harm"]),
        "water_delivered_person_days": None}
    return {"mock": False, "data_as_of": day + "T00:00:00Z",
            "variants": {"survivable": variant}}


@lru_cache(maxsize=10)
def villages(day: str) -> dict[str, Any]:
    bundle = state()
    index = day_index(day)
    water = yaml.safe_load(Path("config/water.yaml").read_text(encoding="utf-8"))
    rows = village_needs(bundle["villages"], bundle["replay"]["p_any"][index].reshape(-1), water)
    items = []
    for row in rows.itertuples():
        point = row.geometry
        known = bool(row.population_known)
        items.append({"id": row.village_id, "name": str(row.Vill_name),
                      "lat": float(point.y), "lon": float(point.x),
                      "population": float(row.population_worldpop) if known else None,
                      "population_known": known, "need_score": float(row.need_score),
                      "district": str(row.District)})
    return {"mock": False, "data_as_of": day + "T00:00:00Z", "villages": items}


def dispatch(day: str, tanker_count: int) -> dict[str, Any]:
    bundle = state()
    index = day_index(day)
    water = yaml.safe_load(Path("config/water.yaml").read_text(encoding="utf-8"))
    fleet = yaml.safe_load(Path("config/fleet.yaml").read_text(encoding="utf-8"))
    depots = [town["district"] for town in
              yaml.safe_load(Path("config/depots.yaml").read_text(encoding="utf-8"))["towns"]]
    needs = village_needs(bundle["villages"], bundle["replay"]["p_any"][index].reshape(-1), water)
    plan = assign(needs, bundle["routes"], day, depots, tanker_count, water, fleet)
    needed = {(item["depot"], str(item["village"])) for item in plan["assignments"]}
    cached = {(item["depot"], str(item["village_id"])): item
              for item in bundle["routes"]["entries"] if item["issue_date"] == day}
    for depot in depots:
        plan["totals"][f"demand_person_days_{depot}"] = sum(
            float(cached[key]["need_litres"]) / water["litres_per_person_day"]
            for key in needed if key[0] == depot)
    report = json.loads(load_verified(bundle["config"]["dispatch_report"]).read_text(encoding="utf-8"))
    measured = next((row for row in report["rows"] if row["issue_date"] == day
                     and row["fleet_per_depot"] == tanker_count and row["variant"] == "planner"), None)
    if measured is not None:
        observed_ids = sorted(str(row["village"]) for row in measured["assignment_population_known"])
        planned_ids = sorted(str(row["village"]) for row in plan["assignments"])
        if (observed_ids == planned_ids and
                math.isclose(measured["person_days"], plan["totals"]["person_days"], abs_tol=1e-6) and
                math.isclose(measured["cvar_harm"], plan["totals"]["cvar_harm"], abs_tol=1e-6)):
            plan["totals"]["realised_harm"] = float(measured["realised_harm"])
    return plan


@lru_cache(maxsize=1)
def backtest_summary() -> dict[str, Any]:
    """Expose only measured numbers in manifest-verified report files."""
    cfg = yaml.safe_load(Path("config/api.yaml").read_text(encoding="utf-8"))
    forecast_report = json.loads(load_verified(cfg["forecast_report"]).read_text(encoding="utf-8"))
    interval_report = json.loads(load_verified(cfg["interval_report"]).read_text(encoding="utf-8"))
    routing_report = json.loads(load_verified(cfg["routing_report"]).read_text(encoding="utf-8"))
    dispatch_report = json.loads(load_verified(cfg["dispatch_report"]).read_text(encoding="utf-8"))
    scores = {(row["model"], row["lead"]): row for row in forecast_report["scores"]
              if row["block"] == "test" and row["group"] == "all"}
    fleet_one = [row for row in dispatch_report["rows"] if row["fleet_per_depot"] == 1
                 and row["variant"] == "planner"]
    realised_harm = sum(float(row["realised_harm"]) for row in fleet_one)
    metrics = {
        "coverage_2025_90": float(interval_report["result"]["test_90_coverage"]),
        "forecast_rmse_2025_lead3": float(scores[("LightGBM", 3)]["rmse"]),
        "persistence_rmse_2025_lead3": float(scores[("persistence", 3)]["rmse"]),
        "routing_path_gain_median_2026": float(routing_report["path_gain_over_timing_median"]),
    }
    if realised_harm > 0:
        metrics["person_days_per_realised_harm_fleet1_2026"] = (
            sum(float(row["person_days"]) for row in fleet_one) / realised_harm)
    return {"mock": False, "data_as_of": cfg["replay_end"] + "T00:00:00Z", "metrics": metrics}
