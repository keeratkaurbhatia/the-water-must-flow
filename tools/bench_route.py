"""Time one real two-pass search and one 12-departure route plan."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import yaml

from arrakis.integrity.manifest import load_verified
from arrakis.routing.graph import corridor, load_graph
from arrakis.routing.plan import plan
from arrakis.routing.td_dijkstra import shortest, tail_rate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rates", type=Path, required=True)
    parser.add_argument("--rates-manifest", type=Path, required=True)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--graph-manifest", type=Path, required=True)
    parser.add_argument("--origin", type=int, required=True, help="Dense major-graph node index")
    parser.add_argument("--destination", type=int, required=True, help="Dense major-graph node index")
    args = parser.parse_args()
    era5 = yaml.safe_load(Path("config/era5.yaml").read_text())
    cfg = yaml.safe_load(Path("config/router.yaml").read_text())
    graph = load_graph(args.graph, era5["grid"], era5["study_box"], args.graph_manifest)
    rates = np.load(load_verified(args.rates, args.rates_manifest), allow_pickle=False)
    small, origin, destination = corridor(graph, args.origin, args.destination,
                                          cfg["corridor_stretch"], cfg["corridor_padding_km"],
                                          cfg["km_per_degree"])
    tail = tail_rate(rates, cfg["edge_tail_fraction"])
    started = time.perf_counter()
    found = shortest(small, origin, destination, 0, tail,
                     cfg["max_road_hours"], cfg["tie_time_weight"])
    search_seconds = time.perf_counter() - started
    if found is None:
        raise ValueError("no route in the configured corridor")
    started = time.perf_counter()
    answer = plan(graph, args.origin, args.destination, rates, cfg)
    plan_seconds = time.perf_counter() - started
    print(f"corridor nodes/edges: {len(small.node_id)} / {len(small.source)}")
    print(f"one two-pass search: {search_seconds:.3f} s; target < {cfg['search_target_seconds']} s")
    print(f"full 12 x 5 plan: {plan_seconds:.3f} s; target < {cfg['plan_target_seconds']} s")
    print(f"unique candidates per departure, minimum: {answer['candidate_count_used']}")
    print(json.dumps({"search_seconds": search_seconds, "plan_seconds": plan_seconds,
                      "corridor_nodes": len(small.node_id),
                      "corridor_edges": len(small.source)}))


if __name__ == "__main__":
    main()
