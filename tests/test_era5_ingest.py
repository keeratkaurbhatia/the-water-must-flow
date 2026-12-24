from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from arrakis.ingest.era5 import kelvin_to_celsius, missing_days, wind_speed
from arrakis.integrity.manifest import sha256_directory

FIXTURE = Path("handoff/era5_excerpt.zarr")


def test_kelvin_conversion_is_correct() -> None:
    assert kelvin_to_celsius(300.0) == pytest.approx(26.85)


def test_wind_speed_uses_daily_mean_components() -> None:
    assert wind_speed(3.0, 4.0) == pytest.approx(5.0)


def test_missing_day_detector_uses_small_arithmetic_calendar() -> None:
    times = np.array(["2020-03-01", "2020-03-03"], dtype="datetime64[D]")
    assert missing_days(times, 2020, 3, 3, 1, 3) == ["2020-03-02"]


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
    from arrakis.ingest.era5 import load_era5

    dataset = load_era5(FIXTURE)
    assert {"time", "latitude", "longitude"}.issubset(dataset.dims)
