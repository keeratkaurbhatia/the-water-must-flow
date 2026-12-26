from __future__ import annotations

from pathlib import Path
from datetime import date

import numpy as np
import pytest
import xarray as xr

from arrakis.ingest.era5 import (
    kelvin_to_celsius,
    missing_days,
    request_groups,
    wind_speed,
    write_zarr_store,
)
from arrakis.ingest.earth_engine import (
    build_real_excerpt,
    grid_alignment_report,
    hottest_day_slice,
    hottest_date,
    verification_report,
)
from arrakis.integrity.manifest import sha256_directory
from arrakis.ingest.source import select_source

FIXTURE = Path("handoff/era5_excerpt.zarr")


def test_kelvin_conversion_is_correct() -> None:
    assert kelvin_to_celsius(300.0) == pytest.approx(26.85)


def test_wind_speed_uses_daily_mean_components() -> None:
    assert wind_speed(3.0, 4.0) == pytest.approx(5.0)


def test_missing_day_detector_uses_small_arithmetic_calendar() -> None:
    times = np.array(["2020-03-01", "2020-03-03"], dtype="datetime64[D]")
    assert missing_days(times, 2020, 3, 3, 1, 3) == ["2020-03-02"]


def test_request_groups_have_valid_dates_within_configured_window() -> None:
    from datetime import date

    for year in range(2010, 2027):
        covered = set()
        window = {"start_month": 2, "start_day": 15, "end_month": 7, "end_day": 15}
        for months, days in request_groups(year, window):
            for month in months:
                for day in days:
                    current = date(year, int(month), int(day))
                    assert date(year, 2, 15) <= current <= date(year, 7, 15)
                    covered.add(current)
        expected = {
            date(year, month, day)
            for month, start, end in ((2, 15, 29 if year % 4 == 0 and (year % 100 != 0 or year % 400 == 0) else 28),
                                      (3, 1, 31), (4, 1, 30), (5, 1, 31), (6, 1, 30), (7, 1, 15))
            for day in range(start, end + 1)
        }
        assert covered == expected


def test_earth_engine_grid_alignment_reports_arithmetic_native_grid() -> None:
    latitude = 29.45 - 0.1 * np.arange(50)
    longitude = 69.55 + 0.1 * np.arange(50)
    report = grid_alignment_report(
        latitude,
        longitude,
        {
            "expected_step": 0.1,
            "tolerance": 1e-6,
        },
        {"north": 29.5, "south": 24.5, "west": 69.5, "east": 74.5},
    )
    assert report["n_lat"] == 50
    assert report["n_lon"] == 50
    assert report["uniform"] is True
    assert report["spacing_ok"] is True
    assert report["inside_box"] is True


def test_zarr_store_writer_rechunks_irregular_time_chunks(tmp_path: Path) -> None:
    values = np.arange(10 * 2 * 3).reshape(10, 2, 3)
    dataset = xr.Dataset(
        {"value": (("time", "latitude", "longitude"), values)},
        coords={"time": np.arange(10), "latitude": [25.0, 25.1], "longitude": [70.0, 70.1, 70.2]},
    ).chunk({"time": (3, 2, 3, 2), "latitude": -1, "longitude": -1})
    destination = tmp_path / "uniform.zarr"

    written = write_zarr_store(
        dataset,
        destination,
        {"time": 4, "latitude": -1, "longitude": -1},
    )
    reopened = xr.open_zarr(written)

    np.testing.assert_array_equal(reopened["value"].values, values)
    assert reopened.sizes == dataset.sizes


def test_lazy_zarr_excerpt_hottest_day_and_verification_checks(tmp_path: Path) -> None:
    times = np.arange(np.datetime64("2020-03-01"), np.datetime64("2020-07-01"))
    base = (np.arange(times.size * 2 * 3).reshape(times.size, 2, 3) % 30) + 20
    outputs = {
        "tmax": base,
        "tmin": base - 8,
        "tmean": base - 4,
        "dewpoint": base - 10,
        "soil_water_l1": base / 100,
        "u10_mean": base / 10,
        "v10_mean": base / 20,
        "wind_speed": np.sqrt((base / 10) ** 2 + (base / 20) ** 2),
    }
    dataset = xr.Dataset(
        {name: (("time", "latitude", "longitude"), data) for name, data in outputs.items()},
        coords={
            "time": times,
            "latitude": [29.4, 29.3],
            "longitude": [69.6, 69.7, 69.8],
        },
    ).chunk({"time": (40, 30, 52), "latitude": -1, "longitude": -1})
    store = write_zarr_store(
        dataset,
        tmp_path / "lazy-era5.zarr",
        {"time": 32, "latitude": -1, "longitude": -1},
    )
    lazy = xr.open_zarr(store)
    config = {
        "start_year": 2020,
        "end_year": 2020,
        "variables": [{"output": name} for name in outputs if name != "wind_speed"],
        "coverage_window": {
            "start_month": 3,
            "start_day": 1,
            "end_month": 6,
            "end_day": 30,
        },
        "grid": {"expected_step": 0.1, "tolerance": 1e-6},
        "study_box": {"north": 29.5, "south": 24.5, "west": 69.5, "east": 74.5},
    }

    excerpt, hot_date = build_real_excerpt(lazy, days=5, latitude_cells=2, longitude_cells=3)
    map_slice, map_date = hottest_day_slice(lazy, hot_date)
    hourly = xr.Dataset(
        {"temperature_2m": (("time", "latitude", "longitude"), np.ones((1464, 2, 3)))},
        coords={"time": np.arange(1464), "latitude": [29.4, 29.3], "longitude": [69.6, 69.7, 69.8]},
    ).chunk({"time": (500, 500, 464), "latitude": -1, "longitude": -1})
    report = verification_report(lazy, hourly, config, manifest_ok=True, map_saved=True)

    assert hottest_date(lazy) == hot_date
    assert np.datetime64(hot_date) in times
    assert map_date == hot_date
    assert map_slice.sizes == {"latitude": 2, "longitude": 3}
    assert not hasattr(map_slice.data, "compute")
    assert excerpt.sizes == {"time": 5, "latitude": 2, "longitude": 3}
    assert all(check["pass"] for check in report["checks"])


def test_source_selector_returns_configured_ee_or_cds_branch() -> None:
    ee_branch = object()
    cds_branch = object()
    assert select_source("ee", ee_branch, cds_branch) is ee_branch
    assert select_source("cds", ee_branch, cds_branch) is cds_branch


def test_directory_digest_is_deterministic_and_content_sensitive(tmp_path: Path) -> None:
    (tmp_path / "b").write_bytes(b"two")
    (tmp_path / "a").write_bytes(b"one")
    digest = sha256_directory(tmp_path)
    assert digest == sha256_directory(tmp_path)
    (tmp_path / "a").write_bytes(b"changed")
    assert digest != sha256_directory(tmp_path)


def test_real_era5_fixture_schema_and_missing_day_check() -> None:
    if not FIXTURE.exists():
        pytest.skip("missing real fixture handoff/era5_excerpt.zarr; run the PR-04 Colab notebook")
    dataset = xr.open_zarr(FIXTURE)
    try:
        assert {"time", "latitude", "longitude"}.issubset(dataset.dims)
        assert {
            "tmax",
            "tmin",
            "tmean",
            "dewpoint",
            "soil_water_l1",
            "u10_mean",
            "v10_mean",
            "wind_speed",
        }.issubset(dataset.data_vars)
        assert dataset["tmax"].attrs.get("units") in {"degC", "C", "°C"}

        times = dataset.time.values
        assert len(times) == 5
        assert np.all(np.diff(times.astype("datetime64[D]")) == np.timedelta64(1, "D"))
        first = np.datetime_as_string(times[0].astype("datetime64[D]"), unit="D")
        last = np.datetime_as_string(times[-1].astype("datetime64[D]"), unit="D")
        first_date = date.fromisoformat(first)
        last_date = date.fromisoformat(last)
        absent = missing_days(
            np.delete(times, 2),
            first_date.year,
            first_date.month,
            last_date.month,
            first_date.day,
            last_date.day,
        )
        assert absent == [np.datetime_as_string(times[2].astype("datetime64[D]"), unit="D")]
    finally:
        dataset.close()
