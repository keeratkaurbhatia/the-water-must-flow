from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any, Protocol

from arrakis.geo.roads import NodeSnapIndex, largest_component_nodes, snap_nearest_node
from arrakis.integrity.manifest import load_verified


class PopulationSource(Protocol):
    """Population attachment strategy; unmatched villages remain null."""

    name: str

    def attach(self, villages: Any, config: dict[str, Any], table_path: Path | None,
               osm_places: list[dict[str, Any]] | None) -> Any: ...


class CensusPopulationSource:
    name = "census_pca"

    def attach(self, villages: Any, config: dict[str, Any], table_path: Path | None,
               osm_places: list[dict[str, Any]] | None) -> Any:
        import pandas as pd

        if table_path is None:
            raise ValueError("census_pca source requires the PCA table path")
        settings = config["population"]
        code_col = settings["table_code_column"]
        population_col = settings["total_population_column"]
        table = pd.read_csv(load_verified(table_path), dtype={code_col: "string"})
        boundary_code = config["village_boundaries"]["census_code_column"]
        _require_columns(villages, [boundary_code])
        _require_columns(table, [code_col, population_col])
        width = int(settings["census_code_width"])
        lookup = _unique_population_lookup(table, code_col, population_col, width)
        result = villages.copy()
        result["population"] = result[boundary_code].map(lambda value: lookup.get(_normal_code(value, width)))
        return result


class OsmPopulationSource:
    name = "osm_places"

    def attach(self, villages: Any, config: dict[str, Any], table_path: Path | None,
               osm_places: list[dict[str, Any]] | None) -> Any:
        if osm_places is None:
            raise ValueError("osm_places source requires OSM place nodes")
        name_col = config["village_boundaries"]["name_column"]
        _require_columns(villages, [name_col])
        lookup: dict[str, int] = {}
        duplicate: set[str] = set()
        for place in osm_places:
            key = _normal_name(place.get("name"))
            population = place.get("population")
            if not key or population is None:
                continue
            if key in lookup:
                duplicate.add(key)
            lookup[key] = int(population)
        for key in duplicate:
            lookup.pop(key, None)
        result = villages.copy()
        result["population"] = result[name_col].map(lambda value: lookup.get(_normal_name(value)))
        return result


class GriddedPopulationSource:
    name = "gridded"

    def attach(self, villages: Any, config: dict[str, Any], table_path: Path | None,
               osm_places: list[dict[str, Any]] | None) -> Any:
        import pandas as pd

        if table_path is None:
            raise ValueError("gridded population requires the verified PR-05b output table")
        id_column = config["village_boundaries"]["id_column"]
        _require_columns(villages, [id_column])
        estimates = pd.read_parquet(load_verified(table_path))
        _require_columns(estimates, ["village_id", "population_worldpop", "method",
                                     "population_known", "source"])
        if estimates["village_id"].duplicated().any():
            raise ValueError("duplicate village IDs in gridded population table")
        result = villages.copy()
        result[id_column] = result[id_column].astype(str)
        return result.merge(estimates, left_on=id_column, right_on="village_id",
                            how="left", validate="one_to_one")


def population_source(name: str) -> PopulationSource:
    logging.info("population source selected: %s", name)
    sources: dict[str, PopulationSource] = {
        "census_pca": CensusPopulationSource(),
        "osm_places": OsmPopulationSource(),
        "gridded": GriddedPopulationSource(),
    }
    try:
        return sources[name]
    except KeyError as error:
        raise ValueError(f"unknown population source: {name}") from error


def era5_cell_id(latitude: float, longitude: float, grid: dict[str, Any],
                 study_box: dict[str, float]) -> int:
    """Map a coordinate to a clamped row-major ID in the measured native ERA5 grid."""
    if not (study_box["south"] <= latitude <= study_box["north"] and
            study_box["west"] <= longitude <= study_box["east"]):
        raise ValueError("coordinate lies outside the configured ERA5 study box")
    step = float(grid["step"])
    lat_position = (float(grid["lat_first"]) - latitude) / step
    lon_position = (longitude - float(grid["lon_first"])) / step
    row = min(int(grid["n_lat"]) - 1, max(0, int(lat_position + 0.5)))
    col = min(int(grid["n_lon"]) - 1, max(0, int(lon_position + 0.5)))
    return row * int(grid["n_lon"]) + col


def build_villages(boundary_path: str | Path, graph: Any, config: dict[str, Any],
                   table_path: str | Path | None = None,
                   osm_places: list[dict[str, Any]] | None = None) -> tuple[Any, dict[str, Any]]:
    """Verify, clip, centroid, populate, snap, and assign measured ERA5 cell IDs."""
    import geopandas as gpd
    from shapely.geometry import box

    source = load_verified(boundary_path)
    if config["village_boundaries"]["format"] == "zip_shapefile":
        villages = gpd.read_file(f"zip://{source.as_posix()}")
    else:
        villages = gpd.read_file(source)
    boundary = config["study_box"]
    if villages.crs is None:
        raise ValueError("village boundary file must declare its CRS")
    villages = villages.to_crs("EPSG:4326")
    clip = box(boundary["west"], boundary["south"], boundary["east"], boundary["north"])
    villages = villages[villages.geometry.notna()].copy()
    villages.geometry = villages.geometry.intersection(clip)
    villages = villages[~villages.geometry.is_empty].copy()
    centroid = villages.to_crs(config["village_boundaries"]["centroid_crs"])
    centroid.geometry = centroid.geometry.centroid
    villages = centroid.to_crs("EPSG:4326")
    table = Path(table_path) if table_path is not None else None
    source_impl = population_source(config["population"]["source"])
    villages = source_impl.attach(villages, config, table, osm_places)

    node_coords = {node: (attrs["y"], attrs["x"]) for node, attrs in graph.nodes(data=True)}
    component = largest_component_nodes(graph.nodes, graph.edges)
    snap_limit = float(config["population"]["snap_distance_m"])
    radius = float(config["population"]["earth_radius_m"])
    snap_index = NodeSnapIndex(node_coords, radius, config["population"]["snap_projection"])
    snap_nodes, snap_distances, cell_ids = [], [], []
    for point in villages.geometry:
        node, distance = snap_index.snap(point.y, point.x, snap_limit)
        snap_nodes.append(node)
        snap_distances.append(distance)
        cell_ids.append(era5_cell_id(point.y, point.x, config["era5_grid"], boundary))
    villages["snap_node"] = snap_nodes
    villages["snap_distance_m"] = snap_distances
    villages["era5_cell_id"] = cell_ids
    denominator = len(villages) or 1
    snapped = villages["snap_node"].notna()
    summary = {
        "population_source": source_impl.name,
        "village_count": len(villages),
        "population_missing": int(villages["population"].isna().sum()),
        "population_share": float(villages["population"].notna().sum() / denominator),
        "snap_share": float(snapped.sum() / denominator),
        "largest_component_share": float(villages.loc[snapped, "snap_node"].isin(component).sum() / max(1, int(snapped.sum()))),
    }
    return villages, summary


def resolve_depots(config: dict[str, Any], places: list[dict[str, Any]], graph: Any,
                   geo_config: dict[str, Any]) -> list[dict[str, Any]]:
    """Resolve configured district towns from exact OSM place nodes and snap to roads."""
    nodes = {node: (attrs["y"], attrs["x"]) for node, attrs in graph.nodes(data=True)}
    output = []
    for depot in config["towns"]:
        matches = [place for place in places if _normal_name(place.get("name")) == _normal_name(depot["osm_name"])]
        if not matches:
            raise ValueError(f"OSM place node not found for depot {depot['district']}")
        if len(matches) != 1:
            raise ValueError(f"ambiguous OSM place nodes for depot {depot['district']}: {len(matches)}")
        place = matches[0]
        node, distance = snap_nearest_node(
            place["lat"], place["lon"], nodes,
            float(geo_config["population"]["snap_distance_m"]),
            float(geo_config["population"]["earth_radius_m"]),
        )
        if node is None:
            limit_km = float(geo_config["population"]["snap_distance_m"]) / 1000
            raise ValueError(f"depot {depot['district']} has no graph node within {limit_km:g} km")
        output.append({"district": depot["district"], "osm_name": depot["osm_name"],
                       "name": place["name"], "lat": place["lat"], "lon": place["lon"],
                       "osm_node_id": place["osm_id"], "node_id": node, "snap_distance_m": distance})
    return output


def _normal_name(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()


def _require_columns(table: Any, columns: list[str]) -> None:
    missing = [column for column in columns if column not in table.columns]
    if missing:
        raise ValueError(f"configured source columns missing: {missing}")


def _unique_population_lookup(table: Any, code: str, population: str,
                              code_width: int | None = None) -> dict[str, int | None]:
    import pandas as pd

    rows = table[[code, population]].dropna(subset=[code]).copy()
    rows[code] = rows[code].map(lambda value: _normal_code(value, code_width))
    rows[population] = pd.to_numeric(
        rows[population].astype("string").str.replace(",", "", regex=False), errors="coerce"
    )
    duplicates = rows[code].duplicated(keep=False)
    if duplicates.any():
        repeated = rows.loc[duplicates].groupby(code, dropna=False)[population].nunique(dropna=True)
        if (repeated > 1).any():
            raise ValueError("population table has conflicting rows for a village census code")
        rows = rows.sort_values(population, na_position="last").drop_duplicates(code)
    return {
        str(village_code): (None if _is_missing(value) else int(value))
        for village_code, value in zip(rows[code], rows[population])
    }


def _is_missing(value: Any) -> bool:
    import pandas as pd

    return bool(pd.isna(value))


def _normal_code(value: Any, width: int | None) -> str:
    import pandas as pd

    if bool(pd.isna(value)):
        return ""
    code = str(value).strip().removesuffix(".0")
    return code.zfill(width) if width is not None else code
