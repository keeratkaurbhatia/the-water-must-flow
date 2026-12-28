"""Synthetic arithmetic checks for PR-09 mechanics; no weather rows are invented."""
from __future__ import annotations

import numpy as np
import pytest

from arrakis.conformal.scenarios import calibration_maps, draw_scenarios
from arrakis.conformal.split import corrected_quantile, coverage, interval, scale_features


def test_finite_sample_quantile_and_held_out_coverage() -> None:
    synthetic_scores = np.array([1.0, 2.0, 3.0, 4.0])
    assert corrected_quantile(synthetic_scores, 0.2) == 4.0
    assert corrected_quantile(synthetic_scores, 0.1) == float("inf")
    lower, upper = interval(np.zeros(4), np.ones(4), 2.0)
    assert coverage(np.array([-3.0, -1.0, 0.0, 3.0]), lower, upper) == 0.5


def test_scenario_shape_seed_and_north_first_cells() -> None:
    synthetic_dates = np.array(["2024-05-01"] * 4 + ["2024-05-02"] * 4)
    synthetic_ids = np.tile(np.arange(4), 2)
    synthetic_scores = np.arange(8, dtype=float)
    days, maps = calibration_maps(synthetic_dates, synthetic_ids, synthetic_scores, (2, 2))
    assert days.tolist() == ["2024-05-01", "2024-05-02"]
    assert maps[0].tolist() == [[0.0, 1.0], [2.0, 3.0]]
    a = draw_scenarios(np.ones((2, 2)), np.ones((2, 2)), maps, 200, 42)
    b = draw_scenarios(np.ones((2, 2)), np.ones((2, 2)), maps, 200, 42)
    assert a.shape == (200, 2, 2)
    np.testing.assert_array_equal(a, b)
    with pytest.raises(ValueError, match="incomplete"):
        calibration_maps(synthetic_dates[:-1], synthetic_ids[:-1], synthetic_scores[:-1], (2, 2))


def test_scale_features_use_descending_latitude_cell_index() -> None:
    synthetic_dates = np.array(["2024-03-01", "2024-03-01"])
    features = scale_features(synthetic_dates, np.array([0, 2499]), np.zeros(2), 50)
    assert features[:, 2:4].tolist() == [[0.0, 0.0], [49.0, 49.0]]
