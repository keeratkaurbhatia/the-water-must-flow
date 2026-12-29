"""Plain-command benchmark of one manifest-verified PR-11 route plan."""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import yaml

from arrakis.integrity.manifest import load_verified
from arrakis.routing.graph import load_graph
from arrakis.routing.plan import plan
from arrakis.routing.td_dijkstra import tail_rate, warm_search


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rates", type=Path, required=True)
    parser.add_argument("--rates-manifest", type=Path, required=True)
    parser.add_argument("--origin", type=int, required=True, help="Dense graph index from PR-11 summary")
    parser.add_argument("--destination", type=int, required=True, help="Dense graph index from PR-11 summary")
    args = parser.parse_args()
    era5 = yaml.safe_load(Path("config/era5.yaml").read_text())
    cfg = yaml.safe_load(Path("config/router.yaml").read_text())
    graph = load_graph("data/processed/roads_graph.npz", era5["grid"], era5["study_box"])
    rates = np.load(load_verified(args.rates, args.rates_manifest), allow_pickle=False)
    warm = warm_search(graph, tail_rate(rates, cfg["edge_tail_fraction"]), cfg)
    started = time.perf_counter()
    answer = plan(graph, args.origin, args.destination, rates, cfg)
    elapsed = time.perf_counter() - started
    print(f"compile warm-up: {warm:.3f} s; one warm plan: {elapsed:.3f} s; "
          f"target < {cfg['plan_target_seconds']} s; "
          f"candidates configured {answer['candidate_count_used']}")


if __name__ == "__main__":
    main()
