"""Evaluate real replay dispatches; run with the project venv from the repo root."""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import date, datetime, timezone
from pathlib import Path

import lightgbm as lgb
import numpy as np
import pandas as pd
import yaml

from arrakis.dispatch.assign import assign, plan_json, preferred_trip
from arrakis.dispatch.need import issue_heat_probability, village_needs
from arrakis.dispatch.report import interpretation
from arrakis.ingest.era5 import load_era5
from arrakis.integrity.manifest import add_entry, load_verified, read_manifest, sha256_file, verify, write_manifest
from arrakis.models.pipeline import prepare
from arrakis.models.splits import load_splits
from arrakis.routing.ablation import calibration_residual_maps, realised_rates
from arrakis.routing.cvar import cvar, route_harms
from arrakis.routing.graph import corridor, load_graph
from arrakis.routing.td_dijkstra import static_route


def _baseline(cache: dict, graph: object, rates: np.ndarray, actual: np.ndarray,
              router: dict) -> dict:
    """Add a genuine fastest-path/fastest-hour comparator to each cached trip."""
    index = {int(node): i for i, node in enumerate(graph.node_id)}
    enriched = []
    for entry in cache["entries"]:
        path = entry["osm_node_path"]
        original_edges = []
        for source_id, target_id in zip(path, path[1:]):
            source, target = index[source_id], index[target_id]
            candidates = [edge for edge in range(int(graph.offsets[source]),
                                                 int(graph.offsets[source + 1]))
                          if graph.target[edge] == target]
            if not candidates:
                raise ValueError("cached path edge missing from verified graph")
            original_edges.append(min(candidates, key=lambda edge: graph.hours[edge]))
        original_observed, _ = route_harms(graph, original_edges,
                                          int(entry["departure_hour"]), actual)
        small, origin, destination = corridor(graph, index[path[0]], index[path[-1]],
                                               router["corridor_stretch"], router["corridor_padding_km"],
                                               router["km_per_degree"])
        edges = static_route(small, origin, destination, small.hours)
        if edges is None:
            raise ValueError("cached trip has no fastest path in verified graph")
        duration = float(small.hours[edges].sum())
        best = None
        for hour in range(0, router["departure_hours"], router["departure_step_hours"]):
            harms, _ = route_harms(small, edges, hour, rates)
            candidate = (hour + duration, hour, cvar(harms, router["alpha"]))
            if best is None or candidate[:2] < best[:2]:
                best = candidate
        if best is None:
            raise ValueError("no fastest-hour candidate")
        observed, _ = route_harms(small, edges, best[1], actual)
        copy = dict(entry)
        copy["realised_harm"] = float(original_observed[0])
        copy["fastest_hour"] = {"departure_hour": best[1], "road_hours": duration,
                                "cvar_road_harm": best[2], "realised_harm": float(observed[0])}
        enriched.append(copy)
    return {**cache, "entries": enriched}


def _observed_assignment_harm(assignments: list[dict], entries: list[dict],
                              baseline: bool) -> float:
    by_trip = {(e["depot"], e["village_id"]): e for e in entries}
    total = 0.0
    for assignment in assignments:
        trip = by_trip[(assignment["depot"], assignment["village"])]
        fastest_selected = baseline or preferred_trip(trip)[1]
        total += float(trip["fastest_hour"]["realised_harm"] if fastest_selected
                       else trip["realised_harm"])
    return total


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--drive-root", type=Path, required=True)
    parser.add_argument("--run-id", default="heat_need_tie_v3")
    args = parser.parse_args()
    root = args.drive_root
    run_root = root / f"pr12_{args.run_id}"
    fleet = yaml.safe_load(Path("config/fleet.yaml").read_text())
    water = yaml.safe_load(Path("config/water.yaml").read_text())
    router = yaml.safe_load(Path("config/router.yaml").read_text())
    era5 = yaml.safe_load(Path("config/era5.yaml").read_text())
    conformal = yaml.safe_load(Path("config/conformal.yaml").read_text())
    harm = yaml.safe_load(Path("config/harm.yaml").read_text())
    depots = [town["district"] for town in yaml.safe_load(Path("config/depots.yaml").read_text())["towns"]]
    cache_file = Path("data/processed/replay/routes/routes.json")
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    if not cache_file.exists():
        shutil.copy2(root / "pr11/routes_cache/routes.json", cache_file)
    cache = json.loads(load_verified(cache_file,
                                   "handoff/pr11/routes_cache_manifest_patch.json").read_text())
    if cache.get("format") != "arrakis.routes.v1":
        raise ValueError("unsupported PR-11 route cache")
    graph = load_graph(root / "pr11/roads_graph_major.npz", era5["grid"],
                       era5["study_box"], root / "pr11/roads_graph_major_manifest.json")
    ds = load_era5(root / "pr04/era5_daily.zarr").load()
    normal, anomaly, _, _ = prepare(ds)
    population = pd.read_parquet(load_verified("handoff/village_population_worldpop.parquet"))
    villages = pd.read_parquet(load_verified("data/processed/villages.parquet")).copy()
    villages["village_id"] = villages.OBJECTID.astype(str)
    villages["cell_id"] = villages.era5_cell_id.astype(int)
    villages["population_worldpop"] = villages.village_id.map(
        population.set_index(population.village_id.astype(str)).population_worldpop)
    split = load_splits()
    forecast = {lead: lgb.Booster(model_file=str(load_verified(root / f"pr08/models/lead_{lead}.txt")))
                for lead in (1, 2, 3)}
    scales = {lead: lgb.Booster(model_file=str(load_verified(root / f"pr09/scale_models/lead_{lead}.txt")))
              for lead in (1, 2, 3)}
    _, maps = calibration_residual_maps(ds, anomaly, forecast, scales, split, conformal,
                                         (era5["grid"]["n_lat"], era5["grid"]["n_lon"]))
    output = Path("reports")
    output.mkdir(exist_ok=True)
    rows = []
    for day in fleet["replay_dates"]:
        issue = date.fromisoformat(str(day))
        checkpoint = run_root / "checkpoints" / f"{issue}.json"
        checkpoint_manifest = checkpoint.with_suffix(".manifest.json")
        plan_manifest = run_root / "plans" / f"{issue}.manifest.json"
        if checkpoint.exists() and checkpoint_manifest.exists():
            rows.extend(json.loads(load_verified(checkpoint, checkpoint_manifest).read_text())["rows"])
            for plan_file in sorted((run_root / "plans").glob(f"{issue}_*.json")):
                load_verified(plan_file, plan_manifest)
            print(f"Skipped verified {issue}", flush=True)
            continue
        rates_file = root / f"pr11/rates_{issue}.npy"
        rates = np.load(load_verified(rates_file, root / f"pr11/rates_{issue}_manifest.json"), allow_pickle=False)
        actual = realised_rates(root / "pr04/era5_hourly_2026-05-01_2026-06-30.nc",
                                issue, harm, (50, 50), rates.shape[1])
        probability = issue_heat_probability(issue, ds, normal, anomaly, forecast, scales,
                                             maps, split, conformal)
        need = village_needs(villages, probability, water)
        known_by_village = need.set_index("village_id").population_known.to_dict()
        day_cache = _baseline({**cache, "entries": [e for e in cache["entries"]
                                                 if e["issue_date"] == str(issue)]}, graph, rates, actual, router)
        cached_ids = {e["village_id"] for e in day_cache["entries"]}
        cached_need = need[need.village_id.isin(cached_ids)]
        if cached_need.empty:
            raise ValueError(f"no cached villages for {issue}")
        positive_need_candidates = int((cached_need.need_score > 0).sum())
        max_cached_heat_probability = float(cached_need.p_any_heatwave.max())
        day_rows = []
        for size in fleet["fleet_sizes_per_depot"]:
            for name, baseline in (("planner", False), ("nearest_fastest", True)):
                result = assign(need, day_cache, str(issue), depots, size, water, fleet,
                                baseline=baseline)
                path = run_root / "plans" / f"{issue}_{name}_{size}.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                payload = plan_json(result)
                if path.exists() and path.read_bytes() != payload:
                    raise ValueError(f"existing plan changed: {path}")
                path.write_bytes(payload)
                day_rows.append({"issue_date": str(issue), "fleet_per_depot": size,
                             "variant": name, "person_days": result["totals"]["person_days"],
                             "heat_weighted_person_days": result["totals"]["heat_weighted_person_days"],
                             "cvar_harm": result["totals"]["cvar_harm"],
                             "person_days_per_cvar": (result["totals"]["person_days"] /
                                 result["totals"]["cvar_harm"] if result["totals"]["cvar_harm"] > 0
                                 else None),
                             "realised_harm": _observed_assignment_harm(
                                 result["assignments"], day_cache["entries"], baseline),
                             "population_unknown_assignments": result["totals"][
                                 "population_unknown_assignments"],
                             "positive_need_candidates": positive_need_candidates,
                             "max_cached_heat_probability": max_cached_heat_probability,
                             "assignment_population_known": [
                                 {"village": a["village"], "population_known": bool(known_by_village[a["village"]])}
                                 for a in result["assignments"]]})
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        write_manifest({"entries": [{"path": f"{run_root.name}/plans/{path.name}",
                        "sha256": sha256_file(path),
                        "source_url": era5["earth_engine"]["daily_source_url"],
                        "licence": "Copernicus Licence", "retrieved_utc": stamp,
                        "area": str(era5["study_box"]), "period": str(issue)}
                       for path in sorted((run_root / "plans").glob(f"{issue}_*.json"))]},
                       plan_manifest)
        checkpoint.write_text(json.dumps({"rows": day_rows}, allow_nan=False) + "\n")
        write_manifest({"entries": [{"path": f"{run_root.name}/checkpoints/{checkpoint.name}",
                       "sha256": sha256_file(checkpoint),
                       "source_url": era5["earth_engine"]["daily_source_url"],
                       "licence": "Copernicus Licence", "retrieved_utc": stamp,
                       "area": str(era5["study_box"]), "period": str(issue)}]}, checkpoint_manifest)
        rows.extend(day_rows)
        print(f"Evaluated {issue}", flush=True)
    summary = {"rows": rows, "fleet_sizes_per_depot": fleet["fleet_sizes_per_depot"],
               "run_id": args.run_id,
               "issue_days": len(fleet["replay_dates"]),
               "note": "Scenario CVaR is a planning score, not an observed health outcome."}
    summary_path = output / f"pr12_{args.run_id}_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n")
    table = pd.DataFrame(rows).groupby(["fleet_per_depot", "variant"])[
        ["person_days", "heat_weighted_person_days", "cvar_harm",
         "person_days_per_cvar", "realised_harm"]].median().reset_index()
    report = ["# PR-12 dispatch evaluation", "", summary["note"],
              "PR-09 intervals undercovered in 2025 (80.74% for nominal 90%); scenario tails are exploratory.",
              "Lead-wise scenario maps preserve spatial correlation but do not calibrate correlation across days.",
              "Person-days per CVaR is undefined when CVaR is zero; those rows are excluded from that median.",
              "Heat-weighted person-days are delivered person-days times forecast heat-wave probability; this is a planning measure, not observed benefit.",
              "The PR-11 cache covers ten globally ranked villages; the analysis does not represent all villages.", "",
              "| Fleet per depot | Variant | Median person-days | Median heat-weighted person-days | Median CVaR harm | Median person-days per CVaR | Median realised harm |",
              "|---:|---|---:|---:|---:|---:|---:|"]
    for item in table.itertuples():
        ratio = "n/a" if pd.isna(item.person_days_per_cvar) else f"{item.person_days_per_cvar:.3f}"
        report.append(f"| {item.fleet_per_depot} | {item.variant} | {item.person_days:.3f} | "
                      f"{item.heat_weighted_person_days:.3f} | "
                      f"{item.cvar_harm:.3f} | {ratio} | {item.realised_harm:.3f} |")
    report_path = output / f"dispatch_eval_{args.run_id}.md"
    report_path.write_text("\n".join(report) + "\n")
    interpretation_path = output / f"dispatch_eval_{args.run_id}_interpretation.md"
    interpretation_path.write_text(interpretation(summary), encoding="utf-8", newline="\n")
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    existing = {entry["path"] for entry in read_manifest().get("entries", [])}
    for path in (summary_path, report_path, interpretation_path):
        if path.as_posix() in existing:
            verify(path)
        else:
            add_entry(path, era5["earth_engine"]["daily_source_url"],
                      "Copernicus Licence", stamp, str(era5["study_box"]),
                      "2026-05-20/2026-05-29")
    write_manifest({"entries": [{"path": f"reports/{path.name}", "sha256": sha256_file(path),
                   "source_url": era5["earth_engine"]["daily_source_url"],
                   "licence": "Copernicus Licence", "retrieved_utc": stamp,
                   "area": str(era5["study_box"]), "period": "2026-05-20/2026-05-29"}
                  for path in (summary_path, report_path, interpretation_path)]},
                   run_root / "report_manifest_patch.json")


if __name__ == "__main__":
    main()
