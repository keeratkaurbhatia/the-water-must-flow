"""Synthetic arithmetic arrays below test mechanics; they are not weather observations."""
from __future__ import annotations
from datetime import date
import numpy as np
import pytest
import xarray as xr
from arrakis.models.backtest import (FEATURE_NAMES, assert_no_future_leakage, damped_phi,
                                    issue_features, neighbours, score)
from arrakis.models.splits import issue_dates, load_splits, years_for


def _synthetic_test_inputs() -> tuple[xr.Dataset, xr.DataArray]:
    times = np.arange(np.datetime64("2025-03-01"), np.datetime64("2025-03-11"))
    values = np.arange(len(times) * 4, dtype=float).reshape(len(times), 2, 2)
    ds = xr.Dataset({name: (("time", "latitude", "longitude"), values + offset)
                     for name, offset in (("tmax", 0), ("tmin", -5), ("dewpoint", -10),
                                          ("soil_water_l1", 0.1), ("wind_speed", 1))},
                    coords={"time": times, "latitude": [29.45, 29.35],
                            "longitude": [69.55, 69.65]})
    anomaly = ds.tmax - 20
    return ds, anomaly


def test_year_blocks_are_disjoint_and_fit_tune_never_use_2024_or_2025() -> None:
    config = load_splits()
    fit = set(years_for(config, "fit"))
    validation = set(years_for(config, "validation"))
    assert fit == set(range(2010, 2022))
    assert validation == {2022, 2023}
    assert not (fit | validation) & {2024, 2025, 2026}


def test_issue_dates_require_complete_history_and_future_without_crossing_gap() -> None:
    ds, _ = _synthetic_test_inputs()
    config = {"issue_window": {"start_month": 3, "start_day": 7,
                               "end_month": 3, "end_day": 7},
              "lookback_days": 7, "leads": [1, 2, 3]}
    assert issue_dates(ds.time.values, [2025], config) == [date(2025, 3, 7)]
    missing = ds.drop_sel(time=np.datetime64("2025-03-09"))
    with pytest.raises(ValueError, match="missing lookback or target"):
        issue_dates(missing.time.values, [2025], config)


def test_features_ignore_all_values_after_issue_and_bad_peek_fails() -> None:
    ds, anomaly = _synthetic_test_inputs()
    issue = date(2025, 3, 7)
    assert_no_future_leakage(issue_features, ds, anomaly, issue)
    def deliberate_peek(data: xr.Dataset, values: xr.DataArray, day: date) -> np.ndarray:
        feature = issue_features(data, values, day)
        feature[:, 0] += data.tmax.sel(time="2025-03-08").values.reshape(-1)
        return feature
    with pytest.raises(AssertionError):
        assert_no_future_leakage(deliberate_peek, ds, anomaly, issue)


def test_neighbours_keep_descending_latitude_row_order_and_edge_counts() -> None:
    synthetic_grid = np.arange(9, dtype=float).reshape(3, 3)
    found = neighbours(synthetic_grid)
    assert found[0, 0] == pytest.approx((1 + 3 + 4) / 3)
    assert found[1, 1] == pytest.approx(4)


def test_feature_rows_follow_north_first_flat_cell_ids() -> None:
    ds, anomaly = _synthetic_test_inputs()
    rows = issue_features(ds, anomaly, date(2025, 3, 7))
    np.testing.assert_allclose(rows[:, FEATURE_NAMES.index("latitude")],
                               [29.45, 29.45, 29.35, 29.35], atol=1e-5)
    np.testing.assert_allclose(rows[:, FEATURE_NAMES.index("longitude")],
                               [69.55, 69.65, 69.55, 69.65], atol=1e-5)


def test_damped_phi_is_fit_only_and_metrics_are_hand_computable() -> None:
    current = np.array([1.0, 2.0])
    phi = damped_phi(current, {1: np.array([0.5, 1.0])})
    assert phi[1] == pytest.approx(0.5)
    measured = score(np.array([1.0, 2.0]), np.array([1.0, 1.0]),
                     np.array([1.0, 0.0]), np.array([True, True]))
    assert measured["rmse"] == pytest.approx(2**-0.5)
    assert measured["mae"] == pytest.approx(0.5)
    assert measured["f1"] == pytest.approx(2 / 3)
