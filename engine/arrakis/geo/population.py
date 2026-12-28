"""WorldPop village estimates; keep original OSM population separate."""

from __future__ import annotations

import math
import json
import logging
import shutil
from collections.abc import Iterable, Iterator, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from arrakis.integrity.manifest import (
    add_entry,
    canonical_json,
    load_verified,
    read_manifest,
    sha256_file,
    write_manifest,
)


def batches(rows: Sequence[Any], size: int) -> Iterator[Sequence[Any]]:
    if size <= 0:
        raise ValueError("population batch size must be positive")
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


def validate_values(results: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Reject duplicate IDs and invalid counts, but preserve unknown as null."""
    checked, seen = [], set()
    for row in results:
        village_id = str(row["village_id"])
        if village_id in seen:
            raise ValueError(f"duplicate population result for {village_id}")
        seen.add(village_id)
        value = row.get("population_worldpop")
        if value is not None and (not math.isfinite(float(value)) or float(value) < 0):
            raise ValueError(f"invalid population estimate for {village_id}: {value}")
        method = row.get("method")
        if method not in ("polygon_sum", "centroid_sample", None):
            raise ValueError(f"invalid population method for {village_id}: {method}")
        if (value is None) != (method is None):
            raise ValueError(f"population and method disagree for {village_id}")
        checked.append({"village_id": village_id, "population_worldpop": value, "method": method})
    return checked


def combine_polygon_centroid(polygon_values: dict[str, float | None],
                             centroid_values: dict[str, float | None]) -> list[dict[str, Any]]:
    """Use point sampling only when a polygon has no raster pixels."""
    if not set(centroid_values).issubset(polygon_values):
        raise ValueError("centroid result has no matching polygon")
    results = []
    for village_id, polygon_value in polygon_values.items():
        centroid_value = centroid_values.get(village_id) if polygon_value is None else None
        value = polygon_value if polygon_value is not None else centroid_value
        method = "polygon_sum" if polygon_value is not None else (
            "centroid_sample" if centroid_value is not None else None)
        results.append({"village_id": village_id, "population_worldpop": value, "method": method})
    return validate_values(results)


def reduction_values(rows: Sequence[dict[str, Any]], output_name: str) -> dict[str, float | None]:
    """Read the actual reduceRegions output property, preserving masked nulls."""
    values: dict[str, float | None] = {}
    for row in rows:
        village_id = str(row["village_id"])
        if village_id in values:
            raise ValueError(f"duplicate Earth Engine result for {village_id}")
        values[village_id] = row.get(output_name)
    return values


def fractional_zonal_sum(pixels: Sequence[tuple[float, Any]], polygon: Any) -> float:
    """Reference calculation for small rasters; EE uses quantized fractional weights."""
    return sum(float(value) * pixel.intersection(polygon).area / pixel.area
               for value, pixel in pixels if pixel.intersects(polygon))


def ee_polygon_geojson(geometry: Any, village_id: str) -> dict[str, Any] | None:
    """Use XY polygonal area from PolygonZ source and GeoJSON-native coordinate lists."""
    from shapely import force_2d
    from shapely.geometry import mapping
    from shapely.ops import unary_union
    from shapely.validation import explain_validity

    if geometry is None or geometry.is_empty:
        return None
    geometry = force_2d(geometry)
    if geometry.geom_type == "GeometryCollection":
        parts = [part for part in geometry.geoms
                 if part.geom_type in ("Polygon", "MultiPolygon") and not part.is_empty]
        geometry = unary_union(parts) if parts else None
    if geometry is None or geometry.geom_type not in ("Polygon", "MultiPolygon"):
        return None
    if not geometry.is_valid:
        raise ValueError(f"village {village_id} has invalid polygon: {explain_validity(geometry)}")
    try:
        return json.loads(json.dumps(mapping(geometry), allow_nan=False))
    except (TypeError, ValueError) as error:
        raise ValueError(f"village {village_id} has non-finite or invalid coordinates") from error


def ee_centroid_coordinates(geometry: Any, village_id: str) -> list[float]:
    """Return finite native Python numbers for Earth Engine's point validator."""
    point = geometry.centroid
    coordinates = [float(point.x), float(point.y)]
    if not all(math.isfinite(value) for value in coordinates):
        raise ValueError(f"village {village_id} has non-finite centroid coordinates")
    return coordinates


def build_output_table(villages: Any, results: Iterable[dict[str, Any]],
                       id_column: str, source_label: str) -> Any:
    """Return one estimate per source village without modifying its OSM column."""
    import pandas as pd

    if id_column not in villages or villages[id_column].isna().any():
        raise ValueError(f"village id {id_column} is missing or null")
    ids = villages[id_column].astype(str)
    if ids.duplicated().any():
        raise ValueError(f"village id {id_column} is not unique")
    checked = validate_values(results)
    result = pd.DataFrame(checked, columns=["village_id", "population_worldpop", "method"])
    if not set(result["village_id"]).issubset(set(ids)):
        raise ValueError("population results include an unknown village id")
    output = pd.DataFrame({"village_id": ids.to_numpy()}).merge(result, on="village_id", how="left",
                                                             validate="one_to_one", sort=False)
    output["population_worldpop"] = pd.to_numeric(output["population_worldpop"], errors="coerce")
    output["population_known"] = output["population_worldpop"].notna()
    output["source"] = source_label
    return output


def summarize_population(villages: Any, output: Any, id_column: str, district_column: str,
                         district_names: Sequence[str]) -> dict[str, Any]:
    """Report coverage, district totals, and agreement with the OSM-tagged subset."""
    import pandas as pd

    source = villages[[id_column, district_column, "population"]].copy()
    source[id_column] = source[id_column].astype(str)
    joined = source.merge(output, left_on=id_column, right_on="village_id", validate="one_to_one")
    if len(joined) != len(villages):
        raise ValueError("population output does not contain every village")
    known = joined["population_known"]
    district_totals = {}
    for district in district_names:
        subset = joined[joined[district_column].astype(str).str.casefold() == district.casefold()]
        if subset.empty:
            raise ValueError(f"district {district} not found in village table")
        total = subset["population_worldpop"].sum(min_count=1)
        district_totals[district] = float(total) if pd.notna(total) else None
    osm = pd.to_numeric(joined["population"], errors="coerce")
    comparable = joined.loc[known & osm.gt(0), "population_worldpop"] / osm.loc[known & osm.gt(0)]
    study_total = joined["population_worldpop"].sum(min_count=1)
    return {
        "village_count": len(joined),
        "population_known_count": int(known.sum()),
        "population_known_share": float(known.mean()),
        "modelled_total_study_box": float(study_total) if pd.notna(study_total) else None,
        "modelled_total_by_district": district_totals,
        "osm_comparison_count": len(comparable),
        "modelled_to_osm_ratio_median": float(comparable.median()) if len(comparable) else None,
        "modelled_to_osm_ratio_q25": float(comparable.quantile(0.25)) if len(comparable) else None,
        "modelled_to_osm_ratio_q75": float(comparable.quantile(0.75)) if len(comparable) else None,
        "centroid_fallback_count": int(output["method"].eq("centroid_sample").sum()),
        "missing_count": int((~known).sum()),
    }


def load_population_inputs(village_path: str | Path, boundary_path: str | Path,
                           geo_config: dict[str, Any], manifest_path: str | Path) -> tuple[Any, Any]:
    """Verify both PR-05 inputs, then match source polygons to processed village IDs."""
    import geopandas as gpd
    from shapely.geometry import box

    villages = gpd.read_parquet(load_verified(village_path, manifest_path))
    boundary = load_verified(boundary_path, manifest_path)
    polygons = gpd.read_file(f"zip://{boundary.as_posix()}")
    id_column = geo_config["village_boundaries"]["id_column"]
    if id_column not in villages or id_column not in polygons:
        raise ValueError(f"{id_column} is absent from a PR-05 input")
    null_count = int(villages[id_column].isna().sum())
    ids = villages[id_column].astype(str)
    duplicate_count = int(ids[~villages[id_column].isna()].duplicated().sum())
    if null_count or duplicate_count:
        raise ValueError(f"processed {id_column} has {null_count} null and "
                         f"{duplicate_count} duplicate IDs; choose a verified unique source key")
    polygons = polygons[polygons[id_column].astype(str).isin(set(ids))].copy()
    if polygons.crs is None:
        raise ValueError("village polygons have no CRS")
    polygons = polygons.to_crs("EPSG:4326")
    study = geo_config["study_box"]
    clip = box(study["west"], study["south"], study["east"], study["north"])
    polygons.geometry = polygons.geometry.intersection(clip)
    polygons = polygons[polygons.geometry.notna() & ~polygons.geometry.is_empty].copy()
    polygon_ids = polygons[id_column].astype(str)
    if polygons[id_column].isna().any() or polygon_ids.duplicated().any() or set(polygon_ids) != set(ids):
        raise ValueError(f"verified boundary {id_column} values do not match processed villages one-to-one")
    return villages, polygons


def earth_engine_batch(polygons: Any, id_column: str, settings: dict[str, Any]) -> list[dict[str, Any]]:
    """Split only requests rejected for exceeding Earth Engine's payload limit."""
    import ee

    try:
        return _earth_engine_batch_once(polygons, id_column, settings)
    except ee.EEException as error:
        if "Request payload size exceeds the limit" not in str(error):
            raise
        if len(polygons) < 2:
            village_id = polygons[id_column].iloc[0]
            raise ValueError(f"village {village_id} alone exceeds the Earth Engine payload limit") from error
        midpoint = len(polygons) // 2
        logging.warning("Earth Engine payload limit at %s polygons; splitting request", len(polygons))
        return (earth_engine_batch(polygons.iloc[:midpoint], id_column, settings)
                + earth_engine_batch(polygons.iloc[midpoint:], id_column, settings))


def _earth_engine_batch_once(polygons: Any, id_column: str,
                             settings: dict[str, Any]) -> list[dict[str, Any]]:
    """Only Earth Engine boundary: weighted polygon sums, then centroid samples for nulls."""
    import ee

    collection = (ee.ImageCollection(settings["dataset_id"])
                  .filter(ee.Filter.eq("year", int(settings["year"])))
                  .filter(ee.Filter.eq("country", settings["country"])))
    if collection.size().getInfo() != 1:
        raise ValueError("WorldPop collection has no unique country/year image; check population.yaml")
    image = ee.Image(collection.first())
    if settings["band"] not in image.bandNames().getInfo():
        raise ValueError(f"WorldPop band {settings['band']} is unavailable")
    image = image.select(settings["band"])
    by_id = {str(village_id): None for village_id in polygons[id_column]}
    features = []
    for village_id, geometry in zip(polygons[id_column], polygons.geometry):
        payload = ee_polygon_geojson(geometry, str(village_id))
        if payload is not None:
            try:
                features.append(ee.Feature(ee.Geometry(payload), {"village_id": str(village_id)}))
            except ee.EEException as error:
                raise ValueError(f"village {village_id} has unsupported GeoJSON polygon") from error
    if features:
        reduced = image.reduceRegions(collection=ee.FeatureCollection(features), reducer=ee.Reducer.sum(),
                                      scale=int(settings["scale_m"]), tileScale=int(settings["tile_scale"]))
        compact = reduced.map(lambda feature: ee.Feature(None, feature.toDictionary()))
        rows = [feature["properties"] for feature in compact.getInfo()["features"]]
        by_id.update(reduction_values(rows, settings["reduction_output"]))
    missing = polygons[polygons[id_column].astype(str).isin(
        [key for key, value in by_id.items() if value is None])]
    if len(missing):
        points = [ee.Feature(ee.Geometry.Point(ee_centroid_coordinates(geometry, str(village_id))),
                             {"village_id": str(village_id)})
                  for village_id, geometry in zip(missing[id_column], missing.geometry)]
        sampled = image.reduceRegions(collection=ee.FeatureCollection(points), reducer=ee.Reducer.sum(),
                                      scale=int(settings["scale_m"]), tileScale=int(settings["tile_scale"]))
        small = sampled.map(lambda feature: ee.Feature(None, feature.toDictionary()))
        fallback = reduction_values([feature["properties"] for feature in small.getInfo()["features"]],
                                    settings["reduction_output"])
    else:
        fallback = {}
    if set(by_id) != set(polygons[id_column].astype(str)):
        raise ValueError("Earth Engine did not return every requested village")
    return combine_polygon_centroid(by_id, fallback)


def estimate_population_checkpointed(villages: Any, polygons: Any, id_column: str,
                                      settings: dict[str, Any], checkpoint_dir: Path,
                                      input_hashes: dict[str, str]) -> Any:
    """Resume verified Drive batch results; refuse checkpoints for changed inputs."""
    import hashlib

    import pandas as pd

    revision = f"revision_{int(settings['checkpoint_revision'])}"
    checkpoint_dir = checkpoint_dir / revision
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = checkpoint_dir / "checkpoint_manifest.json"
    fingerprint = hashlib.sha256(canonical_json({
        "inputs": input_hashes, "settings": settings,
    })).hexdigest()
    manifest = read_manifest(manifest_path)
    if manifest and manifest.get("input_fingerprint") != fingerprint:
        raise ValueError("population checkpoints belong to different input files or settings")
    if not manifest:
        write_manifest({"input_fingerprint": fingerprint, "entries": []}, manifest_path)
    results = []
    for index, group in enumerate(batches(list(range(len(polygons))), int(settings["batch_size"]))):
        chunk = polygons.iloc[list(group)]
        local_path = Path("handoff") / revision / f"pr05b_batch_{index:03}.parquet"
        drive_path = checkpoint_dir / local_path.name
        entries = read_manifest(manifest_path)["entries"]
        registered = any(entry["path"] == local_path.as_posix() for entry in entries)
        if drive_path.exists():
            if not registered:
                raise ValueError(f"checkpoint {drive_path} has no manifest entry")
            batch = pd.read_parquet(load_verified(drive_path, manifest_path))
        else:
            if registered:
                raise ValueError(f"registered checkpoint {drive_path} is missing")
            batch = pd.DataFrame(validate_values(earth_engine_batch(chunk, id_column, settings)))
            local_path.parent.mkdir(parents=True, exist_ok=True)
            batch.to_parquet(local_path, index=False)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
            add_entry(local_path, settings["source_url"], settings["licence"], now,
                      settings["area"], str(settings["year"]), manifest_path)
            shutil.copy2(local_path, drive_path)
            if sha256_file(drive_path) != sha256_file(local_path):
                raise ValueError(f"checkpoint copy hash mismatch: {drive_path}")
        if batch["village_id"].astype(str).tolist() != chunk[id_column].astype(str).tolist():
            raise ValueError(f"checkpoint IDs differ from input batch {index}")
        results.extend(batch.astype(object).where(pd.notna(batch), None).to_dict("records"))
    output = build_output_table(villages, results, id_column, settings["source_label"])
    if not output["population_known"].any():
        raise ValueError("WorldPop returned no known village populations; inspect a verified sample "
                         "before treating the checkpoint results as data")
    return output
