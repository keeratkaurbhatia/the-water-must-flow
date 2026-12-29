from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from arrakis.integrity.manifest import load_verified


def largest_component_nodes(nodes: Iterable[int], edges: Iterable[tuple[int, int]]) -> set[int]:
    """Return the largest weak component of directed edges using an undirected traversal."""
    neighbours: dict[int, set[int]] = defaultdict(set)
    for node in nodes:
        neighbours[node]
    for source, target in edges:
        neighbours[source].add(target)
        neighbours[target].add(source)
    remaining = set(neighbours)
    largest: set[int] = set()
    while remaining:
        root = remaining.pop()
        component = {root}
        queue = deque([root])
        while queue:
            for neighbour in neighbours[queue.popleft()] & remaining:
                remaining.remove(neighbour)
                component.add(neighbour)
                queue.append(neighbour)
        if len(component) > len(largest):
            largest = component
    return largest


def haversine_m(lat_a: float, lon_a: float, lat_b: float, lon_b: float, radius_m: float) -> float:
    """Approximate surface distance in metres using the configured Earth radius."""
    from math import asin, cos, radians, sin, sqrt

    phi_a, phi_b = radians(lat_a), radians(lat_b)
    d_phi, d_lon = phi_b - phi_a, radians(lon_b - lon_a)
    value = sin(d_phi / 2) ** 2 + cos(phi_a) * cos(phi_b) * sin(d_lon / 2) ** 2
    return 2 * radius_m * asin(sqrt(min(1.0, value)))


def snap_nearest_node(
    latitude: float,
    longitude: float,
    nodes: dict[int, tuple[float, float]],
    max_distance_m: float,
    earth_radius_m: float,
) -> tuple[int | None, float | None]:
    """Return the nearest graph node and distance, or nulls beyond the configured limit."""
    nearest: tuple[int | None, float] = (None, float("inf"))
    for node_id, (node_lat, node_lon) in nodes.items():
        distance = haversine_m(latitude, longitude, node_lat, node_lon, earth_radius_m)
        if distance < nearest[1]:
            nearest = node_id, distance
    return (nearest[0], nearest[1]) if nearest[1] <= max_distance_m else (None, None)


class NodeSnapIndex:
    """Projected spatial index for snapping many village centroids without an all-pairs scan."""

    def __init__(self, nodes: dict[int, tuple[float, float]], earth_radius_m: float,
                 projection: str) -> None:
        from pyproj import Transformer
        from scipy.spatial import cKDTree

        self.nodes = nodes
        self.node_ids = list(nodes)
        self.radius = earth_radius_m
        self.transform = Transformer.from_crs("EPSG:4326", projection, always_xy=True)
        xy = [self.transform.transform(nodes[node][1], nodes[node][0]) for node in self.node_ids]
        self.tree = cKDTree(xy)

    def snap(self, latitude: float, longitude: float,
             max_distance_m: float) -> tuple[int | None, float | None]:
        x, y = self.transform.transform(longitude, latitude)
        candidates = self.tree.query_ball_point((x, y), max_distance_m * 1.02)
        distances = [
            (self.node_ids[index], haversine_m(latitude, longitude,
             self.nodes[self.node_ids[index]][0], self.nodes[self.node_ids[index]][1], self.radius))
            for index in candidates
        ]
        if not distances:
            return None, None
        node, distance = min(distances, key=lambda item: item[1])
        return (node, distance) if distance <= max_distance_m else (None, None)


def edge_arrays(graph: Any) -> dict[str, np.ndarray]:
    """Return routing-ready edge and node arrays from a NetworkX directed graph."""
    edges = list(graph.edges(data=True))
    return {
        "node_id": np.asarray(list(graph.nodes), dtype=np.int64),
        "node_lat": np.asarray([graph.nodes[n]["y"] for n in graph.nodes], dtype=np.float64),
        "node_lon": np.asarray([graph.nodes[n]["x"] for n in graph.nodes], dtype=np.float64),
        "from": np.asarray([edge[0] for edge in edges], dtype=np.int64),
        "to": np.asarray([edge[1] for edge in edges], dtype=np.int64),
        "length_m": np.asarray([edge[2]["length_m"] for edge in edges], dtype=np.float64),
        "speed_kmh": np.asarray([edge[2]["speed_kmh"] for edge in edges], dtype=np.float64),
        "travel_time_s": np.asarray([edge[2]["travel_time_s"] for edge in edges], dtype=np.float64),
        "highway": np.asarray([edge[2]["highway"] for edge in edges], dtype="U32"),
    }


def load_osm_roads(path: str | Path, config: dict[str, Any], speeds: dict[str, float]) -> Any:
    """Verify and stream an OSM PBF into a clipped, directed NetworkX graph."""
    import networkx as nx
    import osmium
    from pyproj import Geod
    from shapely.geometry import LineString, box

    source = load_verified(path)
    study = config["study_box"]
    bounds = box(study["west"], study["south"], study["east"], study["north"])
    allowed = set(config["osm"]["kept_highway_classes"])
    graph = nx.DiGraph()
    geod = Geod(ellps=config["osm"]["ellipsoid"])
    synthetic: dict[tuple[float, float], int] = {}

    class Handler(osmium.SimpleHandler):
        def way(self, way: Any) -> None:
            highway = way.tags.get("highway")
            if highway not in allowed:
                return
            coords = [(node.ref, node.lon, node.lat) for node in way.nodes if node.location.valid()]
            if len(coords) < 2:
                return
            speed = float(speeds[highway])
            oneway = way.tags.get("oneway", "").lower()
            if oneway != "-1" and way.tags.get("junction") == "roundabout":
                oneway = "yes"

            for left, right in zip(coords, coords[1:]):
                segment = LineString([(left[1], left[2]), (right[1], right[2])])
                clipped = segment.intersection(bounds)
                if clipped.is_empty:
                    continue
                if clipped.geom_type == "LineString":
                    lines = [clipped]
                elif clipped.geom_type == "MultiLineString":
                    lines = list(clipped.geoms)
                else:
                    continue
                for line in lines:
                    points = list(line.coords)
                    for first, second in zip(points, points[1:]):
                        if first == second:
                            continue
                        u = self._node(first, left, right)
                        v = self._node(second, left, right)
                        _, _, length = geod.inv(first[0], first[1], second[0], second[1])
                        if length <= 0:
                            continue
                        graph.add_node(u, x=first[0], y=first[1])
                        graph.add_node(v, x=second[0], y=second[1])
                        attrs = {"length_m": float(length), "speed_kmh": speed,
                                 "travel_time_s": float(length) / (speed / 3.6), "highway": highway}
                        if oneway == "-1":
                            graph.add_edge(v, u, **attrs)
                        else:
                            graph.add_edge(u, v, **attrs)
                            if oneway not in {"yes", "true", "1"}:
                                graph.add_edge(v, u, **attrs)

        def _node(self, point: tuple[float, float], left: tuple, right: tuple) -> int:
            for ref, lon, lat in (left, right):
                if abs(lon - point[0]) < 1e-8 and abs(lat - point[1]) < 1e-8:
                    return int(ref)
            key = (round(point[0], 7), round(point[1], 7))
            if key not in synthetic:
                synthetic[key] = -(len(synthetic) + 1)
            return synthetic[key]

    Handler().apply_file(str(source), locations=True)
    if not graph:
        raise ValueError("OSM extract contains no configured roads inside the study box")
    return graph


def load_osm_places(path: str | Path, config: dict[str, Any]) -> list[dict[str, Any]]:
    """Read named place nodes with real OSM population tags from a verified PBF."""
    import osmium

    study = config["study_box"]
    output: list[dict[str, Any]] = []

    class Handler(osmium.SimpleHandler):
        def node(self, node: Any) -> None:
            place = node.tags.get("place")
            if place not in {"city", "town", "village", "hamlet"} or not node.location.valid():
                return
            if not (study["west"] <= node.lon <= study["east"] and study["south"] <= node.lat <= study["north"]):
                return
            population = node.tags.get("population")
            try:
                population_value = int(population.replace(",", "")) if population else None
            except ValueError:
                population_value = None
            output.append({"name": node.tags.get("name"), "population": population_value,
                           "lat": node.lat, "lon": node.lon, "osm_id": node.id})

    Handler().apply_file(str(load_verified(path)), locations=True)
    return output


def save_graph_arrays(graph: Any, path: str | Path) -> Path:
    """Persist routing-ready arrays in a compressed, platform-neutral NPZ file."""
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(output, **edge_arrays(graph))
    return output


def load_graph_arrays(path: str | Path) -> Any:
    """Verify and restore a checkpointed directed graph from routing arrays."""
    import networkx as nx

    graph = nx.DiGraph()
    with np.load(load_verified(path), allow_pickle=False) as arrays:
        for node, latitude, longitude in zip(arrays["node_id"], arrays["node_lat"], arrays["node_lon"]):
            graph.add_node(int(node), x=float(longitude), y=float(latitude))
        highway = arrays["highway"] if "highway" in arrays else [None] * len(arrays["from"])
        for source, target, length, speed, duration, road_class in zip(
            arrays["from"], arrays["to"], arrays["length_m"], arrays["speed_kmh"],
            arrays["travel_time_s"], highway, strict=True
        ):
            graph.add_edge(int(source), int(target), length_m=float(length),
                           speed_kmh=float(speed), travel_time_s=float(duration), highway=road_class)
    return graph


def edge_geodataframe(graph: Any) -> Any:
    """Build a WGS84 line layer for maps and small real OSM fixtures."""
    import geopandas as gpd
    from shapely.geometry import LineString

    records = []
    for source, target, attrs in graph.edges(data=True):
        a, b = graph.nodes[source], graph.nodes[target]
        records.append({"from": source, "to": target, **attrs,
                        "geometry": LineString([(a["x"], a["y"]), (b["x"], b["y"])])})
    return gpd.GeoDataFrame(records, geometry="geometry", crs="EPSG:4326")


def write_geo_fixture(graph: Any, villages: Any, destination: str | Path,
                      config: dict[str, Any]) -> Path:
    """Write a 10 km OSM road clip and up to 50 real village centroids to one GeoPackage."""
    from pyproj import Transformer
    from shapely.geometry import box

    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    center_node = max(graph, key=lambda node: graph.degree(node))
    center_lon = graph.nodes[center_node]["x"]
    center_lat = graph.nodes[center_node]["y"]
    local_crs = config["osm"]["fixture_projection"]
    transformer = Transformer.from_crs("EPSG:4326", local_crs, always_xy=True)
    center_x, center_y = transformer.transform(center_lon, center_lat)
    half_side = float(config["osm"]["clip_fixture_km"]) * 500
    clip = box(center_x - half_side, center_y - half_side, center_x + half_side, center_y + half_side)
    roads = edge_geodataframe(graph).to_crs(local_crs)
    roads = roads[roads.intersects(clip)].copy()
    roads.geometry = roads.geometry.intersection(clip)
    if roads.empty or villages.empty:
        raise ValueError("cannot build the real geo fixture without clipped roads and villages")
    roads = roads.to_crs("EPSG:4326")
    sample = villages.head(int(config["osm"]["fixture_village_count"]))
    roads.to_file(output, layer="roads", driver="GPKG")
    sample.to_file(output, layer="villages", driver="GPKG", mode="a")
    return output
