"""Precompute manifest-registered PR-11 replay routes from verified real inputs.

Run from the repository root in Colab after the major graph has been built.
Each issue date and route checkpoints on Drive; the final JSON is copied locally
for PR-13 and added to data/MANIFEST.json through the arrakis CLI.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import geopandas as gpd
import lightgbm as lgb
import numpy as np
import pandas as pd
import yaml

from arrakis.harm.diurnal import monthly_diurnal_range
from arrakis.ingest.era5 import load_era5
from arrakis.integrity.manifest import (load_verified, read_manifest, sha256_file,
                                        write_manifest)
from arrakis.models.pipeline import prepare
from arrakis.models.splits import load_splits
from arrakis.routing.ablation import (calibration_residual_maps, scenario_rate_cube,
                                      select_pairs)
from arrakis.routing.graph import load_graph
from arrakis.routing.plan import plan
from arrakis.routing.td_dijkstra import tail_rate


def _rates(issue: date, root: Path, ds: object, normal: object, anomaly: object,
           ranges: object, forecast: dict, scales: dict, maps: dict,
           split: dict, conformal: dict, router: dict, harm: dict, era5: dict) -> np.ndarray:
    path = root / f"pr11/rates_{issue.isoformat()}.npy"
    manifest = root / f"pr11/rates_{issue.isoformat()}_manifest.json"
    if path.exists() and not manifest.exists():
        path.unlink() # Interrupted, unverified output; recompute.
    if manifest.exists() and not path.exists():
        raise ValueError(f"rate manifest exists without its data file: {path}")
    # The earlier benchmark is valid only for its recorded issue date.
    if issue.isoformat() == "2026-05-24" and not path.exists():
        old = root / "pr11/benchmark_rates.npy"
        old_manifest = root / "pr11/benchmark_rates_manifest.json"
        if old.exists() and old_manifest.exists() and read_manifest(old_manifest)["entries"][0]["period"] == issue.isoformat():
            rates = np.load(load_verified(old, old_manifest), allow_pickle=False)
        else:
            rates = scenario_rate_cube(issue, ds, normal, anomaly, ranges, forecast, scales,
                                       maps, split, conformal, router, harm)
    elif path.exists() and manifest.exists():
        rates = np.load(load_verified(path, manifest), allow_pickle=False)
    else:
        rates = scenario_rate_cube(issue, ds, normal, anomaly, ranges, forecast, scales,
                                   maps, split, conformal, router, harm)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        np.save(path, rates)
        write_manifest({"entries": [{"path": f"arrakis/pr11/{path.name}",
            "sha256": sha256_file(path), "source_url": era5["earth_engine"]["daily_source_url"],
            "licence": "Copernicus Licence", "retrieved_utc":
            pd.Timestamp.utcnow().isoformat().replace("+00:00", "Z"),
            "area": str(era5["study_box"]), "period": issue.isoformat()}]}, manifest)
    return rates


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--drive-root", type=Path,
                        default=Path("/content/drive/MyDrive/arrakis"))
    args = parser.parse_args()
    root = args.drive_root
    router = yaml.safe_load(Path("config/router.yaml").read_text())
    era5 = yaml.safe_load(Path("config/era5.yaml").read_text())
    harm = yaml.safe_load(Path("config/harm.yaml").read_text())
    conformal = yaml.safe_load(Path("config/conformal.yaml").read_text())
    water = yaml.safe_load(Path("config/water.yaml").read_text())
    depots = yaml.safe_load(Path("config/depots.yaml").read_text())["towns"]
    split = load_splits()
    graph = load_graph(root / "pr11/roads_graph_major.npz", era5["grid"],
                       era5["study_box"], root / "pr11/roads_graph_major_manifest.json")
    villages = gpd.read_parquet(load_verified("data/processed/villages.parquet"))
    population = pd.read_parquet(load_verified("handoff/village_population_worldpop.parquet"))
    if population.village_id.astype(str).duplicated().any():
        raise ValueError("duplicate verified WorldPop village IDs")
    ranked = population.set_index(population.village_id.astype(str)).population_worldpop
    villages = villages.copy()
    villages["need_litres"] = villages.OBJECTID.astype(str).map(ranked) * (
        water["litres_per_person_day"] * water["unmet_share_default"])
    if villages.need_litres.notna().sum() < 10:
        raise ValueError("fewer than 10 villages have verified modelled population")
    top = villages.sort_values(["need_litres", "OBJECTID"], ascending=[False, True]).head(10)
    loose = {**router, "minimum_pair_km": -1.0, "maximum_pair_km": float("inf")}
    pairs, counts = select_pairs(top, graph, depots, loose, sample=False)
    if len(pairs) != 40:
        raise ValueError(f"only {len(pairs)}/40 top-need depot-village pairs connect; {counts}")
    ds = load_era5(root / "pr04/era5_daily.zarr").load()
    normal, anomaly, _, _ = prepare(ds)
    ranges = monthly_diurnal_range(ds, harm["range_base_years"])
    forecast = {lead: lgb.Booster(model_file=str(load_verified(
        root / f"pr08/models/lead_{lead}.txt"))) for lead in router["scenario_leads"]}
    scales = {lead: lgb.Booster(model_file=str(load_verified(
        root / f"pr09/scale_models/lead_{lead}.txt"))) for lead in router["scenario_leads"]}
    _, maps = calibration_residual_maps(ds, anomaly, forecast, scales, split, conformal,
                                         (era5["grid"]["n_lat"], era5["grid"]["n_lon"]))
    checkpoint = root / "pr11/routes_cache/checkpoints"
    checkpoint.mkdir(parents=True, exist_ok=True)
    revision = hashlib.sha256("|".join(sha256_file(path) for path in (
        Path("config/router.yaml"), Path("config/water.yaml"),
        Path("config/era5.yaml"), Path("config/harm.yaml"),
        Path("engine/arrakis/routing/ablation.py"),
        Path("engine/arrakis/routing/plan.py"),
        Path("engine/arrakis/routing/candidates.py"),
        Path("engine/arrakis/routing/td_dijkstra.py"),
        Path("handoff/village_population_worldpop.parquet"),
        root / "pr11/roads_graph_major.npz",
        *(root / f"pr08/models/lead_{lead}.txt" for lead in router["scenario_leads"]),
        *(root / f"pr09/scale_models/lead_{lead}.txt" for lead in router["scenario_leads"]))
        ).encode()).hexdigest()
    entries = []
    for offset in range(10):
        issue = date(2026, 5, 20) + timedelta(days=offset)
        rates = _rates(issue, root, ds, normal, anomaly, ranges, forecast, scales, maps,
                       split, conformal, router, harm, era5)
        risk_tail = tail_rate(rates, router["edge_tail_fraction"])
        for pair in pairs:
            path = checkpoint / f"{issue}_{pair['depot']}_{pair['village_id']}.json"
            patch = checkpoint / f"{path.stem}_manifest.json"
            if path.exists() and patch.exists():
                entry = json.loads(load_verified(path, patch).read_text())
                if entry.get("algorithm_sha256") != revision:
                    raise ValueError(f"stale route checkpoint {path}; routing inputs changed")
            else:
                started = time.perf_counter()
                choice = plan(graph, pair["origin"], pair["destination"], rates, router,
                              risk_tail=risk_tail)
                best = choice["timing_and_path"]
                small = choice["graph"]
                entry = {"issue_date": issue.isoformat(), "depot": pair["depot"],
                         "village_id": pair["village_id"],
                         "algorithm_sha256": revision,
                         "need_litres": float(top.loc[top.OBJECTID.astype(str) == pair["village_id"],
                                                   "need_litres"].iloc[0]),
                         "departure_hour": best["departure_hour"],
                         "arrival_hour": best["arrival_hour"] + pair["last_mile_hours"],
                         "road_hours": best["road_hours"],
                         "depot_last_mile_km": pair["depot_last_mile_km"],
                         "village_last_mile_km": pair["village_last_mile_km"],
                         "last_mile_hours": pair["last_mile_hours"],
                         "cvar_road_harm": best["cvar_harm"],
                         "osm_node_path": [int(small.node_id[small.source[edge]])
                                           for edge in best["route"]] +
                                          ([int(small.node_id[small.target[best["route"][-1]]])]
                                           if best["route"] else
                                           [int(small.node_id[choice["corridor_origin"]])]),
                         "plan_seconds": time.perf_counter() - started}
                path.write_text(json.dumps(entry, allow_nan=False) + chr(10))
                write_manifest({"entries": [{"path": f"arrakis/pr11/routes_cache/checkpoints/{path.name}",
                    "sha256": sha256_file(path), "source_url":
                    era5["earth_engine"]["daily_source_url"], "licence": "Copernicus Licence",
                    "retrieved_utc": pd.Timestamp.utcnow().isoformat().replace("+00:00", "Z"),
                    "area": str(era5["study_box"]), "period": issue.isoformat()}]}, patch)
                print(issue, pair["depot"], pair["village_id"],
                      f"{entry['plan_seconds']:.2f}s", flush=True)
                if entry["plan_seconds"] > router["plan_target_seconds"]:
                    raise RuntimeError(f"precompute plan took {entry['plan_seconds']:.2f}s; "
                                       "checkpoint saved, stopping")
            if entry["plan_seconds"] > router["plan_target_seconds"]:
                raise RuntimeError(f"cached plan took {entry['plan_seconds']:.2f}s; stopping")
            entries.append(entry)
    output = Path("data/processed/replay/routes/routes.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    if not output.exists():
        output.write_text(json.dumps({"format": "arrakis.routes.v1",
                                      "need_basis": "verified WorldPop population times configured daily litres",
                                      "entries": entries},
                                     indent=2, allow_nan=False) + chr(10))
        subprocess.run([sys.executable, "-m", "arrakis.cli", "manifest", "add", str(output),
                        "--source-url", era5["earth_engine"]["daily_source_url"],
                        "--licence", "Copernicus Licence", "--area", str(era5["study_box"]),
                        "--period", "2026-05-20/2026-05-29"], check=True)
    else:
        existing = json.loads(load_verified(output).read_text())
        if existing.get("entries") != entries:
            raise ValueError("existing verified routes cache differs from current inputs")
    destination = root / "pr11/routes_cache/routes.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(output, destination)
    shutil.copy2("data/MANIFEST.json", destination.parent / "MANIFEST.json")
    print(f"Precomputed {len(entries)} routes; API cache: {output}")


if __name__ == "__main__":
    main()
