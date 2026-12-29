"""Routing mechanics use arithmetic test inputs; one-edge schema uses real OSM."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import yaml

from arrakis.integrity.manifest import load_verified
from arrakis.routing.cvar import cvar, route_harms
from arrakis.routing.graph import RoadGraph, from_arrays
from arrakis.routing.plan import plan
from arrakis.routing.td_dijkstra import _search_arrays, fifo, shortest, tail_rate


def synthetic_test_graph() -> RoadGraph:
    """Arithmetic graph for route-choice mechanics, not weather or OSM data."""
    return RoadGraph(np.arange(3), np.array([26.0, 26.0, 26.0]),
                     np.array([71.0, 71.1, 71.2]), np.array([0, 0, 1]),
                     np.array([2, 1, 2]), np.array([1000.0] * 3),
                     np.array([40.0] * 3), np.array([1.0] * 3),
                     np.array([0, 1, 2]), np.array([0, 2, 3, 3]))


def test_fifo_and_exact_cvar_tail() -> None:
    assert fifo(np.array(1.25), np.arange(8, dtype=float))
    assert cvar(np.array([1.0, 2.0, 3.0, 4.0]), 0.5) == 3.5
    assert cvar(np.array([1.0, 2.0, 3.0, 4.0]), 0.0) == 2.5


def test_arrival_hour_and_near_zero_alpha_choose_expected_harm() -> None:
    graph = synthetic_test_graph()
    rates = np.zeros((4, 72, 3), dtype=float)
    rates[:, :, 0] = np.array([0.0, 0.0, 0.0, 20.0])[:, None]
    rates[:, :, 1:] = 3.0
    harms, duration = route_harms(graph, [0], 0, rates)
    np.testing.assert_array_equal(harms, [0, 0, 0, 20])
    assert duration == 1.0
    config = {"candidate_count": 2, "penalty_step": 10.0, "max_road_hours": 14.0,
              "departure_hours": 1, "time_bin_minutes": 15, "tie_time_weight": 1e-6,
              "corridor_stretch": 2.0, "corridor_padding_km": 20.0, "km_per_degree": 111.0,
              "edge_tail_fraction": 0.25, "alpha": 0.001}
    answer = plan(graph, 0, 2, rates, config)
    assert answer["timing_and_path"]["cvar_harm"] == pytest.approx(np.mean(harms))
    assert answer["timing_and_path"]["road_hours"] == 1.0
    config["alpha"] = 0.95
    assert plan(graph, 0, 2, rates, config)["timing_and_path"]["road_hours"] == 2.0


def test_time_dependent_path_uses_arrival_hour() -> None:
    graph = synthetic_test_graph()
    risk = np.ones((72, 3))
    risk[1, 0] = 10
    result = shortest(graph, 0, 2, 0, risk, 14, 15, 1e-6)
    assert result is not None and result[0] == [1, 2]
    assert tail_rate(np.stack([risk, risk * 2]), 0.5).shape == risk.shape


def test_compiled_and_plain_search_agree_on_tiny_arithmetic_graph() -> None:
    graph = synthetic_test_graph()
    risk = np.ones((72, 3))
    risk[1, 0] = 10
    expected = _search_arrays(graph.offsets, graph.target, graph.hours, graph.cell,
                              0, 2, 0, risk, 14.0, 15, 1e-6,
                              np.zeros(len(graph.source)), 1.0)
    assert shortest(graph, 0, 2, 0, risk, 14.0, 15, 1e-6) == expected


def test_real_osm_excerpt_one_edge_schema() -> None:
    fixture = Path("handoff/geo_excerpt.gpkg")
    if not fixture.exists():
        pytest.skip(f"missing real fixture {fixture}")
    import geopandas as gpd

    roads = gpd.read_file(load_verified(fixture), layer="roads")
    row = next(row for _, row in roads.iterrows() if row.geometry.geom_type == "LineString" and
               row.geometry.coords[0] != row.geometry.coords[-1] and row["from"] != row["to"])
    start, end = row.geometry.coords[0], row.geometry.coords[-1]
    arrays = {"node_id": np.array([int(row["from"]), int(row["to"])]),
              "node_lat": np.array([start[1], end[1]]),
              "node_lon": np.array([start[0], end[0]]),
              "from": np.array([int(row["from"])]),
              "to": np.array([int(row["to"])]),
              "length_m": np.array([row["length_m"]]), "speed_kmh": np.array([row["speed_kmh"]]),
              "travel_time_s": np.array([row["travel_time_s"]])}
    era5 = yaml.safe_load(Path("config/era5.yaml").read_text())
    graph = from_arrays(arrays, era5["grid"], era5["study_box"])
    rates = np.ones((72, 2500))
    result = shortest(graph, 0, 1, 0, rates, 14, 15, 1e-6)
    assert result is not None and len(result[0]) == 1
