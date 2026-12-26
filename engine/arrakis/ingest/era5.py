from __future__ import annotations

import calendar
import logging
import time
from pathlib import Path
from typing import Any

import yaml

from arrakis.integrity.manifest import load_verified

CONFIG_PATH = Path("config/era5.yaml")


def request_groups(year: int, window: dict[str, int]) -> list[tuple[list[str], list[str]]]:
    """Group configured dates by day set so each request has only valid calendar dates."""
    grouped: dict[tuple[str, ...], list[str]] = {}
    month = window["start_month"]
    while month <= window["end_month"]:
        first = window["start_day"] if month == window["start_month"] else 1
        last = window["end_day"] if month == window["end_month"] else calendar.monthrange(year, month)[1]
        days = tuple(f"{day:02d}" for day in range(first, last + 1))
        grouped.setdefault(days, []).append(f"{month:02d}")
        month += 1
    return [(months, list(days)) for days, months in grouped.items()]


def kelvin_to_celsius(values: Any) -> Any:
    return values - 273.15


def wind_speed(u: Any, v: Any) -> Any:
    return (u**2 + v**2) ** 0.5


def prepare_store_dataset(dataset: Any, chunks: dict[str, int]) -> Any:
    """Rechunk a dataset and remove backend chunk metadata before writing a store."""
    applicable_chunks = {name: size for name, size in chunks.items() if name in dataset.dims}
    prepared = dataset.chunk(applicable_chunks)
    for name in prepared.variables:
        prepared[name].encoding.pop("chunks", None)
        prepared[name].encoding.pop("preferred_chunks", None)
    return prepared


def write_zarr_store(dataset: Any, destination: str | Path, chunks: dict[str, int]) -> Path:
    """Write a uniformly chunked Zarr store and return its destination."""
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    prepare_store_dataset(dataset, chunks).to_zarr(output, mode="w")
    return output


def missing_days(
    times: Any, year: int, start_month: int = 3, end_month: int = 6, start_day: int = 1, end_day: int = 31
) -> list[str]:
    expected = {
        f"{year}-{month:02d}-{day:02d}"
        for month in range(start_month, end_month + 1)
        for day in range(1, 32)
        if _valid_day(year, month, day)
        and (month != start_month or day >= start_day)
        and (month != end_month or day <= end_day)
    }
    present = {str(value)[:10] for value in times}
    return sorted(expected - present)


def _valid_day(year: int, month: int, day: int) -> bool:
    from datetime import date

    try:
        date(year, month, day)
        return True
    except ValueError:
        return False


def download_checkpoints(config: dict[str, Any], root: str | Path, api_key: str) -> list[Path]:
    """Download one daily variable/year per task, resuming from existing Drive files."""
    import cdsapi

    root_path = Path(root)
    checkpoint_dir = root_path / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for year in range(config["start_year"], config["end_year"] + 1):
        for variable in config["variables"]:
            for months, _days in request_groups(year, config["date_window"]):
                label = "-".join(months)
                output = checkpoint_dir / f"{variable['output']}_{year}_{label}.nc"
                if not output.exists():
                    jobs.append((year, variable, months, _days, output))

    def request(job: tuple[int, dict[str, Any], list[str], list[str], Path]) -> Path:
        year, variable, months, days, output = job
        client = cdsapi.Client(url=config["cds_api_url"], key=api_key)
        request_fields = config["request_fields"]
        request = {
            "variable": [variable["name"]], "year": str(year),
            "month": months,
            "day": days,
            "area": [config["study_box"]["north"], config["study_box"]["west"], config["study_box"]["south"], config["study_box"]["east"]],
            "daily_statistic": variable["statistic"], "time_zone": config["timezone"],
            "data_format": "netcdf", "frequency": config["frequency"],
        }
        request = {key: request[key] for key in request_fields}
        started = time.monotonic()
        logging.info("queue start year=%s variable=%s", year, variable["output"])
        client.retrieve(config["daily_dataset"], request, str(output))
        logging.info("download complete year=%s variable=%s seconds=%.1f", year, variable["output"], time.monotonic() - started)
        return output

    outputs = [
        checkpoint_dir / f"{variable['output']}_{year}_{'-'.join(months)}.nc"
        for year in range(config["start_year"], config["end_year"] + 1)
        for variable in config["variables"]
        for months, _days in request_groups(year, config["date_window"])
    ]
    for job in jobs:
        request(job)
    return outputs


def build_daily_store(config: dict[str, Any], checkpoints: list[Path], destination: str | Path) -> Path:
    """Merge completed single-variable requests, convert temperatures, and write one Zarr store."""
    import xarray as xr

    pieces: dict[str, list[Any]] = {item["output"]: [] for item in config["variables"]}
    for variable in config["variables"]:
        for year in range(config["start_year"], config["end_year"] + 1):
            for months, _days in request_groups(year, config["date_window"]):
                label = "-".join(months)
                file_path = next(path for path in checkpoints if path.name == f"{variable['output']}_{year}_{label}.nc")
                opened = xr.open_dataset(file_path)
                data_name = next(iter(opened.data_vars))
                data = opened[data_name].rename(variable["output"])
                if variable["unit"] == "Celsius":
                    data = kelvin_to_celsius(data)
                    data.attrs["units"] = "degC"
                pieces[variable["output"]].append(data)
    combined = xr.merge([xr.concat(items, dim="time").sortby("time").to_dataset(name=name) for name, items in pieces.items()])
    combined["wind_speed"] = wind_speed(combined["u10_mean"], combined["v10_mean"])
    combined["wind_speed"].attrs["units"] = "m s-1"
    output = Path(destination)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_zarr_store(combined, output, config["store_chunks"])
    return output


def download_hourly(config: dict[str, Any], destination: str | Path, api_key: str) -> Path:
    """Download the requested 61-day hourly 2 m temperature NetCDF file."""
    import cdsapi

    window = config["hourly_window"]
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        import xarray as xr

        month_files = []
        for month, last_day in (("05", 31), ("06", 30)):
            checkpoint = target.with_name(f"{target.stem}_{month}.nc")
            if not checkpoint.exists():
                request = {
                    "variable": window["variable"], "year": "2026", "month": [month],
                    "day": [f"{day:02d}" for day in range(1, last_day + 1)],
                    "time": [f"{hour:02d}:00" for hour in range(24)],
                    "area": [config["study_box"]["north"], config["study_box"]["west"], config["study_box"]["south"], config["study_box"]["east"]],
                    "data_format": "netcdf", "download_format": "unarchived",
                }
                request = {key: request[key] for key in config["hourly_request_fields"]}
                cdsapi.Client(url=config["cds_api_url"], key=api_key).retrieve(config["hourly_dataset"], request).download(str(checkpoint))
            month_files.append(checkpoint)
        monthly = [xr.open_dataset(file_path) for file_path in month_files]
        time_dimension = "valid_time" if "valid_time" in monthly[0].dims else "time"
        joined = xr.concat(monthly, dim=time_dimension)
        if time_dimension != "time":
            joined = joined.rename({time_dimension: "time"})
        prepare_store_dataset(joined, config["store_chunks"]).to_netcdf(target)
    return target


def load_era5(path: str | Path, manifest_path: str | Path | None = None):
    import xarray as xr

    verified = load_verified(path) if manifest_path is None else load_verified(path, manifest_path)
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    dataset = xr.open_zarr(verified)
    required = {item["output"] for item in config["variables"]} | {"wind_speed"}
    if not {"time", "latitude", "longitude"}.issubset(dataset.dims):
        raise ValueError("ERA5-Land store must have time, latitude, and longitude dimensions")
    if not required.issubset(dataset.data_vars):
        raise ValueError(f"ERA5-Land store missing variables: {sorted(required - set(dataset.data_vars))}")
    for variable in config["variables"]:
        if variable["unit"] == "Celsius" and dataset[variable["output"]].attrs.get("units") not in {"C", "degC", "°C"}:
            raise ValueError(f"{variable['output']} must be in Celsius")
    for year in range(config["start_year"], config["end_year"] + 1):
        selected = dataset.time.dt.year == year
        year_times = dataset.time.where(selected, drop=True).compute().values
        missing = missing_days(year_times, year)
        if missing:
            raise ValueError(f"ERA5-Land year {year} missing day {missing[0]}")
    return dataset
