from __future__ import annotations

import logging
import shutil
import time
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from arrakis.ingest.era5 import kelvin_to_celsius, prepare_store_dataset, wind_speed, write_zarr_store


def grid_alignment_report(
    latitude: Any,
    longitude: Any,
    grid: dict[str, Any],
    study_box: dict[str, float],
) -> dict[str, Any]:
    """Report measured grid edges, spacing uniformity, and study-box containment."""
    lat = _materialize_array(latitude).astype(float)
    lon = _materialize_array(longitude).astype(float)
    expected_step = float(grid["expected_step"])
    tolerance = float(grid["tolerance"])
    lat_steps = np.abs(np.diff(lat))
    lon_steps = np.abs(np.diff(lon))
    steps = np.concatenate((lat_steps, lon_steps))
    step = float(np.median(steps)) if steps.size else None
    uniform = bool(
        lat_steps.size
        and lon_steps.size
        and np.allclose(lat_steps, expected_step, atol=tolerance, rtol=0)
        and np.allclose(lon_steps, expected_step, atol=tolerance, rtol=0)
    )
    spacing_ok = step is not None and abs(step - expected_step) <= tolerance
    inside_box = bool(
        lat.size
        and lon.size
        and np.all((lat >= study_box["south"]) & (lat <= study_box["north"]))
        and np.all((lon >= study_box["west"]) & (lon <= study_box["east"]))
    )
    return {
        "n_lat": int(lat.size),
        "n_lon": int(lon.size),
        "lat_first": float(lat[0]) if lat.size else None,
        "lat_last": float(lat[-1]) if lat.size else None,
        "lon_first": float(lon[0]) if lon.size else None,
        "lon_last": float(lon[-1]) if lon.size else None,
        "step": step,
        "uniform": uniform,
        "spacing_ok": spacing_ok,
        "inside_box": inside_box,
        "latitude_min": float(lat.min()) if lat.size else None,
        "latitude_max": float(lat.max()) if lat.size else None,
        "longitude_min": float(lon.min()) if lon.size else None,
        "longitude_max": float(lon.max()) if lon.size else None,
    }


def _materialize_array(value: Any) -> np.ndarray:
    if hasattr(value, "compute"):
        value = value.compute()
    if hasattr(value, "values"):
        value = value.values
    return np.asarray(value)


def hottest_date(dataset: Any) -> str:
    """Return the date with the highest spatial-mean tmax, computing Dask reductions first."""
    mean_tmax = dataset["tmax"].mean(("latitude", "longitude")).compute()
    selected_time = mean_tmax.idxmax("time").compute()
    return str(np.asarray(selected_time.values).astype("datetime64[D]"))


def build_real_excerpt(
    dataset: Any, days: int = 5, latitude_cells: int = 6, longitude_cells: int = 6
) -> tuple[Any, str]:
    """Build and materialize a small real excerpt beginning on the hottest day."""
    hot_date = hottest_date(dataset)
    start = np.datetime64(hot_date)
    excerpt = dataset.sel(
        time=slice(start, start + np.timedelta64(days - 1, "D"))
    ).isel(latitude=slice(0, latitude_cells), longitude=slice(0, longitude_cells))
    return excerpt.load(), hot_date


def hottest_day_slice(dataset: Any, hot_date: str | None = None) -> tuple[Any, str]:
    """Select and materialize the hottest-day tmax raster for plotting."""
    selected_date = hot_date or hottest_date(dataset)
    return dataset["tmax"].sel(time=selected_date).load(), selected_date


def verification_report(
    dataset: Any,
    hourly_dataset: Any,
    config: dict[str, Any],
    manifest_ok: bool,
    map_saved: bool,
    hot_date: str | None = None,
) -> dict[str, Any]:
    """Run every notebook data check with explicit computation for lazy reductions."""
    from arrakis.ingest.era5 import missing_days

    checks: list[dict[str, Any]] = []

    def add(name: str, target: Any, measured: Any, passed: bool) -> None:
        checks.append({"check": name, "target": target, "measured": measured, "pass": bool(passed)})

    required = {item["output"] for item in config["variables"]} | {"wind_speed"}
    dimensions_ok = {"time", "latitude", "longitude"}.issubset(dataset.dims)
    add("dimensions", "time, latitude, longitude", dict(dataset.sizes), dimensions_ok)
    variables_ok = required.issubset(dataset.data_vars)
    add("variables", sorted(required), sorted(dataset.data_vars), variables_ok)

    grid = grid_alignment_report(
        dataset["latitude"], dataset["longitude"], config["grid"], config["study_box"]
    )
    grid_ok = grid["spacing_ok"] and grid["uniform"] and grid["inside_box"]
    add(
        "native grid",
        "spacing 0.1 within 1e-6, uniform, coordinates inside configured box",
        grid,
        grid_ok,
    )

    coverage = config["coverage_window"]
    coverage_ok = True
    for year in range(config["start_year"], config["end_year"] + 1):
        year_times = dataset.time.where(dataset.time.dt.year == year, drop=True).compute().values
        absent = missing_days(
            year_times,
            year,
            coverage["start_month"],
            coverage["end_month"],
            coverage["start_day"],
            coverage["end_day"],
        )
        if absent:
            coverage_ok = False
    add("Mar 1–Jun 30 coverage", f"all days {config['start_year']}–{config['end_year']}", coverage_ok, coverage_ok)

    minimum = dataset["tmax"].min().compute().item()
    maximum = dataset["tmax"].max().compute().item()
    range_ok = minimum >= 0 and maximum <= 55
    add("tmax range", "0..55 C", {"min": float(minimum), "max": float(maximum)}, range_ok)

    hourly_count = hourly_dataset[next(iter(hourly_dataset.data_vars))].sizes.get("time", 0)
    add(
        "hourly dimensions",
        "61 days x 24 hours (1464)",
        {"time_count": hourly_count, "days": hourly_count / 24},
        hourly_count == 61 * 24,
    )
    add("manifest checksums", "match stores", manifest_ok, manifest_ok)
    selected_date = hot_date or hottest_date(dataset)
    add("hottest-day map", "saved to reports/pr04_hottest_day.png", map_saved, map_saved)
    return {"checks": checks, "grid": grid, "hot_date": selected_date}


def _normalize_spatial_dims(dataset: Any) -> Any:
    aliases = {
        "latitude": ("latitude", "lat", "y", "Y"),
        "longitude": ("longitude", "lon", "x", "X"),
    }
    result = dataset
    for target, candidates in aliases.items():
        if target not in result.dims:
            source = next((name for name in candidates if name in result.dims), None)
            if source is None:
                raise ValueError(f"Earth Engine Xarray result has no {target} dimension")
            result = result.rename({source: target})
        if target not in result.coords:
            source_coord = next((name for name in candidates if name in result.coords), None)
            if source_coord is not None and source_coord != target:
                result = result.rename({source_coord: target})
    return result


def _area(config: dict[str, Any], ee: Any) -> Any:
    box = config["study_box"]
    return ee.Geometry.Rectangle(
        [box["west"], box["south"], box["east"], box["north"]],
        proj="EPSG:4326",
        geodesic=False,
    )


def _daily_collection(config: dict[str, Any], year: int, ee: Any) -> tuple[Any, Any]:
    settings = config["earth_engine"]
    window = config["date_window"]
    start = date(year, window["start_month"], window["start_day"])
    end = date(year, window["end_month"], window["end_day"]) + timedelta(days=1)
    geometry = _area(config, ee)
    bands = settings["bands"]
    collection = (
        ee.ImageCollection(settings["daily_collection"])
        .filterDate(start.isoformat(), end.isoformat())
        .filterBounds(geometry)
        .select(list(bands.values()), list(bands.keys()))
    )
    return collection, geometry


def _to_canonical_daily(dataset: Any, config: dict[str, Any]) -> Any:
    result = _normalize_spatial_dims(dataset)
    outputs = [item["output"] for item in config["variables"]]
    result = result[outputs].transpose("time", "latitude", "longitude")
    for variable in config["variables"]:
        name = variable["output"]
        if variable["unit"] == "Celsius":
            result[name] = kelvin_to_celsius(result[name])
            result[name].attrs["units"] = "degC"
        else:
            result[name].attrs["units"] = variable["unit"]
    return result


def ingest_earth_engine(
    config: dict[str, Any], drive_root: str | Path, project: str
) -> tuple[Path, Path]:
    """Read native-grid yearly ERA5-Land collections and checkpoint them to Drive."""
    import ee
    import xarray as xr

    root = Path(drive_root)
    root.mkdir(parents=True, exist_ok=True)
    checkpoint_dir = root / "ee_year_checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    if not ee.data.is_initialized():
        ee.Initialize(project=project, opt_url="https://earthengine-highvolume.googleapis.com")

    year_paths = []
    for year in range(config["start_year"], config["end_year"] + 1):
        checkpoint = checkpoint_dir / f"era5_{year}.zarr"
        if not checkpoint.exists():
            started = time.monotonic()
            logging.info("Earth Engine daily year start year=%s", year)
            collection, geometry = _daily_collection(config, year, ee)
            projection = collection.first().select(0).projection()
            yearly = xr.open_dataset(
                collection,
                engine="ee",
                projection=projection,
                geometry=geometry,
            )
            yearly = _to_canonical_daily(yearly, config).load()
            temporary = checkpoint_dir / f"era5_{year}.partial.zarr"
            if temporary.exists():
                shutil.rmtree(temporary)
            write_zarr_store(yearly, temporary, config["store_chunks"])
            temporary.rename(checkpoint)
            yearly.close()
            logging.info(
                "Earth Engine daily year complete year=%s seconds=%.1f",
                year,
                time.monotonic() - started,
            )
        else:
            logging.info("Earth Engine daily year checkpoint found year=%s", year)
        year_paths.append(checkpoint)

    annual = [xr.open_zarr(path) for path in year_paths]
    combined = xr.concat(annual, dim="time").sortby("time")
    combined["wind_speed"] = wind_speed(combined["u10_mean"], combined["v10_mean"])
    combined["wind_speed"].attrs["units"] = "m s-1"
    store = root / "era5_daily.zarr"
    temporary_store = root / "era5_daily.partial.zarr"
    if temporary_store.exists():
        shutil.rmtree(temporary_store)
    write_zarr_store(combined, temporary_store, config["store_chunks"])
    if store.exists():
        shutil.rmtree(store)
    temporary_store.rename(store)
    for dataset in annual:
        dataset.close()
    combined.close()

    hourly = _download_hourly_earth_engine(config, root, ee, xr)
    return store, hourly


def _download_hourly_earth_engine(
    config: dict[str, Any], root: Path, ee: Any, xr: Any
) -> Path:
    settings = config["earth_engine"]
    window = config["hourly_window"]
    target = root / "era5_hourly_2026-05-01_2026-06-30.nc"
    if target.exists():
        return target
    start = date.fromisoformat(window["start"])
    end = date.fromisoformat(window["end"]) + timedelta(days=1)
    geometry = _area(config, ee)
    collection = (
        ee.ImageCollection(settings["hourly_collection"])
        .filterDate(start.isoformat(), end.isoformat())
        .filterBounds(geometry)
        .select([settings["hourly_temperature_band"]], ["temperature_2m"])
    )
    projection = collection.first().select(0).projection()
    dataset = xr.open_dataset(
        collection,
        engine="ee",
        projection=projection,
        geometry=geometry,
    )
    dataset = _normalize_spatial_dims(dataset)
    dataset = dataset.transpose("time", "latitude", "longitude")
    dataset["temperature_2m"] = kelvin_to_celsius(dataset["temperature_2m"])
    dataset["temperature_2m"].attrs["units"] = "degC"
    temporary = root / "era5_hourly.partial.nc"
    prepare_store_dataset(dataset, config["store_chunks"]).to_netcdf(temporary)
    temporary.replace(target)
    dataset.close()
    return target
