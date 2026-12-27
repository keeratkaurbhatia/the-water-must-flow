from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import xarray as xr

from arrakis.features.climatology import (
    busiest_day,
    climatology,
    draw_busiest_day_map,
    season_coverage,
    select_replay_window,
)
from arrakis.features.labels import cell_id, label_heatwaves


def _synthetic_test_dataset(times: list[str], values: list[float]) -> xr.Dataset:
    return xr.Dataset(
        {"tmax": (("time", "latitude", "longitude"), np.asarray(values)[:, None, None])},
        coords={"time": np.asarray(times, dtype="datetime64[D]"), "latitude": [29.45], "longitude": [69.55]},
    )


def test_season_coverage_discovers_each_synthetic_year_and_gap() -> None:
    ds = _synthetic_test_dataset(
        ["2010-03-01", "2010-03-02", "2010-03-04", "2011-04-01", "2011-04-02"],
        [30, 31, 33, 35, 36],
    )
    found = season_coverage(ds)
    assert found[2010]["first"] == "2010-03-01"
    assert found[2010]["last"] == "2010-03-04"
    assert found[2010]["gaps"] == ["2010-03-03"]
    assert found[2011]["first"] == "2011-04-01"


def test_synthetic_season_smoothing_clips_and_renormalizes_edges() -> None:
    ds = _synthetic_test_dataset([f"2010-03-{day:02}" for day in range(1, 5)], [10, 20, 30, 40])
    coverage = season_coverage(ds)
    normal, _, meta = climatology(ds, coverage, 2010, 2010, window=3)
    # The clipped window for March 1 includes the two available days: March 1 and 2.
    assert normal.sel(clim_day=60).item() == pytest.approx(15)
    assert meta["edge_handling"] == "clipped and renormalized"


def test_synthetic_year_round_smoothing_wraps_at_calendar_edge() -> None:
    times = np.arange(np.datetime64("2010-01-01"), np.datetime64("2011-01-01"))
    ds = _synthetic_test_dataset([str(t) for t in times], [1.0] * len(times))
    normal, _, meta = climatology(ds, season_coverage(ds), 2010, 2010, window=15)
    assert normal.sel(clim_day=1).item() == pytest.approx(1)
    assert meta["edge_handling"] == "circular wrap"


def test_synthetic_leap_day_maps_to_february_28_normal_and_anomaly_is_difference() -> None:
    ds = _synthetic_test_dataset(["2010-02-28", "2010-03-01", "2012-02-29"], [20, 22, 25])
    normal, anomaly, _ = climatology(ds, season_coverage(ds), 2010, 2010, window=1)
    assert normal.sel(clim_day=59).item() == pytest.approx(20)
    assert anomaly.sel(time="2012-02-29").item() == pytest.approx(5)


def test_synthetic_imd_thresholds_and_two_consecutive_days() -> None:
    ds = _synthetic_test_dataset(
        ["2026-05-01", "2026-05-02", "2026-05-03", "2026-05-04", "2026-05-05"],
        [40, 40, 45, 47, 44],
    )
    anomaly = xr.zeros_like(ds.tmax) + xr.DataArray([4.5, 4.5, 0, 0, 4.4], dims="time", coords={"time": ds.time})
    heat, severe = label_heatwaves(ds.tmax, anomaly)
    assert heat.values[:, 0, 0].tolist() == [False, True, True, True, False]
    assert severe.values[:, 0, 0].tolist() == [False, False, False, True, False]


def test_real_excerpt_schema_and_descending_grid_indexing() -> None:
    fixture = Path("handoff/era5_excerpt.zarr")
    if not fixture.exists():
        pytest.skip("missing real fixture handoff/era5_excerpt.zarr")
    ds = xr.open_zarr(fixture)
    try:
        assert {"time", "latitude", "longitude"}.issubset(ds.dims)
        first_lat = float(ds.latitude.values[0])
        last_lat = float(ds.latitude.values[-1])
        assert first_lat > last_lat
    finally:
        ds.close()
    grid = {"lat_first": 29.45, "lon_first": 69.55, "step": 0.1, "n_lat": 50, "n_lon": 50}
    box = {"north": 29.5, "south": 24.5, "west": 69.5, "east": 74.5}
    assert cell_id(29.45, 69.55, grid, box) == 0
    assert cell_id(24.55, 74.45, grid, box) == 2499
    with pytest.raises(ValueError, match="outside"):
        cell_id(29.51, 70, grid, box)


def _synthetic_calendar(counts: list[float], start: str = "2026-03-01") -> xr.DataFrame:
    import pandas as pd

    dates = pd.date_range(start, periods=len(counts), freq="D")
    return pd.DataFrame({"date": dates.strftime("%Y-%m-%d"), "year": dates.year,
                         "flagged_cells": counts})


def test_replay_selection_returns_ten_contiguous_days() -> None:
    chosen = select_replay_window(_synthetic_calendar(list(range(1, 21))))
    dates = np.asarray(chosen["dates"], dtype="datetime64[D]")
    assert len(dates) == 10
    assert np.all(np.diff(dates) == np.timedelta64(1, "D"))


def test_replay_selection_chooses_larger_of_two_separated_hot_spells() -> None:
    counts = [0] * 25
    counts[5:12] = [3] * 7
    counts[17:24] = [8] * 7
    result = select_replay_window(_synthetic_calendar(counts))
    assert result["seven_day_start"] == "2026-03-18"
    assert result["seven_day_total"] == 56


def test_replay_selection_tie_breaks_to_earlier_window() -> None:
    counts = [0] * 20
    counts[4:11] = [5] * 7
    counts[12:19] = [5] * 7
    result = select_replay_window(_synthetic_calendar(counts))
    assert result["seven_day_start"] == "2026-03-05"


def test_replay_selection_rejects_missing_day() -> None:
    calendar = _synthetic_calendar(list(range(12))).drop(index=5).reset_index(drop=True)
    with pytest.raises(ValueError, match="gap"):
        select_replay_window(calendar)


@pytest.mark.parametrize("last", [np.nan, 0.0])
def test_busiest_day_ignores_nan_and_selects_max_even_if_last_nan_or_zero(last: float) -> None:
    calendar = _synthetic_calendar([2, 9, 4, last])
    assert busiest_day(calendar) == "2026-03-02"


def test_busiest_day_map_returns_figure_for_synthetic_grid() -> None:
    import matplotlib.pyplot as plt

    temperature = xr.DataArray(
        [[35.0, 40.0], [42.0, 38.0]], dims=("latitude", "longitude"),
        coords={"latitude": [29.45, 29.35], "longitude": [69.55, 69.65]},
    )
    figure = draw_busiest_day_map(temperature, [[False, True], [True, False]], "2026-05-01", 2)
    try:
        assert figure.axes[0].get_title() == "2026-05-01 · 2 flagged cells"
        assert figure.axes[0].get_xlabel() == "Longitude (E)"
        assert figure.axes[0].get_ylabel() == "Latitude (N)"
        assert figure.axes[1].get_ylabel() == "Daily maximum temperature (C)"
    finally:
        plt.close(figure)
