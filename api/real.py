"""Manifest-verified local replay state and read-only engine-backed responses."""
from __future__ import annotations

import json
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
    return assign(needs, bundle["routes"], day, depots, tanker_count, water, fleet)
