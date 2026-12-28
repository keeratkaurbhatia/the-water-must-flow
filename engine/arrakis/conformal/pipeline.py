"""PR-09 Colab runner; all source inputs pass manifest verification."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import numpy as np

from arrakis.conformal.scenarios import calibration_maps, draw_scenarios
from arrakis.conformal.split import (corrected_quantile, fit_scale, interval,
                                     scale_features, sigma)
from arrakis.features.climatology import climatology, season_coverage
from arrakis.ingest.era5 import load_era5
from arrakis.integrity.manifest import load_verified, sha256_file, write_manifest
from arrakis.models.backtest import issue_features
from arrakis.models.splits import issue_dates, years_for


def _daily_rows(ds: Any, anomaly: Any, dates: list[date], forecast_models: dict[int, Any],
                scales: dict[int, Any], split: dict[str, Any], cfg: dict[str, Any]):
    n_lat, n_lon = ds.sizes["latitude"], ds.sizes["longitude"]
    cells = np.arange(n_lat * n_lon)
    for issue in dates:
        x = issue_features(ds, anomaly, issue, split["lookback_days"])
        for lead in split["leads"]:
            prediction = np.asarray(forecast_models[lead].predict(x), dtype=float)
            spread = sigma(scales[lead], scale_features(
                np.repeat(issue.isoformat(), len(cells)), cells, prediction, n_lon),
                cfg["sigma_floor_c"])
            target_day = (issue + timedelta(days=lead)).isoformat()
            actual = anomaly.sel(time=target_day).compute().values.reshape(-1)
            yield issue, lead, cells, prediction, spread, actual


def _groups(cells: np.ndarray, month: int, width: int, height: int) -> dict[str, np.ndarray]:
    north, west = cells // width < height // 2, cells % width < width // 2
    return {"overall": np.ones(len(cells), dtype=bool), f"month-{month:02d}":
            np.ones(len(cells), dtype=bool), "NW": north & west, "NE": north & ~west,
            "SW": ~north & west, "SE": ~north & ~west}


def _add(rows: list[dict[str, Any]], block: str, lead: int, alpha: float, issue: date,
         cells: np.ndarray, actual: np.ndarray, prediction: np.ndarray, spread: np.ndarray,
         q: float, shape: tuple[int, int]) -> None:
    lower, upper = interval(prediction, spread, q)
    valid = np.isfinite(actual) & np.isfinite(lower) & np.isfinite(upper)
    target_month = (issue + timedelta(days=lead)).month
    for group, mask in _groups(cells, target_month, shape[1], shape[0]).items():
        selected = valid & mask
        if selected.any():
            rows.append({"block": block, "lead": lead, "nominal": 1 - alpha,
                         "group": group, "issue_date": issue.isoformat(),
                         "covered": int(((actual >= lower) & (actual <= upper) & selected).sum()),
                         "count": int(selected.sum()),
                         "width_sum_c": float((upper[selected] - lower[selected]).sum())})


def run(store: Path, residual_path: Path, model_dir: Path, output: Path,
        split: dict[str, Any], cfg: dict[str, Any], grid: dict[str, Any]) -> dict[str, Any]:
    """Fit 2022-23 scales, calibrate 2024, evaluate 2025 and replay 2026."""
    import lightgbm as lgb
    import pandas as pd

    ds = load_era5(store).load()
    shape = (grid["n_lat"], grid["n_lon"])
    if (ds.sizes["latitude"], ds.sizes["longitude"]) != shape or ds.latitude.values[0] <= ds.latitude.values[-1]:
        raise ValueError("PR-09 requires the verified north-first ERA5-Land grid")
    normal, anomaly, _ = climatology(ds, season_coverage(ds))
    del normal
    residuals = pd.read_parquet(load_verified(residual_path))
    forecast_models = {lead: lgb.Booster(model_file=str(load_verified(
        model_dir / f"lead_{lead}.txt"))) for lead in split["leads"]}
    scale_dir = output / "scale_models"
    checkpoint = output / "scale_manifest_patch.json"
    paths = {lead: scale_dir / f"lead_{lead}.txt" for lead in split["leads"]}
    if checkpoint.exists() and all(path.exists() for path in paths.values()):
        scales = {lead: lgb.Booster(model_file=str(load_verified(path, checkpoint)))
                  for lead, path in paths.items()}
    else:
        scales = {lead: fit_scale(residuals, lead, cfg, shape[1], path)
                  for lead, path in paths.items()}
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
        write_manifest({"entries": [{"path": f"arrakis/pr09/scale_models/{path.name}",
            "sha256": sha256_file(path), "source_url":
            "https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_DAILY_AGGR",
            "licence": "Copernicus Licence", "retrieved_utc": stamp,
            "area": str(grid), "period": "2022-2023"} for path in paths.values()]}, checkpoint)
    cal_dates = issue_dates(ds.time.values, years_for(split, "calibration"), split)
    if cfg["scenario_pool_years"] != years_for(split, "calibration"):
        raise ValueError("scenario pool must use calibration years only")
    calibration: dict[int, list[tuple[Any, ...]]] = {lead: [] for lead in split["leads"]}
    for issue, lead, cells, prediction, spread, actual in _daily_rows(
            ds, anomaly, cal_dates, forecast_models, scales, split, cfg):
        calibration[lead].append((issue.isoformat(), cells, prediction, spread, actual))
    quantiles: dict[int, dict[float, float]] = {}
    monthly: dict[int, dict[int, dict[float, float]]] = {}
    maps: dict[int, np.ndarray] = {}
    distinct: dict[int, int] = {}
    for lead, days in calibration.items():
        scores = np.concatenate([np.abs(actual - prediction) / spread
                                 for _, _, prediction, spread, actual in days])
        quantiles[lead] = {alpha: corrected_quantile(scores, alpha) for alpha in cfg["alphas"]}
        monthly[lead] = {month: {alpha: corrected_quantile(np.concatenate([
            np.abs(actual - prediction) / spread for day, _, prediction, spread, actual in days
            if (date.fromisoformat(day) + timedelta(days=lead)).month == month]), alpha)
            for alpha in cfg["alphas"]}
            for month in sorted({(date.fromisoformat(day) + timedelta(days=lead)).month
                                 for day, *_ in days})}
        usable = [(day, cells, (actual - prediction) / spread) for day, cells, prediction,
                  spread, actual in days if np.isfinite((actual - prediction) / spread).all()]
        if not usable:
            raise ValueError(f"lead {lead}: no complete finite calibration residual maps")
        _, maps[lead] = calibration_maps(np.concatenate([
            np.repeat(day, len(cells)) for day, cells, _ in usable]),
            np.concatenate([cells for _, cells, _ in usable]),
            np.concatenate([score for _, _, score in usable]), shape)
        distinct[lead] = len(maps[lead])
    rows: list[dict[str, Any]] = []
    mismatch_sum, mismatch_count = 0.0, 0
    for block in ("test", "replay"):
        dates = issue_dates(ds.time.values, years_for(split, block), split)
        if block == "replay":
            window = split["replay_window"]
            dates = [day for day in dates if window["start"] <= day.isoformat() <= window["end"]]
        for issue, lead, cells, prediction, spread, actual in _daily_rows(
                ds, anomaly, dates, forecast_models, scales, split, cfg):
            for alpha in cfg["alphas"]:
                _add(rows, block, lead, alpha, issue, cells, actual, prediction, spread,
                     quantiles[lead][alpha], shape)
            if block == "replay":
                scenarios = draw_scenarios(prediction.reshape(shape), spread.reshape(shape),
                                           maps[lead], cfg["scenario_count"],
                                           cfg["seed"] + lead * 1000 + issue.toordinal())
                low, high = np.percentile(scenarios, [5, 95], axis=0)
                bound_low, bound_high = interval(prediction.reshape(shape), spread.reshape(shape),
                                                 quantiles[lead][0.1])
                mismatch_sum += float(np.abs(low - bound_low).sum() + np.abs(high - bound_high).sum())
                mismatch_count += 2 * prediction.size
    frame = pd.DataFrame(rows)
    grouped = frame.groupby(["block", "lead", "nominal", "group"], sort=True)[
        ["covered", "count", "width_sum_c"]].sum().reset_index()
    grouped["coverage"] = grouped.covered / grouped["count"]
    grouped["mean_width_c"] = grouped.width_sum_c / grouped["count"]
    overall = grouped[(grouped.block == "test") & (grouped.nominal == 0.9) &
                      (grouped.group == "overall")]
    test_coverage = float(overall.covered.sum() / overall["count"].sum())
    month_coverage = None
    if not cfg["coverage_target"][0] <= test_coverage <= cfg["coverage_target"][1]:
        # Diagnose a missed global target without replacing or hiding that measurement.
        month_coverage = _monthly_test_coverage(ds, anomaly, split, cfg, dates=issue_dates(
            ds.time.values, years_for(split, "test"), split), forecast_models=forecast_models,
            scales=scales, monthly=monthly)
    return {"table": grouped.to_dict("records"), "test_90_coverage": test_coverage,
            "month_split_90_coverage": month_coverage,
            "month_split_restored": (cfg["coverage_target"][0] <= month_coverage <=
                                      cfg["coverage_target"][1]) if month_coverage is not None else None,
            "scenario_maps_per_lead": distinct, "scenario_count": cfg["scenario_count"],
            "scenario_mismatch_mean_c": mismatch_sum / mismatch_count,
            "scale_models": [str(scale_dir / f"lead_{lead}.txt") for lead in split["leads"]]}


def _monthly_test_coverage(ds: Any, anomaly: Any, split: dict[str, Any], cfg: dict[str, Any],
                           dates: list[date], forecast_models: dict[int, Any], scales: dict[int, Any],
                           monthly: dict[int, dict[int, dict[float, float]]]) -> float:
    covered = count = 0
    for issue, lead, _, prediction, spread, actual in _daily_rows(
            ds, anomaly, dates, forecast_models, scales, split, cfg):
        lower, upper = interval(prediction, spread,
                                monthly[lead][(issue + timedelta(days=lead)).month][0.1])
        valid = np.isfinite(actual) & np.isfinite(lower) & np.isfinite(upper)
        count += int(valid.sum())
        covered += int(((actual >= lower) & (actual <= upper) & valid).sum())
    if not count:
        raise ValueError("no valid monthly test rows")
    return covered / count
