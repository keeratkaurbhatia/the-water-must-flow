from __future__ import annotations

import numpy as np
import pytest

from arrakis.harm.diurnal import hourly_temperature, monthly_diurnal_range
from arrakis.harm.rate import hourly_harm_rate
from arrakis.harm.water import demand_table, person_days_per_load


def test_harm_rate_is_monotone_over_fine_temperature_grid() -> None:
    values = hourly_harm_rate(np.linspace(0, 60, 601),
                              {"bands_c": [40, 45, 47], "hourly_rates": [0, 1, 3, 8]})
    assert np.all(np.diff(values) >= 0)
    assert hourly_harm_rate(np.array([39.9, 40, 44.9, 45, 46.9, 47])).tolist() == [0, 1, 1, 3, 3, 8]


def test_tanker_capacity_person_days() -> None:
    assert person_days_per_load({"tanker_capacity_litres": 4236, "litres_per_person_day": 55}) == pytest.approx(77, abs=0.05)


def test_diurnal_curve_peaks_at_three_pm_and_matches_extrema_for_arrays() -> None:
    hours = np.arange(24)
    temperatures = hourly_temperature(45, 12, hours)
    assert int(np.argmax(temperatures)) == 15
    assert temperatures[15] == pytest.approx(45)
    assert temperatures[3] == pytest.approx(33)


def test_monthly_range_groups_by_time_month() -> None:
    import xarray as xr

    times = np.array(["2010-05-01", "2010-05-02", "2010-06-01"], dtype="datetime64[D]")
    maximum = xr.DataArray([40.0, 42.0, 45.0], dims="time", coords={"time": times})
    minimum = xr.DataArray([30.0, 28.0, 35.0], dims="time", coords={"time": times})
    found = monthly_diurnal_range(xr.Dataset({"tmax": maximum, "tmin": minimum}), [2010, 2010])
    assert found.sel(month=5).item() == pytest.approx(12.0)
    assert found.sel(month=6).item() == pytest.approx(10.0)


def test_unknown_population_is_flagged_and_kept_unknown() -> None:
    import pandas as pd

    result = demand_table(pd.DataFrame({"village_id": [1, 2], "population": [100, None]}), 2,
                          {"population_column_preference": ["population_worldpop", "population"],
                           "unknown_population_demand_weight": 1,
                           "litres_per_person_day": 55, "unmet_share_default": 1})
    assert result.population_known.tolist() == [True, False]
    assert result.population.iloc[1] is None or np.isnan(result.population.iloc[1])
    assert result.population_unknown_default_used.tolist() == [False, True]


def test_diurnal_error_summary_reports_per_hour_worst_error() -> None:
    from arrakis.harm.validation import diurnal_errors

    result = diurnal_errors(np.zeros(48), np.arange(48) * 0.1, np.tile(np.arange(24), 2))
    assert result["rmse_c"] > 0
    assert set(result["worst_error_by_hour_c"]) == {str(hour) for hour in range(24)}


def test_committed_geo_excerpt_village_schema() -> None:
    from pathlib import Path

    fixture = Path("handoff/geo_excerpt.gpkg")
    if not fixture.exists():
        pytest.skip("missing real fixture handoff/geo_excerpt.gpkg; run PR-05 Colab notebook")
    import geopandas as gpd

    villages = gpd.read_file(fixture, layer="villages")
    assert {"Vill_name", "population"}.issubset(villages.columns)
