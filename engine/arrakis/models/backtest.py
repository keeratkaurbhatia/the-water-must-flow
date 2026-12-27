"""Leakage-safe issue-date features and blocked backtest mechanics."""
from __future__ import annotations
from datetime import date, timedelta
from typing import Any
import numpy as np
FEATURE_NAMES = ([f"tmax_lag_{lag}" for lag in range(7)] +
                 [f"tmin_lag_{lag}" for lag in range(7)] +
                 [f"anomaly_lag_{lag}" for lag in range(7)] +
                 ["dewpoint_mean", "soil_water_l1_mean", "wind_speed_mean",
                  "day_sin", "day_cos", "latitude", "longitude", "neighbour_tmax_mean"])


def neighbours(values: np.ndarray) -> np.ndarray:
    """Mean of available eight neighbours; array row zero is northernmost."""
    sums = np.zeros_like(values, dtype=float)
    counts = np.zeros_like(values, dtype=float)
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            if di == dj == 0:
                continue
            src_i = slice(max(0, -di), min(values.shape[0], values.shape[0] - di))
            src_j = slice(max(0, -dj), min(values.shape[1], values.shape[1] - dj))
            dst_i = slice(max(0, di), min(values.shape[0], values.shape[0] + di))
            dst_j = slice(max(0, dj), min(values.shape[1], values.shape[1] + dj))
            chunk = values[src_i, src_j]
            valid = np.isfinite(chunk)
            sums[dst_i, dst_j] += np.where(valid, chunk, 0)
            counts[dst_i, dst_j] += valid
    return np.divide(sums, counts, out=np.full_like(sums, np.nan), where=counts > 0)


def issue_features(ds: Any, anomaly: Any, issue: date, lookback: int = 7) -> np.ndarray:
    """Build one row per cell from a view cut at the issue date, inclusive."""
    cutoff = issue.isoformat()
    visible = ds.sel(time=slice(None, cutoff))
    anomaly_visible = anomaly.sel(time=slice(None, cutoff))
    if visible.sizes["time"] < lookback:
        raise ValueError(f"insufficient lookback for {issue}")
    recent = visible.isel(time=slice(-lookback, None)).load()
    recent_anomaly = anomaly_visible.isel(time=slice(-lookback, None)).load()
    expected = np.arange(np.datetime64(issue - timedelta(days=lookback - 1)),
                         np.datetime64(issue + timedelta(days=1)))
    if not np.array_equal(recent.time.values.astype("datetime64[D]"), expected):
        raise ValueError(f"nonconsecutive issue history for {issue}")
    height, width = recent.sizes["latitude"], recent.sizes["longitude"]
    planes = [recent[name].values[::-1] for name in ("tmax", "tmin")]
    planes.append(recent_anomaly.values[::-1])
    columns = [plane.reshape(lookback, -1).T for plane in planes]
    columns += [recent[name].mean("time").values.reshape(-1, 1) for name in
                ("dewpoint", "soil_water_l1", "wind_speed")]
    angle = 2 * np.pi * (issue.timetuple().tm_yday - 1) / 365.25
    latitude, longitude = np.meshgrid(recent.latitude.values, recent.longitude.values,
                                      indexing="ij")
    columns += [np.full((height * width, 1), np.sin(angle)),
                np.full((height * width, 1), np.cos(angle)),
                latitude.reshape(-1, 1), longitude.reshape(-1, 1),
                neighbours(recent.tmax.isel(time=-1).values).reshape(-1, 1)]
    return np.column_stack(columns).astype(np.float32)


def assert_no_future_leakage(builder: Any, ds: Any, anomaly: Any, issue: date) -> None:
    """Fail when a builder changes after all post-issue inputs are corrupted."""
    original = builder(ds, anomaly, issue)
    corrupted = ds.copy(deep=True)
    future = corrupted.time.dt.strftime("%Y-%m-%d") > issue.isoformat()
    for name in corrupted.data_vars:
        corrupted[name] = corrupted[name].where(~future, other=np.nan)
    changed_anomaly = anomaly.where(~future, other=1e9)
    np.testing.assert_array_equal(original, builder(corrupted, changed_anomaly, issue))


def collect(ds: Any, anomaly: Any, labels: Any, dates: list[date], config: dict[str, Any],
            sampled: bool = False) -> tuple[np.ndarray, dict[int, np.ndarray], np.ndarray,
                                             np.ndarray, np.ndarray]:
    """Collect complete issue-date cell rows; sample fit rows with a fixed seed."""
    rng = np.random.default_rng(config["seed"])
    features, targets, flags, issue_values, cells = [], {lead: [] for lead in config["leads"]}, [], [], []
    max_per_date = max(1, config["max_fit_rows_per_lead"] // len(dates)) if sampled else None
    for issue in dates:
        matrix = issue_features(ds, anomaly, issue, config["lookback_days"])
        ids = np.arange(matrix.shape[0])
        if max_per_date is not None and len(ids) > max_per_date:
            ids = np.sort(rng.choice(ids, max_per_date, replace=False))
        features.append(matrix[ids])
        cells.append(ids)
        issue_values.extend([issue.isoformat()] * len(ids))
        for lead in config["leads"]:
            target_date = (issue + timedelta(days=lead)).isoformat()
            targets[lead].append(anomaly.sel(time=target_date).compute().values.reshape(-1)[ids])
        flags.append(np.column_stack([labels.sel(time=(issue + timedelta(days=lead)).isoformat())
                                      .compute().values.reshape(-1)[ids] for lead in config["leads"]]))
    return (np.vstack(features), {lead: np.concatenate(rows) for lead, rows in targets.items()},
            np.vstack(flags), np.asarray(issue_values), np.concatenate(cells))


def damped_phi(current: np.ndarray, targets: dict[int, np.ndarray]) -> dict[int, float]:
    result = {}
    for lead, future in targets.items():
        valid = np.isfinite(current) & np.isfinite(future)
        denominator = float(np.dot(current[valid], current[valid]))
        if denominator == 0:
            raise ValueError("cannot fit damped persistence to zero anomaly")
        result[lead] = float(np.dot(current[valid], future[valid]) / denominator)
    return result


def score(target: np.ndarray, prediction: np.ndarray, probability: np.ndarray,
          label: np.ndarray) -> dict[str, float]:
    valid = np.isfinite(target) & np.isfinite(prediction) & np.isfinite(probability)
    if not valid.any():
        raise ValueError("no valid forecast rows to score")
    error = prediction[valid] - target[valid]
    actual = label[valid].astype(bool)
    predicted = probability[valid] >= 0.5
    tp = int(np.sum(predicted & actual))
    return {"rmse": float(np.sqrt(np.mean(error**2))), "mae": float(np.mean(np.abs(error))),
            "brier": float(np.mean((probability[valid] - actual)**2)),
            "f1": float(2 * tp / max(1, 2 * tp + np.sum(predicted & ~actual) +
                                     np.sum(~predicted & actual)))}


def baseline_predictions(features: np.ndarray, phi: dict[int, float],
                         leads: list[int]) -> dict[str, dict[int, np.ndarray]]:
    current = features[:, FEATURE_NAMES.index("anomaly_lag_0")]
    return {"persistence": {lead: current for lead in leads},
            "climatology": {lead: np.zeros_like(current) for lead in leads},
            "damped persistence": {lead: phi[lead] * current for lead in leads}}


def deterministic_heat_probability(predictions: dict[int, np.ndarray], features: np.ndarray,
                                   normals: dict[int, np.ndarray], leads: list[int]) -> dict[int, np.ndarray]:
    """Two-day grid rule using current observed and then predicted candidates."""
    previous = ((features[:, FEATURE_NAMES.index("tmax_lag_0")] >= 40) &
                (features[:, FEATURE_NAMES.index("anomaly_lag_0")] >= 4.5)) | (
                    features[:, FEATURE_NAMES.index("tmax_lag_0")] >= 45)
    probabilities = {}
    for lead in leads:
        current = (((normals[lead] + predictions[lead] >= 40) &
                    (predictions[lead] >= 4.5)) | (normals[lead] + predictions[lead] >= 45))
        probabilities[lead] = (current & previous).astype(float)
        previous = current
    return probabilities


def target_normals(normal: Any, dates: np.ndarray, cells: np.ndarray,
                   leads: list[int]) -> dict[int, np.ndarray]:
    from arrakis.features.climatology import _clim_day
    output = {}
    for lead in leads:
        values = np.empty(len(dates), dtype=float)
        for issue in np.unique(dates):
            day = int(_clim_day([np.datetime64(date.fromisoformat(issue) + timedelta(days=lead))])[0])
            plane = normal.sel(clim_day=day).compute().values.reshape(-1)
            selected = dates == issue
            values[selected] = plane[cells[selected]]
        output[lead] = values
    return output


def evaluation_rows(name: str, predictions: dict[int, np.ndarray], probabilities: dict[int, np.ndarray],
                    targets: dict[int, np.ndarray], labels: np.ndarray, dates: np.ndarray,
                    cells: np.ndarray, grid: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    quadrant = (cells // grid["n_lon"] >= grid["n_lat"] // 2).astype(int) * 2 + (
        cells % grid["n_lon"] >= grid["n_lon"] // 2).astype(int)
    for lead_index, lead in enumerate(predictions):
        months = np.asarray([(date.fromisoformat(value) + timedelta(days=lead)).month
                             for value in dates])
        for kind, values in (("all", np.zeros(len(dates), dtype=int)), ("month", months),
                             ("quadrant", quadrant)):
            for value in np.unique(values):
                selected = values == value
                rows.append({"model": name, "lead": lead, "group": kind,
                             "value": int(value), **score(targets[lead][selected],
                                                            predictions[lead][selected],
                                                            probabilities[lead][selected],
                                                            labels[selected, lead_index])})
    return rows
