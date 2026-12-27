"""One LightGBM anomaly regressor per lead; tune on 2022-23 only."""
from __future__ import annotations

import itertools
import json
from pathlib import Path
from typing import Any

import numpy as np

def predict_anomaly(model: Any, features: np.ndarray) -> np.ndarray:
    """Use the selected boosting iteration without sklearn's feature-name warning."""
    return model.booster_.predict(features, num_iteration=model.best_iteration_)

def fit_models(fit_x: np.ndarray, fit_y: dict[int, np.ndarray], validation_x: np.ndarray,
               validation_y: dict[int, np.ndarray], config: dict[str, Any],
               output: Path) -> tuple[dict[int, Any], list[dict[str, Any]]]:
    """Run the logged search and save one fitted model per lead."""
    import lightgbm as lgb

    output.mkdir(parents=True, exist_ok=True)
    trials: list[dict[str, Any]] = []
    models = {}
    for lead in config["leads"]:
        best_score = float("inf")
        combinations = itertools.product(config["learning_rates"], config["num_leaves"],
                                         config["min_child_samples"])
        for number, (rate, leaves, child) in enumerate(combinations, start=1):
            if number > config["max_trials"] // len(config["leads"]):
                break
            train_valid = np.isfinite(fit_y[lead])
            eval_valid = np.isfinite(validation_y[lead])
            model = lgb.LGBMRegressor(n_estimators=config["boosting_rounds"], learning_rate=rate,
                                     num_leaves=leaves, min_child_samples=child,
                                     random_state=config["seed"], n_jobs=-1, verbosity=-1)
            model.fit(fit_x[train_valid], fit_y[lead][train_valid],
                      eval_set=[(validation_x[eval_valid], validation_y[lead][eval_valid])],
                      eval_metric="rmse", callbacks=[lgb.early_stopping(
                          config["early_stopping_rounds"], verbose=False)])
            forecast = predict_anomaly(model, validation_x[eval_valid])
            rmse = float(np.sqrt(np.mean((forecast - validation_y[lead][eval_valid]) ** 2)))
            trials.append({"lead": lead, "trial": number, "learning_rate": rate,
                           "num_leaves": leaves, "min_child_samples": child,
                           "best_iteration": model.best_iteration_, "validation_rmse": rmse})
            (output / "trials.json").write_text(json.dumps(trials, indent=2) + "\n", encoding="utf-8")
            if rmse < best_score:
                best_score, models[lead] = rmse, model
        models[lead].booster_.save_model(str(output / f"lead_{lead}.txt"))
    (output / "trials.json").write_text(json.dumps(trials, indent=2) + "\n", encoding="utf-8")
    return models, trials


def validation_residuals(models: dict[int, Any], features: np.ndarray,
                         targets: dict[int, np.ndarray], dates: np.ndarray,
                         cells: np.ndarray, output: Path) -> Path:
    """Persist out-of-sample residuals with issue date, lead, and flat cell id."""
    import pandas as pd

    rows = []
    for lead, model in models.items():
        prediction = predict_anomaly(model, features)
        target_dates = (pd.to_datetime(dates) + pd.to_timedelta(lead, unit="D")).strftime("%Y-%m-%d")
        rows.append(pd.DataFrame({"issue_date": dates, "target_date": target_dates,
                                  "lead": lead, "cell_id": cells,
                                  "target_anomaly": targets[lead], "prediction": prediction,
                                  "residual": targets[lead] - prediction}))
    path = output / "validation_residuals.parquet"
    pd.concat(rows, ignore_index=True).to_parquet(path, index=False)
    return path
