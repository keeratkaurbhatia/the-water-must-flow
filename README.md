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
ERA5-Land is a reanalysis product, not station observation. Daily statistics are updated with a delay of about 6 days, and CDS requests can wait hours while shared queues process them. This project deliberately starts in 2010 rather than 2000 to fit the deadline; PR-06 normals will therefore use 2010 to 2020. If the CDS request is rejected, paste the working request from the dataset Download page into `config/era5.yaml`. The Earth Engine ERA5-Land daily aggregate is a documented fallback, not implemented here.

Unofficial fan-made tribute, not affiliated with Dune or its rights holders.
