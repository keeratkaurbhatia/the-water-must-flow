"""Verified OSM routing arrays and a precomputed north-first ERA5 cell per edge."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from arrakis.geo.villages import era5_cell_id
from arrakis.integrity.manifest import (load_verified, sha256_file,
                                        write_manifest)


@dataclass
class RoadGraph:
    node_id: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    source: np.ndarray
    target: np.ndarray
    length_m: np.ndarray
    speed_kmh: np.ndarray
    hours: np.ndarray
    cell: np.ndarray
    offsets: np.ndarray
    highway: np.ndarray | None = None

    def index_of(self, osm_node: int) -> int:
        match = np.flatnonzero(self.node_id == osm_node)
        if len(match) != 1:
            raise ValueError(f"road node {osm_node} is absent")
        return int(match[0])

    def nearest(self, lat: float, lon: float) -> int:
        from scipy.spatial import cKDTree

        scale = np.cos(np.deg2rad(lat))
        xy = np.column_stack((self.lon * scale, self.lat))
        _, index = cKDTree(xy).query([lon * scale, lat])
        return int(index)


def from_arrays(arrays: Any, grid: dict[str, Any], box: dict[str, float]) -> RoadGraph:
    node_id = np.asarray(arrays["node_id"], dtype=np.int64)
    lat = np.asarray(arrays["node_lat"], dtype=float)
    lon = np.asarray(arrays["node_lon"], dtype=float)
    order = np.argsort(node_id)
    sorted_ids = node_id[order]
    source_id = np.asarray(arrays["from"], dtype=np.int64)
    target_id = np.asarray(arrays["to"], dtype=np.int64)
    src = np.searchsorted(sorted_ids, source_id)
    dst = np.searchsorted(sorted_ids, target_id)
    if (np.any(src >= len(node_id)) or np.any(dst >= len(node_id)) or
            not np.array_equal(sorted_ids[src], source_id) or
            not np.array_equal(sorted_ids[dst], target_id)):
        raise ValueError("road edge names an absent node")
    src, dst = order[src], order[dst]
    length = np.asarray(arrays["length_m"], dtype=float)
    speed = np.asarray(arrays["speed_kmh"], dtype=float)
    hours = np.asarray(arrays["travel_time_s"], dtype=float) / 3600
    highway = np.asarray(arrays["highway"], dtype="U32") if "highway" in arrays else None
    if np.any(length <= 0) or np.any(speed <= 0) or np.any(hours <= 0):
        raise ValueError("roads require positive length, speed, and travel time")
    mid_lat, mid_lon = (lat[src] + lat[dst]) / 2, (lon[src] + lon[dst]) / 2
    cells = np.fromiter((era5_cell_id(float(a), float(b), grid, box)
                         for a, b in zip(mid_lat, mid_lon, strict=True)), int, len(src))
    edge_order = np.argsort(src, kind="stable")
    src, dst, length, speed, hours, cells = (value[edge_order] for value in
                                             (src, dst, length, speed, hours, cells))
    if highway is not None:
        highway = highway[edge_order]
    offsets = np.concatenate(([0], np.cumsum(np.bincount(src, minlength=len(node_id)))))
    return RoadGraph(node_id, lat, lon, src, dst, length, speed, hours, cells, offsets, highway)


def load_graph(path: str | Path, grid: dict[str, Any], box: dict[str, float],
               manifest_path: str | Path = "data/MANIFEST.json") -> RoadGraph:
    with np.load(load_verified(path, manifest_path), allow_pickle=False) as arrays:
        return from_arrays(arrays, grid, box)


def reduce_classes(graph: RoadGraph, allowed: list[str]) -> RoadGraph:
    """Keep configured real OSM classes and remove isolated nodes."""
    if graph.highway is None:
        raise ValueError("graph has no highway field; rebuild it from the verified OSM PBF")
    edges = np.isin(graph.highway, allowed)
    if not edges.any():
        raise ValueError("no road edges have the configured major highway classes")
    active = np.unique(np.concatenate((graph.source[edges], graph.target[edges])))
    inverse = np.full(len(graph.node_id), -1, dtype=np.int64)
    inverse[active] = np.arange(len(active))
    source, target = inverse[graph.source[edges]], inverse[graph.target[edges]]
    offsets = np.concatenate(([0], np.cumsum(np.bincount(source, minlength=len(active)))))
    return RoadGraph(graph.node_id[active], graph.lat[active], graph.lon[active],
                     source, target, graph.length_m[edges], graph.speed_kmh[edges],
                     graph.hours[edges], graph.cell[edges], offsets, graph.highway[edges])


def ensure_major_graph(pbf: Path, target: Path, manifest: Path, geo: dict,
                       router: dict, speeds: dict, grid: dict, box: dict) -> RoadGraph:
    """Build once from the verified PBF; never guess classes from the old NPZ speeds."""
    if target.exists() and not manifest.exists():
        # Interrupted output is unverified; regenerate from the verified PBF.
        target.unlink()
    if manifest.exists() and not target.exists():
        raise ValueError("major graph manifest exists without its data file")
    if target.exists():
        return load_graph(target, grid, box, manifest)
    from arrakis.geo.roads import load_osm_roads, save_graph_arrays

    selected_geo = {**geo, "osm": {**geo["osm"],
                    "kept_highway_classes": router["allowed_highway_classes"]}}
    network = load_osm_roads(pbf, selected_geo, speeds)
    target.parent.mkdir(parents=True, exist_ok=True)
    save_graph_arrays(network, target)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    write_manifest({"entries": [{"path": "arrakis/pr11/roads_graph_major.npz",
        "sha256": sha256_file(target), "source_url": geo["osm"]["source_url"],
        "licence": geo["osm"]["licence"], "retrieved_utc": stamp,
        "area": str(box), "period": "current OSM extract",
        "input_sha256": sha256_file(pbf)}]}, manifest)
    return load_graph(target, grid, box, manifest)


def corridor(graph: RoadGraph, origin: int, destination: int, stretch: float,
             padding_km: float, km_per_degree: float) -> tuple[RoadGraph, int, int]:
    """Restrict to an ellipse with geographic foci at the endpoint nodes."""
    scale = np.cos(np.deg2rad((graph.lat[origin] + graph.lat[destination]) / 2))
    x, y = graph.lon * km_per_degree * scale, graph.lat * km_per_degree
    first = np.hypot(x - x[origin], y - y[origin])
    second = np.hypot(x - x[destination], y - y[destination])
    direct = float(first[destination])
    keep = first + second <= stretch * direct + padding_km
    keep[origin] = keep[destination] = True
    selected = np.flatnonzero(keep)
    inverse = np.full(len(x), -1, dtype=np.int64)
    inverse[selected] = np.arange(len(selected))
    edges = keep[graph.source] & keep[graph.target]
    src, dst = inverse[graph.source[edges]], inverse[graph.target[edges]]
    offsets = np.concatenate(([0], np.cumsum(np.bincount(src, minlength=len(selected)))))
    small = RoadGraph(graph.node_id[selected], graph.lat[selected], graph.lon[selected],
                      src, dst, graph.length_m[edges], graph.speed_kmh[edges],
                      graph.hours[edges], graph.cell[edges], offsets,
                      graph.highway[edges] if graph.highway is not None else None)
    return small, int(inverse[origin]), int(inverse[destination])
