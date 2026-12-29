"""Three-day unmet water demand weighted by PR-06 heat-wave probability."""
from __future__ import annotations

from typing import Any
from datetime import date, timedelta

import numpy as np

from arrakis.harm.water import demand_table


def heatwave_probability(tmax_scenarios: np.ndarray, normals: np.ndarray,
                         previous_tmax: np.ndarray, previous_normal: np.ndarray) -> np.ndarray:
    """Probability of a confirmed heat-wave day among the next three days.

    Arrays follow scenario, lead, cell. The previous observed day supplies the
    first day's qualifying-run context; no future observation is used.
    """
    temp = np.asarray(tmax_scenarios, dtype=float)
    normal = np.asarray(normals, dtype=float)
    if temp.ndim != 3 or temp.shape[1] != 3 or normal.shape != temp.shape[1:]:
        raise ValueError("expected scenario x three days x cell and matching normals")
    if not np.isfinite(temp).all() or not np.isfinite(normal).all():
        raise ValueError("scenario temperatures and normals must be finite")
    prior = ((previous_tmax >= 40) & (previous_tmax - previous_normal >= 4.5)) | (previous_tmax >= 45)
    qualifying = ((temp >= 40) & (temp - normal[None] >= 4.5)) | (temp >= 45)
    confirmed = qualifying & np.concatenate((np.broadcast_to(prior, (len(temp), 1, temp.shape[2])),
                                               qualifying[:, :-1]), axis=1)
    return confirmed.any(axis=1).mean(axis=0)


def village_needs(villages: Any, probability_by_cell: np.ndarray,
                  water_config: dict[str, Any]) -> Any:
    """Keep unknown population flagged while using configured planning weight."""
    result = demand_table(villages, 3, water_config)
    cells = result["cell_id"].to_numpy(dtype=int)
    probabilities = np.asarray(probability_by_cell, dtype=float)
    if (cells < 0).any() or (cells >= len(probabilities)).any():
        raise ValueError("village cell outside scenario grid")
    result["p_any_heatwave"] = probabilities[cells]
    result["need_score"] = result["water_demand_litres"] * result["p_any_heatwave"]
    return result


def issue_heat_probability(issue: date, ds: Any, normal: Any, anomaly: Any,
                           forecast: dict[int, Any], scales: dict[int, Any],
                           maps: dict[int, np.ndarray], split: dict[str, Any],
                           conformal: dict[str, Any]) -> np.ndarray:
    """Draw PR-09 whole-map scenarios, then apply PR-06's two-day rule."""
    from arrakis.conformal.scenarios import draw_scenarios
    from arrakis.conformal.split import scale_features, sigma
    from arrakis.models.backtest import issue_features, target_normals

    shape = (ds.sizes["latitude"], ds.sizes["longitude"])
    cells = np.arange(shape[0] * shape[1])
    x = issue_features(ds, anomaly, issue, split["lookback_days"])
    dates = np.repeat(issue.isoformat(), len(cells))
    normals = target_normals(normal, dates, cells, [1, 2, 3])
    count = int(conformal["scenario_count"])
    temperature = np.empty((count, 3, len(cells)), dtype=float)
    for lead in (1, 2, 3):
        prediction = np.asarray(forecast[lead].predict(x), dtype=float)
        spread = sigma(scales[lead], scale_features(dates, cells, prediction, shape[1]),
                       conformal["sigma_floor_c"])
        drawn = draw_scenarios(prediction.reshape(shape), spread.reshape(shape), maps[lead],
                               count, conformal["seed"] + lead * 1000 + issue.toordinal())
        temperature[:, lead - 1] = drawn.reshape(count, -1) + normals[lead]
    prior_day = issue.isoformat()
    prior_normal = target_normals(normal, np.repeat((issue - timedelta(days=1)).isoformat(), len(cells)),
                                  cells, [1])[1]
    prior_tmax = ds.tmax.sel(time=prior_day).compute().values.reshape(-1)
    return heatwave_probability(temperature, np.stack([normals[lead] for lead in (1, 2, 3)]),
                                prior_tmax, prior_normal)
