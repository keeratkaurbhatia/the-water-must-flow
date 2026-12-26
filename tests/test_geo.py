from __future__ import annotations

from pathlib import Path

import pytest

from arrakis.geo.roads import largest_component_nodes, snap_nearest_node
from arrakis.geo.villages import _unique_population_lookup, era5_cell_id

GEO_FIXTURE = Path("handoff/geo_excerpt.gpkg")
GRID = {"lat_first": 29.45, "lon_first": 69.55, "step": 0.1, "n_lat": 50, "n_lon": 50}
BOX = {"north": 29.5, "south": 24.5, "west": 69.5, "east": 74.5}


def test_weak_graph_connectivity_finds_largest_arithmetic_component() -> None:
    nodes = {1, 2, 3, 4, 5}
    edges = {(1, 2), (2, 3), (4, 5)}
    assert largest_component_nodes(nodes, edges) == {1, 2, 3}


def test_nearest_node_snapping_respects_distance_limit() -> None:
    nodes = {10: (26.0, 70.0), 11: (27.0, 71.0)}
    assert snap_nearest_node(26.0, 70.0, nodes, 100, 6_371_008.8) == (10, 0.0)
    assert snap_nearest_node(26.0, 70.01, nodes, 1000, 6_371_008.8) == (None, None)


def test_measured_era5_cell_lookup_handles_all_inclusive_box_edges() -> None:
    assert era5_cell_id(29.5, 69.5, GRID, BOX) == 0
    assert era5_cell_id(24.5, 74.5, GRID, BOX) == 2499
    with pytest.raises(ValueError, match="outside"):
        era5_cell_id(24.49, 74.5, GRID, BOX)


def test_population_join_preserves_missing_population_as_null() -> None:
    import pandas as pd

    rows = pd.DataFrame({"census_code": ["001", "002"], "people": [120, None]})
    lookup = _unique_population_lookup(rows, "census_code", "people")
    assert lookup == {"001": 120, "002": None}


def test_real_geo_excerpt_has_osm_and_village_layers() -> None:
    if not GEO_FIXTURE.exists():
        pytest.skip("missing real fixture handoff/geo_excerpt.gpkg; run the PR-05 Colab notebook")
    import geopandas as gpd

    roads = gpd.read_file(GEO_FIXTURE, layer="roads")
    villages = gpd.read_file(GEO_FIXTURE, layer="villages")
    assert len(roads) > 0
    assert 1 <= len(villages) <= 50
