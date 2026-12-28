"""PR-05b mechanics use synthetic test inputs; schema uses a real verified excerpt."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd
import pytest
import yaml
from shapely.geometry import box

from arrakis.geo.population import (
    batches,
    build_output_table,
    combine_polygon_centroid,
    fractional_zonal_sum,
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


def test_population_null_and_centroid_fallback_keep_method() -> None:
    synthetic_values = {"1": 10.0, "2": None, "3": None, "4": 0.0}
    results = combine_polygon_centroid(synthetic_values, {"2": 3.5, "3": None})
    assert [row["population_worldpop"] for row in results] == [10.0, 3.5, None, 0.0]
    assert [row["method"] for row in results] == [
        "polygon_sum", "centroid_sample", None, "polygon_sum"
    ]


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
