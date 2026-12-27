"""Colab backtests on the manifest-verified ERA5-Land store."""
from __future__ import annotations
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import numpy as np
from arrakis.features.climatology import climatology, season_coverage
from arrakis.features.labels import label_heatwaves
from arrakis.models.backtest import (FEATURE_NAMES, assert_no_future_leakage,
                                    baseline_predictions, collect, damped_phi,
                                    deterministic_heat_probability, evaluation_rows,
                                    issue_features, target_normals)
from arrakis.models.splits import issue_dates, years_for


def prepare(ds: Any) -> tuple[Any, Any, Any, dict[str, Any]]:
    coverage = season_coverage(ds)
    normal, anomaly, metadata = climatology(ds, coverage)
    heat, _ = label_heatwaves(ds.tmax, anomaly)
    return normal, anomaly, heat, metadata


def fit_monthly_rates(heat: Any, fit_dates: list[date], leads: list[int]) -> dict[int, float]:
    """Exact fit-year label base rates by target month, without row subsampling."""
    totals: dict[int, int] = {}
    counts: dict[int, int] = {}
    for issue in fit_dates:
        for lead in leads:
            target = issue + timedelta(days=lead)
            flags = heat.sel(time=target.isoformat()).values
            totals[target.month] = totals.get(target.month, 0) + int(flags.sum())
            counts[target.month] = counts.get(target.month, 0) + flags.size
    return {month: totals[month] / counts[month] for month in totals}


def _report(path: Path, title: str, rows: list[dict[str, Any]], notes: list[str]) -> None:
    lines = [f"# {title}", "", *notes, "",
             "| Season | Model | Lead | Group | Value | RMSE | MAE | Brier | F1 |",
             "|---|---|---:|---|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append("| " + " | ".join(str(row[key]) if key not in {"rmse", "mae", "brier", "f1"}
                                         else f"{row[key]:.4f}"
                                         for key in ("block", "model", "lead", "group", "value",
                                                     "rmse", "mae", "brier", "f1")) + " |")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_backtest(ds: Any, config: dict[str, Any], grid: dict[str, Any], output: Path,
                 train_model: bool = False) -> dict[str, Any]:
    """Fit only the fit block; validate only on 2022-23; score held-out blocks."""
    if (ds.sizes["latitude"] != grid["n_lat"] or ds.sizes["longitude"] != grid["n_lon"] or
            ds.latitude.values[0] <= ds.latitude.values[-1]):
        raise ValueError("forecast grid must match configured north-first cell indexing")
    ds = ds.load()
    normal, anomaly, heat, metadata = prepare(ds)
    fit_dates = issue_dates(ds.time.values, years_for(config, "fit"), config)
    fit_x, fit_y, _, _, _ = collect(ds, anomaly, heat, fit_dates, config, sampled=True)
    phi = damped_phi(fit_x[:, FEATURE_NAMES.index("anomaly_lag_0")], fit_y)
    rates = fit_monthly_rates(heat, fit_dates, config["leads"])
    leakage_issue = issue_dates(ds.time.values, years_for(config, "validation"), config)[0]
    assert_no_future_leakage(issue_features, ds, anomaly, leakage_issue)
    models = None
    trials = []
    if train_model:
        validation_dates = issue_dates(ds.time.values, years_for(config, "validation"), config)
        val_x, val_y, _, val_issue, val_cells = collect(ds, anomaly, heat, validation_dates, config)
        from arrakis.models.forecaster import fit_models, validation_residuals
        models, trials = fit_models(fit_x, fit_y, val_x, val_y, config, output / "models")
        validation_residuals(models, val_x, val_y, val_issue, val_cells, output / "models")
    del fit_x, fit_y
    rows = []
    for block in ("test", "replay"):
        dates = issue_dates(ds.time.values, years_for(config, block), config)
        if block == "replay":
            window = config["replay_window"]
            dates = [day for day in dates if window["start"] <= day.isoformat() <= window["end"]]
        x, target, flags, issue, cells = collect(ds, anomaly, heat, dates, config)
        forecasts = baseline_predictions(x, phi, config["leads"])
        if models is not None:
            from arrakis.models.forecaster import predict_anomaly

            forecasts["LightGBM"] = {lead: predict_anomaly(model, x)
                                     for lead, model in models.items()}
        future_normal = target_normals(normal, issue, cells, config["leads"])
        for name, prediction in forecasts.items():
            if name == "climatology":
                probabilities = {lead: np.asarray([rates[(date.fromisoformat(value) + timedelta(days=lead)).month]
                                                   for value in issue])
                                 for lead in config["leads"]}
            else:
                probabilities = deterministic_heat_probability(prediction, x, future_normal,
                                                               config["leads"])
            for row in evaluation_rows(name, prediction, probabilities, target, flags, issue,
                                       cells, grid):
                rows.append({"block": block, **row})
    notes = ["Learned statistical forecast from reanalysis state, not a weather model. Claims concern calibration and decisions.",
             "The 2010-2020 normals are slightly in-sample; heat-wave labels are rare, so Brier and F1 are noisy.",
             "Fit: 2010-2021; validation: 2022-2023; calibration: 2024 (unused); test: 2025; replay: 2026.",
             f"Fit rows per lead capped at {config['max_fit_rows_per_lead']} with seed {config['seed']} and date-wise cell sampling."]
    path = output / ("forecast_eval.md" if train_model else "baselines.md")
    _report(path, "Forecast evaluation" if train_model else "Baselines", rows, notes)
    all_scores = {(row["block"], row["model"], row["lead"]): row["rmse"] for row in rows
                  if row["group"] == "all"}
    baseline_check = (all_scores[("test", "persistence", 1)] <
                      all_scores[("test", "persistence", 2)] <
                      all_scores[("test", "persistence", 3)])
    flat_check = max(all_scores[("test", "climatology", lead)] for lead in config["leads"]) / min(
        all_scores[("test", "climatology", lead)] for lead in config["leads"]) <= config[
            "plausible_climatology_rmse_ratio"]
    result = {"scores": rows, "trials": trials, "normal_metadata": metadata,
              "leakage": True, "persistence_rises": baseline_check,
              "climatology_roughly_flat": flat_check}
    if models is not None:
        import matplotlib.pyplot as plt
        fig, axes = plt.subplots(1, len(config["leads"]), figsize=(15, 5))
        for axis, lead in zip(axes, config["leads"], strict=True):
            indices = np.argsort(models[lead].feature_importances_)[-10:]
            axis.barh(np.asarray(FEATURE_NAMES)[indices], models[lead].feature_importances_[indices])
            axis.set_title(f"Lead {lead}")
        fig.tight_layout()
        fig.savefig(output / "feature_importance.png")
        if Path("reports").resolve() != output.resolve():
            fig.savefig(Path("reports/feature_importance.png"))
        plt.close(fig)
        with path.open("a", encoding="utf-8") as report:
            report.write("\n## Feature importance\n\n![Feature importance](feature_importance.png)\n")
        result["beats_persistence_lead3"] = all_scores[("test", "LightGBM", 3)] < all_scores[("test", "persistence", 3)]
        result["beats_damped_lead2"] = all_scores[("test", "LightGBM", 2)] < all_scores[("test", "damped persistence", 2)]
    return result


def artifact_manifest_patch(model_dir: Path, drive_relative: str, grid: dict[str, Any]) -> list[dict[str, str]]:
    """Hashes for a later manifest merge; generated artifacts remain on Drive."""
    from arrakis.integrity.manifest import sha256_file
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return [{"path": f"{drive_relative}/{path.name}", "sha256": sha256_file(path),
             "source_url": "https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_DAILY_AGGR",
             "licence": "Copernicus Licence", "retrieved_utc": stamp,
             "area": str(grid), "period": "2010-2023"} for path in sorted(model_dir.iterdir()) if path.is_file()]
