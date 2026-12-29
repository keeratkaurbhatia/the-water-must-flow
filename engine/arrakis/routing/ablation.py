"""Real-data PR-11 ablation; scenario choice never uses realised 2026 temperatures."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from arrakis.conformal.pipeline import _daily_rows
from arrakis.conformal.scenarios import calibration_maps
from arrakis.features.climatology import _clim_day
from arrakis.harm.diurnal import hourly_temperature, monthly_diurnal_range
from arrakis.harm.rate import hourly_harm_rate
from arrakis.ingest.era5 import load_era5
from arrakis.integrity.manifest import load_verified, read_manifest, sha256_file, write_manifest
from arrakis.models.backtest import issue_features
from arrakis.models.pipeline import prepare
from arrakis.models.splits import issue_dates, years_for
from arrakis.routing.cvar import route_harms
from arrakis.routing.graph import load_graph
from arrakis.routing.plan import plan
from arrakis.routing.td_dijkstra import tail_rate


def calibration_residual_maps(ds: Any, anomaly: Any, forecast: dict[int, Any],
                              scales: dict[int, Any], split: dict, conformal: dict,
                              shape: tuple[int, int]) -> tuple[np.ndarray, dict[int, np.ndarray]]:
    days = issue_dates(ds.time.values, years_for(split, "calibration"), split)
    values: dict[int, list[tuple[str, np.ndarray, np.ndarray]]] = {
        lead: [] for lead in split["leads"]}
    for issue, lead, cells, prediction, spread, actual in _daily_rows(
            ds, anomaly, days, forecast, scales, split, conformal):
        values[lead].append((issue.isoformat(), cells, (actual - prediction) / spread))
    maps = {}
    shared_days = None
    for lead, rows in values.items():
        complete = [(day, cells, score) for day, cells, score in rows if np.isfinite(score).all()]
        if not complete:
            raise ValueError(f"lead {lead}: no complete calibration maps")
        dates, maps[lead] = calibration_maps(
            np.concatenate([np.repeat(day, len(cells)) for day, cells, _ in complete]),
            np.concatenate([cells for _, cells, _ in complete]),
            np.concatenate([score for _, _, score in complete]), shape)
        if shared_days is not None and not np.array_equal(shared_days, dates):
            raise ValueError("calibration day maps differ between leads")
        shared_days = dates
    return shared_days, maps


def scenario_rate_cube(issue: date, ds: Any, normal: Any, anomaly: Any,
                       ranges: Any, forecast: dict[int, Any], scales: dict[int, Any],
                       maps: dict[int, np.ndarray], split: dict, conformal: dict, router: dict,
                       harm: dict) -> np.ndarray:
    from arrakis.conformal.split import scale_features, sigma

    shape = (ds.sizes["latitude"], ds.sizes["longitude"])
    count = router["scenario_count_report"]
    ids = np.arange(shape[0] * shape[1])
    picked = np.random.default_rng(router["seed"] + issue.toordinal()).integers(
        len(maps[1]), size=count)
    x = issue_features(ds, anomaly, issue, split["lookback_days"])
    daily = {}
    for lead in router["scenario_leads"]:
        predicted = np.asarray(forecast[lead].predict(x), dtype=float)
        spread = sigma(scales[lead], scale_features(
            np.repeat(issue.isoformat(), len(ids)), ids, predicted, shape[1]),
            conformal["sigma_floor_c"])
        target = issue + timedelta(days=lead)
        clim_day = int(_clim_day([np.datetime64(target)])[0])
        baseline = normal.sel(clim_day=clim_day).compute().values.reshape(-1)
        daily[lead] = (baseline + predicted)[None, :] + spread[None, :] * maps[lead][picked].reshape(count, -1)
    horizon = 24 * max(router["scenario_leads"])
    cube = np.empty((count, horizon, len(ids)), dtype=np.float32)
    for hour in range(horizon):
        lead = hour // 24 + 1
        target = issue + timedelta(days=lead)
        month_range = ranges.sel(month=target.month).values.reshape(-1)
        local_hour = (hour % 24 + harm["local_utc_offset_hours"]) % 24
        temperature = hourly_temperature(daily[lead], month_range, local_hour)
        cube[:, hour, :] = hourly_harm_rate(temperature, harm)
    return cube


def realised_rates(hourly_path: Path, issue: date, harm: dict, shape: tuple[int, int],
                   horizon: int) -> np.ndarray:
    import xarray as xr

    with xr.open_dataset(load_verified(hourly_path)) as hourly:
        start = np.datetime64(issue + timedelta(days=1), "h")
        wanted = start + np.arange(horizon).astype("timedelta64[h]")
        selected = hourly["temperature_2m"].sel(time=slice(str(wanted[0]), str(wanted[-1]))).load()
        if selected.shape != (horizon, *shape) or not np.array_equal(
                selected.time.values.astype("datetime64[h]"), wanted):
            raise ValueError(f"real hourly observations missing for {issue}")
        if selected.attrs.get("units") not in {"degC", "C", "°C"}:
            raise ValueError("real hourly temperature must be Celsius")
        return hourly_harm_rate(selected.values.reshape(horizon, -1), harm)[None, :, :]


def select_pairs(villages: Any, graph: Any, depots: list[dict],
                 config: dict, sample: bool = True) -> tuple[list[dict], dict[str, int]]:
    """Snap real locations to major roads and sample connected trips."""
    import pandas as pd
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

    if villages.crs is None:
        raise ValueError("village table has no coordinate reference system")
    points = villages.to_crs("EPSG:4326")
    scale = np.cos(np.deg2rad(np.mean(graph.lat)))
    tree = cKDTree(np.column_stack((graph.lon * scale, graph.lat)))
    xy = np.column_stack((points.geometry.x * scale, points.geometry.y))
    _, node_index = tree.query(xy)
    village_last_mile = config["km_per_degree"] * np.hypot(
        (graph.lon[node_index] - points.geometry.x.to_numpy()) * scale,
        graph.lat[node_index] - points.geometry.y.to_numpy())
    adjacency = csr_matrix((np.ones(len(graph.source), dtype=np.int8),
                            (graph.source, graph.target)), shape=(len(graph.node_id),) * 2)
    _, component = connected_components(adjacency, directed=True, connection="strong")
    pool: list[dict] = []
    connected_counts: dict[str, int] = {}
    for depot in depots:
        _, origin = tree.query([float(depot["lon"]) * scale, float(depot["lat"])])
        origin = int(origin)
        depot_km = float(config["km_per_degree"] * np.hypot(
            (graph.lon[origin] - float(depot["lon"])) * scale,
            graph.lat[origin] - float(depot["lat"])))
        connected = component[node_index] == component[origin]
        connected_counts[depot["district"]] = int(connected.sum())
        distance = config["km_per_degree"] * np.hypot(
            (graph.lon[node_index] - graph.lon[origin]) * scale,
            graph.lat[node_index] - graph.lat[origin])
        for index in np.flatnonzero(connected & (distance > config["minimum_pair_km"]) &
                                    (distance <= config["maximum_pair_km"])):
            row = points.iloc[int(index)]
            village_km = float(village_last_mile[index])
            pool.append({"depot": depot["district"], "village_id": str(row.OBJECTID),
                         "origin": origin, "destination": int(node_index[index]),
                         "distance_km": float(distance[index]),
                         "depot_last_mile_km": depot_km,
                         "village_last_mile_km": village_km,
                         "last_mile_hours": (depot_km + village_km) /
                         config["last_mile_speed_kmh"],
                         "population_unknown": bool(pd.isna(row.get("population", np.nan)))})
    if not sample:
        return pool, connected_counts
    if len(pool) < config["minimum_pairs"]:
        raise ValueError("fewer than required real depot-village pairs exceed 100 km")
    rng = np.random.default_rng(config["seed"])
    chosen: list[int] = []
    for depot in depots:
        eligible = [index for index, pair in enumerate(pool)
                    if pair["depot"] == depot["district"]]
        if not eligible:
            raise ValueError(f"no connected >100 km villages for {depot['district']}")
        chosen.append(int(rng.choice(eligible)))
    if len(chosen) > config["minimum_pairs"]:
        raise ValueError("pair budget is smaller than the number of depots")
    remaining = np.setdiff1d(np.arange(len(pool)), chosen)
    chosen.extend(int(index) for index in rng.choice(
        remaining, size=config["minimum_pairs"] - len(chosen), replace=False))
    return [pool[index] for index in chosen], connected_counts


def run_ablation(root: Path, split: dict, router: dict, conformal: dict,
                 era5: dict, harm: dict, depots: list[dict], checkpoint: Path) -> dict:
    """Use real graph, forecasts, hourly observations; checkpoint finished issue days."""
    import lightgbm as lgb
    import pandas as pd

    import geopandas as gpd

    graph = load_graph(root / "pr11/roads_graph_major.npz", era5["grid"],
                       era5["study_box"], root / "pr11/roads_graph_major_manifest.json")
    villages = gpd.read_parquet(load_verified(Path("data/processed/villages.parquet")))
    pairs, connected_counts = select_pairs(villages, graph, depots, router)
    ds = load_era5(root / "pr04/era5_daily.zarr").load()
    normal, anomaly, _, _ = prepare(ds)
    ranges = monthly_diurnal_range(ds, harm["range_base_years"])
    forecast = {lead: lgb.Booster(model_file=str(load_verified(
        root / f"pr08/models/lead_{lead}.txt"))) for lead in router["scenario_leads"]}
    scales = {lead: lgb.Booster(model_file=str(load_verified(
        root / f"pr09/scale_models/lead_{lead}.txt"))) for lead in router["scenario_leads"]}
    _, maps = calibration_residual_maps(ds, anomaly, forecast, scales, split, conformal,
                                         (era5["grid"]["n_lat"], era5["grid"]["n_lon"]))
    available = set(issue_dates(ds.time.values, years_for(split, "replay"), split))
    issue_days = [date.fromisoformat(str(day)) for day in router["ablation_issue_days"]]
    if not set(issue_days) <= available:
        raise ValueError("configured ablation issue date absent from verified ERA5 store")
    print(f"Routing {len(pairs)} pairs across {len(issue_days)} issue days; "
          f"connected villages by depot: {connected_counts}", flush=True)
    output = []
    timings = []
    checkpoint.mkdir(parents=True, exist_ok=True)
    fingerprint = hashlib.sha256("|".join(sha256_file(Path(path)) for path in (
        "config/router.yaml", "engine/arrakis/routing/graph.py",
        "engine/arrakis/routing/td_dijkstra.py", "engine/arrakis/routing/candidates.py",
        "engine/arrakis/routing/cvar.py", "engine/arrakis/routing/plan.py",
        "engine/arrakis/routing/ablation.py", "data/processed/villages.parquet",
        "config/era5.yaml", "config/splits.yaml", "config/conformal.yaml",
        "config/harm.yaml", "config/depots.yaml", root / "pr11/roads_graph_major.npz",
        *(root / f"pr08/models/lead_{lead}.txt" for lead in router["scenario_leads"]),
        *(root / f"pr09/scale_models/lead_{lead}.txt" for lead in router["scenario_leads"])))
        .encode("ascii")).hexdigest()
    for index, issue in enumerate(issue_days):
        path = checkpoint / f"{issue.isoformat()}_{fingerprint[:12]}.json"
        patch = checkpoint / f"{path.stem}_manifest.json"
        if path.exists() and patch.exists():
            saved = json.loads(load_verified(path, patch).read_text())
            if saved.get("routing_fingerprint") != fingerprint:
                raise ValueError(f"{path} was produced by different routing code or config")
            output.extend(saved["rows"])
            timings.extend(saved["timings"])
            continue
        rate_path = checkpoint.parent / f"rates_{issue.isoformat()}.npy"
        rate_manifest = checkpoint.parent / f"rates_{issue.isoformat()}_manifest.json"
        if rate_path.exists() and not rate_manifest.exists():
            rate_path.unlink() # Interrupted, unverified output; recompute.
        if rate_manifest.exists() and not rate_path.exists():
            raise ValueError("rate manifest exists without its data file")
        if rate_path.exists() and rate_manifest.exists():
            rates = np.load(load_verified(rate_path, rate_manifest), allow_pickle=False)
            print(f"Reusing verified scenario rates for {issue}", flush=True)
            if read_manifest(rate_manifest)["entries"][0]["period"] != issue.isoformat():
                raise ValueError("saved benchmark rates belong to a different issue date")
            if rates.shape != (router["scenario_count_report"],
                               24 * max(router["scenario_leads"]),
                               ds.sizes["latitude"] * ds.sizes["longitude"]):
                raise ValueError("saved benchmark rate cube has the wrong shape")
        else:
            rates = scenario_rate_cube(issue, ds, normal, anomaly, ranges, forecast, scales,
                                       maps, split, conformal, router, harm)
        if not rate_path.exists():
            np.save(rate_path, rates)
            write_manifest({"entries": [{"path": f"arrakis/pr11/{rate_path.name}",
                "sha256": sha256_file(rate_path), "source_url":
                era5["earth_engine"]["daily_source_url"], "licence": "Copernicus Licence",
                "retrieved_utc": pd.Timestamp.utcnow().isoformat().replace("+00:00", "Z"),
                "area": str(era5["study_box"]), "period": issue.isoformat()}]}, rate_manifest)
        observed = realised_rates(root / "pr04/era5_hourly_2026-05-01_2026-06-30.nc",
                                  issue, harm, (ds.sizes["latitude"], ds.sizes["longitude"]),
                                  24 * max(router["scenario_leads"]))
        risk_tail = tail_rate(rates, router["edge_tail_fraction"])
        day_rows, day_times = [], []
        for pair_number, pair in enumerate(pairs):
            pair_path = checkpoint / (f"{issue.isoformat()}_{pair['depot']}_"
                                      f"{pair['village_id']}_{fingerprint[:12]}.json")
            pair_patch = checkpoint / f"{pair_path.stem}_manifest.json"
            if pair_path.exists() and pair_patch.exists():
                saved_pair = json.loads(load_verified(pair_path, pair_patch).read_text())
                if saved_pair.get("routing_fingerprint") != fingerprint:
                    raise ValueError(f"{pair_path} was produced by different routing code or config")
                day_rows.append(saved_pair["row"])
                day_times.append(saved_pair["seconds"])
                if saved_pair["seconds"] >= router["plan_target_seconds"]:
                    raise RuntimeError(f"cached plan took {saved_pair['seconds']:.2f} s, "
                                       "exceeding target; do not continue full ablation")
                continue
            started = time.perf_counter()
            decision = plan(graph, pair["origin"], pair["destination"], rates, router,
                            risk_tail=risk_tail)
            seconds = time.perf_counter() - started
            day_times.append(seconds)
            small = decision["graph"]
            variants = {}
            for name in ("fastest_hour", "timing_only", "timing_and_path"):
                option = decision[name]
                actual, _ = route_harms(small, option["route"], option["departure_hour"], observed)
                variants[name] = {"cvar": option["cvar_harm"],
                                  "arrival": option["arrival_hour"] + pair["last_mile_hours"],
                                  "realised_harm": float(actual[0])}
            row = {**pair, "issue_date": issue.isoformat(), "variants": variants,
                   "candidate_count_used": decision["candidate_count_used"],
                   "corridor_nodes": decision["corridor_nodes"],
                   "corridor_edges": decision["corridor_edges"]}
            day_rows.append(row)
            pair_path.write_text(json.dumps({"row": row, "seconds": seconds,
                                             "routing_fingerprint": fingerprint}, indent=2))
            write_manifest({"entries": [{"path": f"arrakis/pr11/checkpoints/{pair_path.name}",
                "sha256": sha256_file(pair_path), "source_url":
                era5["earth_engine"]["daily_source_url"], "licence": "Copernicus Licence",
                "retrieved_utc": pd.Timestamp.utcnow().isoformat().replace("+00:00", "Z"),
                "area": str(era5["study_box"]), "period": issue.isoformat()}]}, pair_patch)
            print(f"Completed pair-day {len(output) + len(day_rows)}/"
                  f"{router['minimum_pairs'] * len(issue_days)}: {seconds:.2f} s", flush=True)
            if seconds >= router["plan_target_seconds"]:
                raise RuntimeError(f"one plan took {seconds:.2f} s, exceeding target; "
                                   "do not continue full ablation")
        path.write_text(json.dumps({"rows": day_rows, "timings": day_times,
                                    "routing_fingerprint": fingerprint}, indent=2))
        write_manifest({"entries": [{"path": f"arrakis/pr11/checkpoints/{path.name}",
            "sha256": sha256_file(path), "source_url": era5["earth_engine"]["daily_source_url"],
            "licence": "Copernicus Licence", "retrieved_utc":
            pd.Timestamp.utcnow().isoformat().replace("+00:00", "Z"),
            "area": str(era5["study_box"]), "period": issue.isoformat()}]}, patch)
        output.extend(day_rows)
        timings.extend(day_times)
    if len(output) != router["minimum_pairs"] * len(issue_days):
        raise ValueError("fewer than required pair-days were evaluated")
    return {"rows": output, "plan_seconds": timings, "pair_count": len(pairs),
            "evaluated_pairs": len(output), "connected_villages_by_depot": connected_counts,
            "heatwave_issue_days": [day.isoformat() for day in issue_days],
            "scenario_count": router["scenario_count_report"],
            "calibration_maps_per_lead": {lead: len(values) for lead, values in maps.items()}}


def summarize(result: dict) -> dict:
    """Real ablation medians and quartiles, with timing-only versus path gain."""
    rows = result["rows"]
    summary = {"pair_count": result["pair_count"], "evaluated_pairs": len(rows),
               "benchmark": result.get("benchmark"),
               "issue_day_count": len(result["heatwave_issue_days"]),
               "heatwave_issue_days": result["heatwave_issue_days"],
               "connected_villages_by_depot": result["connected_villages_by_depot"],
               "corridor_nodes_min_max": [min(row["corridor_nodes"] for row in rows),
                                          max(row["corridor_nodes"] for row in rows)],
               "corridor_edges_min_max": [min(row["corridor_edges"] for row in rows),
                                          max(row["corridor_edges"] for row in rows)],
               "last_mile_km_median": float(np.median([
                   row["depot_last_mile_km"] + row["village_last_mile_km"] for row in rows])),
               "scenario_count": result["scenario_count"],
               "calibration_maps_per_lead": result["calibration_maps_per_lead"],
               "population_unknown_pairs": sum(row["population_unknown"] for row in rows),
               "plan_seconds_median": float(np.median(result["plan_seconds"])),
               "plan_seconds_max": float(np.max(result["plan_seconds"])), "variants": {}}
    for name in ("fastest_hour", "timing_only", "timing_and_path"):
        reduction, arrival, realised = [], [], []
        for row in rows:
            baseline = row["variants"]["fastest_hour"]
            variant = row["variants"][name]
            if baseline["cvar"] > 0:
                reduction.append((baseline["cvar"] - variant["cvar"]) / baseline["cvar"])
            arrival.append(variant["arrival"] - baseline["arrival"])
            realised.append(variant["realised_harm"])
        summary["variants"][name] = {
            "cvar_reduction_median": float(np.median(reduction)) if reduction else None,
            "cvar_reduction_q25": float(np.quantile(reduction, 0.25)) if reduction else None,
            "cvar_reduction_q75": float(np.quantile(reduction, 0.75)) if reduction else None,
            "arrival_increase_h_median": float(np.median(arrival)),
            "arrival_increase_h_q25": float(np.quantile(arrival, 0.25)),
            "arrival_increase_h_q75": float(np.quantile(arrival, 0.75)),
            "realised_harm_median": float(np.median(realised))}
    differences = [row["variants"]["timing_only"]["cvar"] -
                   row["variants"]["timing_and_path"]["cvar"] for row in rows]
    summary["path_gain_over_timing_median"] = float(np.median(differences))
    summary["candidate_count_used"] = sorted({row["candidate_count_used"] for row in rows})
    return add_evidence_counts(summary, rows)


def add_evidence_counts(summary: dict, rows: list[dict]) -> dict:
    """Expose denominators and zero-harm cases behind the ablation medians."""
    summary["positive_baseline_pair_days"] = sum(
        row["variants"]["fastest_hour"]["cvar"] > 0 for row in rows)
    summary["path_better_than_timing_pair_days"] = sum(
        row["variants"]["timing_and_path"]["cvar"] <
        row["variants"]["timing_only"]["cvar"] for row in rows)
    summary["nonzero_realised_fastest_pair_days"] = sum(
        row["variants"]["fastest_hour"]["realised_harm"] > 0 for row in rows)
    return summary


def write_report(summary: dict, path: Path) -> None:
    lines = ["# PR-11 routing ablation", "",
             "Scenario harm is a planning score, not observed health outcomes.",
             "PR-09 nominal 90% intervals covered 80.74% on 2025, so scenario tails are exploratory.",
             "PR-10 cosine hourly shape had 2.342 C RMSE; realised harm uses real 2026 hourly data.",
             f"Scenarios per forecast: {summary['scenario_count']}, sampled with replacement from "
             f"2024 whole-day maps {summary['calibration_maps_per_lead']}.",
             "Candidate search is a two-pass approximation: risk uses free-flow arrival hours. "
             "Every candidate's final CVaR uses true edge arrival times over all scenarios.",
             f"Real pairs: {summary['pair_count']}; evaluated pair-days: "
             f"{summary['evaluated_pairs']}; population unknown: "
             f"{summary['population_unknown_pairs']}; issue days: {summary['heatwave_issue_days']}.",
             f"Positive fastest-route CVaR: {summary['positive_baseline_pair_days']}/"
             f"{summary['evaluated_pairs']} pair-days. Percentage reductions below use only "
             "that positive-baseline subset.",
             f"Path better than timing alone: {summary['path_better_than_timing_pair_days']}/"
             f"{summary['evaluated_pairs']}; nonzero realised fastest-route harm: "
             f"{summary['nonzero_realised_fastest_pair_days']}/{summary['evaluated_pairs']}.",
             f"Connected candidate villages by depot: {summary['connected_villages_by_depot']}.",
             f"Corridor nodes min/max: {summary['corridor_nodes_min_max']}; "
             f"edges min/max: {summary['corridor_edges_min_max']}.",
             f"Median extra snap distance: {summary['last_mile_km_median']:.3f} km; "
             "last-mile travel time uses config/router.yaml and is included in arrival; "
             "harm scoring covers graph edges only.",
             f"One-plan median/max seconds: {summary['plan_seconds_median']:.3f}/"
             f"{summary['plan_seconds_max']:.3f}.",
             f"Single-search and full-plan benchmark: {summary['benchmark']}", "",
             "| Variant | CVaR reduction median [Q25,Q75] vs fastest | "
             "Arrival increase h median [Q25,Q75] | Realised harm median |",
             "|---|---:|---:|---:|"]
    for name, values in summary["variants"].items():
        reduction = ("n/a" if values["cvar_reduction_median"] is None else
                     f"{values['cvar_reduction_median']:.3f} "
                     f"[{values['cvar_reduction_q25']:.3f},{values['cvar_reduction_q75']:.3f}]")
        lines.append(f"| {name} | {reduction} | "
                     f"{values['arrival_increase_h_median']:.2f} "
                     f"[{values['arrival_increase_h_q25']:.2f},"
                     f"{values['arrival_increase_h_q75']:.2f}] | "
                     f"{values['realised_harm_median']:.3f} |")
    lines.append(f"\nMedian path gain over timing alone: {summary['path_gain_over_timing_median']:.3f}. "
                 "A nonpositive value means the path optimiser did not improve this sample.")
    if summary["path_better_than_timing_pair_days"] == 0:
        lines.append("No sampled path improved CVaR beyond departure timing.")
    if summary["nonzero_realised_fastest_pair_days"] == 0:
        lines.append("All sampled fastest-route realised harm scores were zero; "
                     "this ablation cannot establish a realised harm reduction.")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
