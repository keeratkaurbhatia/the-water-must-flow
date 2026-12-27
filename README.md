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
Heat-related harm rates are planning assumptions anchored on IMD thresholds, not medical findings. Village population is mostly unknown; unknown values remain flagged and any demand weight is an explicit planning assumption. The cosine hourly temperature curve is an approximation until its optional comparison with the manifest-verified 2026 hourly ERA5-Land file is run.

## Population source
Village population is mostly null (only about 1% attached from OSM tags). Null means unknown, never zero. Any later WorldPop column is a modelled 2020 estimate, not Census data, and does not represent the 2026 replay population. Boundary LGD codes did not match Census 2011 village codes; OSM values remain separate.

## How to reproduce
Run `make setup`, `make test`, and `make reproduce`.
Verify integrity with `arrakis verify`.
Run the mock API directly with `python -m uvicorn api.main:app --port 8000`.

## ERA5-Land
ERA5-Land is a reanalysis product, not station observation. Daily statistics are updated with a delay of about 6 days. Google Earth Engine is the default source because a tiny CDS request waited five hours and the full CDS batch would require 476 sequential requests; Earth Engine hosts Google-computed daily UTC aggregates from the hourly ERA5-Land data. CDS remains available by setting `source: cds` in `config/era5.yaml`. This project deliberately starts in 2010 rather than 2000 to fit the deadline; PR-06 normals will therefore use 2010 to 2020. If Xee cannot read the native grid, the documented fallback is per-year GeoTIFF exports with `ee.batch.Export`; that path is not implemented unless needed.

Unofficial fan-made tribute, not affiliated with Dune or its rights holders.

Image and font credits: see [CREDITS.md](CREDITS.md).
