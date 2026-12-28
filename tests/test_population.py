"""PR-05b mechanics use synthetic test inputs; schema uses a real verified excerpt."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
import yaml
from shapely.geometry import GeometryCollection, LineString, Polygon, box

from arrakis.geo.population import (
    batches,
    build_output_table,
    combine_polygon_centroid,
    ee_centroid_coordinates,
    ee_polygon_geojson,
    earth_engine_batch,
    fractional_zonal_sum,
    reduction_values,
    summarize_population,
    validate_values,
)
from arrakis.integrity.manifest import load_verified


def test_population_batches_cover_each_village_once() -> None:
    synthetic_ids = list(range(3501))
    parts = list(batches(synthetic_ids, 1500))
    assert [len(part) for part in parts] == [1500, 1500, 501]
    assert [item for part in parts for item in part] == synthetic_ids
    with pytest.raises(ValueError, match="positive"):
        list(batches(synthetic_ids, 0))


def test_earth_engine_payload_retry_splits_and_preserves_order(monkeypatch: pytest.MonkeyPatch) -> None:
    import ee

    synthetic_villages = pd.DataFrame({"OBJECTID": [1, 2, 3, 4, 5]})
    attempted = []

    def fake_once(villages: pd.DataFrame, id_column: str, settings: dict) -> list[dict]:
        attempted.append(villages[id_column].tolist())
        if len(villages) > 2:
            raise ee.EEException("Request payload size exceeds the limit: 10485760 bytes.")
        return [{"village_id": str(value)} for value in villages[id_column]]

    monkeypatch.setattr("arrakis.geo.population._earth_engine_batch_once", fake_once)
    output = earth_engine_batch(synthetic_villages, "OBJECTID", {})
    assert [row["village_id"] for row in output] == ["1", "2", "3", "4", "5"]
    assert attempted == [[1, 2, 3, 4, 5], [1, 2], [3, 4, 5], [3], [4, 5]]


def test_earth_engine_payload_retry_does_not_hide_other_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    import ee

    def fake_once(villages: pd.DataFrame, id_column: str, settings: dict) -> list[dict]:
        raise ee.EEException("Permission denied")

    monkeypatch.setattr("arrakis.geo.population._earth_engine_batch_once", fake_once)
    with pytest.raises(ee.EEException, match="Permission denied"):
        earth_engine_batch(pd.DataFrame({"OBJECTID": [1, 2]}), "OBJECTID", {})


def test_earth_engine_payload_retry_names_single_oversized_village(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ee

    def fake_once(villages: pd.DataFrame, id_column: str, settings: dict) -> list[dict]:
        raise ee.EEException("Request payload size exceeds the limit: 10485760 bytes.")

    monkeypatch.setattr("arrakis.geo.population._earth_engine_batch_once", fake_once)
    with pytest.raises(ValueError, match="village 902 alone exceeds"):
        earth_engine_batch(pd.DataFrame({"OBJECTID": [902]}), "OBJECTID", {})


def test_population_null_and_centroid_fallback_keep_method() -> None:
    synthetic_values = {"1": 10.0, "2": None, "3": None, "4": 0.0}
    results = combine_polygon_centroid(synthetic_values, {"2": 3.5, "3": None})
    assert [row["population_worldpop"] for row in results] == [10.0, 3.5, None, 0.0]
    assert [row["method"] for row in results] == [
        "polygon_sum", "centroid_sample", None, "polygon_sum"
    ]


def test_reduction_values_reads_sum_property_from_synthetic_ee_result() -> None:
    synthetic_rows = [
        {"village_id": "a", "sum": 12.5},
        {"village_id": "b", "sum": None},
    ]
    assert reduction_values(synthetic_rows, "sum") == {"a": 12.5, "b": None}
    settings = yaml.safe_load(Path("config/population.yaml").read_text(encoding="utf-8"))
    assert settings["reduction_output"] == "sum"


def test_population_output_has_known_flag_and_constant_label() -> None:
    synthetic_villages = pd.DataFrame({"OBJECTID": [1, 2, 3], "Vill_LGD": [9, 9, None],
                                       "population": [100, None, None]})
    results = combine_polygon_centroid({"1": 5.0, "2": None}, {"2": 0.0})
    result = build_output_table(synthetic_villages, results, "OBJECTID",
                                "worldpop_2020_100m_modelled")
    assert result["population_known"].tolist() == [True, True, False]
    assert result["source"].unique().tolist() == ["worldpop_2020_100m_modelled"]
    assert "population" not in result
    assert result["village_id"].tolist() == ["1", "2", "3"]
    assert result.loc[1, "population_worldpop"] == 0
    assert pd.isna(result.loc[2, "population_worldpop"])


def test_population_rejects_invalid_and_duplicate_results() -> None:
    with pytest.raises(ValueError, match="invalid population"):
        validate_values([{"village_id": "1", "population_worldpop": -1, "method": "polygon_sum"}])
    with pytest.raises(ValueError, match="duplicate"):
        validate_values([{"village_id": "1", "population_worldpop": 1, "method": "polygon_sum"}] * 2)


def test_fractional_zonal_sum_for_tiny_synthetic_raster_and_polygon() -> None:
    synthetic_pixels = [(10, box(0, 0, 1, 1)), (20, box(1, 0, 2, 1))]
    synthetic_polygon = box(0.5, 0, 1.5, 1)
    assert fractional_zonal_sum(synthetic_pixels, synthetic_polygon) == 15
    assert fractional_zonal_sum(synthetic_pixels, box(0, 0, 0.1, 0.1)) == pytest.approx(0.1)


def test_ee_geojson_normalizes_coordinates_and_keeps_polygonal_area() -> None:
    synthetic_geometry = GeometryCollection([box(0, 0, 1, 1), LineString([(1, 1), (2, 2)])])
    payload = ee_polygon_geojson(synthetic_geometry, "synthetic-1")
    assert payload is not None and payload["type"] == "Polygon"
    assert isinstance(payload["coordinates"], list)
    assert isinstance(payload["coordinates"][0][0], list)
    assert ee_polygon_geojson(LineString([(0, 0), (1, 1)]), "synthetic-2") is None


def test_ee_geojson_drops_z_from_synthetic_polygonz() -> None:
    synthetic_polygonz = Polygon([(0, 0, 7), (1, 0, 7), (1, 1, 7), (0, 0, 7)])
    payload = ee_polygon_geojson(synthetic_polygonz, "synthetic-z")
    assert payload is not None
    assert all(len(point) == 2 for ring in payload["coordinates"] for point in ring)


def test_ee_geojson_reports_invalid_polygon_with_village_id() -> None:
    synthetic_bowtie = Polygon([(0, 0), (1, 1), (0, 1), (1, 0)])
    with pytest.raises(ValueError, match="village synthetic-3 has invalid polygon"):
        ee_polygon_geojson(synthetic_bowtie, "synthetic-3")


def test_ee_centroid_coordinates_are_native_finite_numbers() -> None:
    coordinates = ee_centroid_coordinates(box(0, 0, 2, 2), "synthetic-4")
    assert coordinates == [1.0, 1.0]
    assert all(type(value) is float for value in coordinates)


def test_population_summary_reports_unknown_and_osm_ratio() -> None:
    synthetic_villages = pd.DataFrame({
        "OBJECTID": [1, 2, 3, 4], "District": ["Jaisalmer", "Barmer", "Bikaner", "Jodhpur"],
        "population": [10, 20, None, None],
    })
    synthetic_results = combine_polygon_centroid({"1": 20, "2": 10, "3": 0, "4": None}, {})
    output = build_output_table(synthetic_villages, synthetic_results, "OBJECTID", "label")
    summary = summarize_population(synthetic_villages, output, "OBJECTID", "District",
                                   ["Jaisalmer", "Barmer", "Bikaner", "Jodhpur"])
    assert summary["population_known_share"] == 0.75
    assert summary["modelled_total_study_box"] == 30
    assert summary["modelled_to_osm_ratio_median"] == 1.25
    assert summary["modelled_total_by_district"]["Jodhpur"] is None


def test_verified_real_geo_excerpt_has_population_join_schema() -> None:
    fixture = Path("handoff/geo_excerpt.gpkg")
    geo_config = yaml.safe_load(Path("config/geo.yaml").read_text(encoding="utf-8"))
    villages = gpd.read_file(load_verified(fixture), layer="villages")
    id_column = geo_config["village_boundaries"]["id_column"]
    district_column = geo_config["village_boundaries"]["district_column"]
    assert {id_column, district_column, "population", "geometry"}.issubset(villages.columns)
    assert villages[id_column].notna().all()
    assert villages[id_column].is_unique
