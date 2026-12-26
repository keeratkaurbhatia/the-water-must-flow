# The Water Must Flow

Heat-wave water relief for Rajasthan, verified on real data.

This is a retrospective, real-data decision-support prototype, not an operational emergency tool.

## Problem
Placeholder.

## Architecture
Placeholder.

## Results
Placeholder.

## Data sources and licences
Placeholder.

## Limitations
Placeholder.

## How to reproduce
Run `make setup`, `make test`, and `make reproduce`.
Verify integrity with `arrakis verify`.
Run the mock API directly with `python -m uvicorn api.main:app --port 8000`.

## ERA5-Land
ERA5-Land is a reanalysis product, not station observation. Daily statistics are updated with a delay of about 6 days. Google Earth Engine is the default source because a tiny CDS request waited five hours and the full CDS batch would require 476 sequential requests; Earth Engine hosts Google-computed daily UTC aggregates from the hourly ERA5-Land data. CDS remains available by setting `source: cds` in `config/era5.yaml`. This project deliberately starts in 2010 rather than 2000 to fit the deadline; PR-06 normals will therefore use 2010 to 2020. If Xee cannot read the native grid, the documented fallback is per-year GeoTIFF exports with `ee.batch.Export`; that path is not implemented unless needed.

Unofficial fan-made tribute, not affiliated with Dune or its rights holders.

Image and font credits: see [CREDITS.md](CREDITS.md).
