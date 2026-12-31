"""Build the ten-day replay bundle from manifest-verified ERA5 and model files."""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import lightgbm as lgb
import numpy as np
import yaml

from arrakis.conformal.scenarios import draw_scenarios
from arrakis.conformal.split import corrected_quantile, scale_features, sigma
from arrakis.dispatch.need import heatwave_probability
from arrakis.features.climatology import _clim_day
from arrakis.ingest.era5 import load_era5
from arrakis.integrity.manifest import (ManifestMismatch, load_verified, read_manifest,
                                        sha256_path, write_manifest)
from arrakis.models.backtest import issue_features
from arrakis.models.pipeline import prepare
from arrakis.routing.ablation import calibration_residual_maps
from api.bundle import check_bundle


def build() -> Path:
    api = yaml.safe_load(Path("config/api.yaml").read_text(encoding="utf-8"))
    split = yaml.safe_load(Path("config/splits.yaml").read_text(encoding="utf-8"))
    conformal = yaml.safe_load(Path("config/conformal.yaml").read_text(encoding="utf-8"))
    era5 = yaml.safe_load(Path("config/era5.yaml").read_text(encoding="utf-8"))
    output = Path(api["replay_cache"])
    if output.exists():
        try:
            load_verified(output)
        except ManifestMismatch:
            print(f"Rebuilding stale generated replay bundle: {output}", flush=True)
        else:
            print(f"Verified existing replay bundle: {output} ({output.stat().st_size / 1e6:.1f} MB)")
            return output
    missing = check_bundle(include_generated=False)
    if missing:
        detail = "\n".join(f"- {name}: {message}" for name, message in missing.items())
        raise RuntimeError("PR-13 inputs are missing or not manifest-verified. "
                           "Register every copied Drive artifact in data/MANIFEST.json, "
                           "then rerun tools/check_bundle.py.\n" + detail)
    ds = load_era5(api["era5_store"]).load()
    normal, anomaly, heat, _ = prepare(ds)
    shape = (ds.sizes["latitude"], ds.sizes["longitude"])
    if shape != (era5["grid"]["n_lat"], era5["grid"]["n_lon"]):
        raise ValueError("ERA5 grid does not match configured dimensions")
    forecast_models = {lead: lgb.Booster(model_file=str(load_verified(
        Path(api["model_dir"]) / f"lead_{lead}.txt"))) for lead in split["leads"]}
    scale_models = {lead: lgb.Booster(model_file=str(load_verified(
        Path(api["scale_dir"]) / f"lead_{lead}.txt"))) for lead in split["leads"]}
    _, maps = calibration_residual_maps(ds, anomaly, forecast_models, scale_models,
                                         split, conformal, shape)
    quantiles = {lead: {alpha: corrected_quantile(np.abs(maps[lead]), alpha)
                        for alpha in conformal["alphas"]} for lead in split["leads"]}
    dates = [date.fromisoformat(api["replay_start"]) + timedelta(days=offset)
             for offset in range((date.fromisoformat(api["replay_end"]) -
                                  date.fromisoformat(api["replay_start"])).days + 1)]
    fields: dict[str, list[np.ndarray]] = {name: [] for name in
                                           ("forecast", "lower", "upper", "lower80", "upper80",
                                            "scenarios", "p_any")}
    ids = np.arange(shape[0] * shape[1])
    for issue in dates:
        features = issue_features(ds, anomaly, issue, split["lookback_days"])
        daily: dict[str, list[np.ndarray]] = {name: [] for name in
                                               ("forecast", "lower", "upper", "lower80", "upper80",
                                                "scenarios")}
        normals = []
        for lead in split["leads"]:
            target = issue + timedelta(days=lead)
            day = int(_clim_day([np.datetime64(target)])[0])
            baseline = normal.sel(clim_day=day).values.reshape(-1)
            predicted = np.asarray(forecast_models[lead].predict(features), dtype=float)
            spread = sigma(scale_models[lead], scale_features(
                np.repeat(issue.isoformat(), len(ids)), ids, predicted, shape[1]),
                conformal["sigma_floor_c"])
            centre = baseline + predicted
            radius = quantiles[lead][0.1] * spread
            radius80 = quantiles[lead][0.2] * spread
            drawn = draw_scenarios(centre.reshape(shape), spread.reshape(shape), maps[lead],
                                   conformal["scenario_count"],
                                   conformal["seed"] + lead * 1000 + issue.toordinal())
            for name, value in (("forecast", centre), ("lower", centre - radius),
                                ("upper", centre + radius), ("lower80", centre - radius80),
                                ("upper80", centre + radius80), ("scenarios", drawn)):
                daily[name].append(np.asarray(value, dtype=np.float32).reshape((-1, *shape))
                                   if name == "scenarios" else value.reshape(shape).astype(np.float32))
            normals.append(baseline)
        for name in daily:
            fields[name].append(np.stack(daily[name]))
        previous = issue - timedelta(days=1)
        prior_day = int(_clim_day([np.datetime64(previous)])[0])
        probability = heatwave_probability(
            np.stack(daily["scenarios"], axis=1).reshape(conformal["scenario_count"], 3, -1),
            np.stack(normals), ds.tmax.sel(time=issue.isoformat()).values.reshape(-1),
            normal.sel(clim_day=prior_day).values.reshape(-1))
        fields["p_any"].append(probability.reshape(shape).astype(np.float32))
        print(f"Computed {issue}", flush=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    pending = output.with_name(output.stem + ".pending.npz")
    np.savez_compressed(pending, dates=np.asarray([day.isoformat() for day in dates]),
                        latitude=ds.latitude.values, longitude=ds.longitude.values,
                        flagged_cells=np.asarray([int(heat.sel(time=day.isoformat()).sum())
                                                   for day in dates]),
                        **{name: np.stack(values) for name, values in fields.items()})
    with np.load(pending, allow_pickle=False) as built:
        if len(built["dates"]) != len(dates) or built["forecast"].shape[0] != len(dates):
            raise ValueError("incomplete generated replay bundle")
    manifest = read_manifest()
    entry = {"path": output.as_posix(), "sha256": sha256_path(pending),
             "source_url": era5["earth_engine"]["daily_source_url"],
             "licence": "Copernicus Licence",
             "retrieved_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
             "area": str(era5["study_box"]), "period": f"{dates[0]}/{dates[-1]}"}
    os.replace(pending, output)
    manifest["entries"] = [row for row in manifest["entries"] if row["path"] != entry["path"]]
    manifest["entries"].append(entry)
    write_manifest(manifest)
    load_verified(output)
    print(f"Wrote {output} ({output.stat().st_size / 1e6:.1f} MB)")
    return output


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    build()
