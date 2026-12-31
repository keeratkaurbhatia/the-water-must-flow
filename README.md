# The Water Must Flow

Heat-wave water relief for Rajasthan, verified on real data.

This is a retrospective, real-data decision-support prototype, not an operational emergency tool.

## Problem
Extreme heat raises water demand while travel itself exposes crews to heat. This
retrospective Western Rajasthan replay joins ERA5-Land temperatures, village demand
estimates and a road graph to compare forecasts, trips and tanker assignments.

## Architecture
```mermaid
flowchart LR
  EE[ERA5-Land via Earth Engine] --> M[Manifest-verified local data]
  OSM[OSM roads and villages] --> M
  M --> F[Forecast and intervals]
  F --> R[Heat-aware route cache]
  R --> D[Dispatch planner]
  D --> API[Audited API]
  API --> WEB[Replay dashboard and Mentat]
```

## Results
Run `& .\.venv\Scripts\python.exe tools/build_readme_results.py` to refresh this table.
Missing report values appear as NOT MEASURED.

<!-- RESULTS START -->
| Measure | Result |
|---|---:|
| 2025 nominal 90% interval coverage | 0.807 |
| 2026 route path gain beyond timing | 0.000 |
| PR-05b population coverage | 1.000 |
<!-- RESULTS END -->

## Data sources and licences

The Rajasthan map underlay is derived from the [Survey of India village boundary data](https://surveyofindia.gov.in/pages/village-boundary-data-base-of-entire-india). It is a simplified visual backdrop; the source archive and its provenance are recorded in `data/MANIFEST.json`.
ERA5-Land is provided by [ECMWF/Copernicus through Google Earth Engine](https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_DAILY_AGGR).
Road and village context uses [OpenStreetMap data (ODbL)](https://www.openstreetmap.org/copyright).
The [Census of India](https://censusindia.gov.in/) table is used where its identifiers match;
the modelled population layer is [WorldPop 2020](https://developers.google.com/earth-engine/datasets/catalog/WorldPop_GP_100m_pop), not an observed count.
Mentat can use Gemini with a user-supplied key; without one it uses verified recordings or templates.
See [CREDITS.md](CREDITS.md) for the photograph, map and font credits.

## Limitations
See [docs/limitations.md](docs/limitations.md) for the full limitations.
Heat-related harm rates are planning assumptions anchored on IMD thresholds, not medical findings. PR-05 village population is mostly unknown; unknown values remain flagged and any demand weight is an explicit planning assumption. PR-05b produces a separate WorldPop modelled 2020 estimate, not a Census count or a measured 2026 replay population. The cosine hourly temperature curve is an approximation until its optional comparison with the manifest-verified 2026 hourly ERA5-Land file is run.

## Population source
Only about 1% of PR-05 villages have OSM population tags. The boundary file uses LGD codes while the Census 2011 table uses Census codes, so that join did not attach population. The full village table also has duplicate or null `Vill_LGD` values; PR-05b joins polygons by the retained source `OBJECTID` and verifies that key is unique. Run `notebooks/02b_village_population.ipynb` in Colab to sum the [WorldPop 2020 100 m model](https://developers.google.com/earth-engine/datasets/catalog/WorldPop_GP_100m_pop) over each verified village polygon. The output table keeps `population_worldpop`, its polygon or centroid method, and `population_known` separate from the original OSM `population`. WorldPop is a modelled 2020 estimate, not Census or observed 2026 population; null remains unknown and zero is a valid modelled value. The requested WorldPop collection is deprecated in the Earth Engine catalog; the notebook fails if its 2020 India image is unavailable.

## How to reproduce
To package and launch an already prepared local replay (no `make` required):

```powershell
& .\.venv\Scripts\python.exe tools/build_readme_results.py
& .\.venv\Scripts\python.exe tools/make_bundle.py --output handoff/arrakis_demo_bundle.zip
& .\.venv\Scripts\python.exe tools/run_demo.py handoff/arrakis_demo_bundle.zip
```

On Windows PowerShell, use the project venv directly; GNU Make is optional:

```powershell
& .\.venv\Scripts\python.exe -m pip install -e '.[dev]'
& .\.venv\Scripts\python.exe -m ruff check engine tests tools
& .\.venv\Scripts\python.exe tools/check_notebooks.py
& .\.venv\Scripts\python.exe -m pytest --cov=arrakis.integrity
& .\.venv\Scripts\python.exe -m pytest --cov=arrakis.integrity --fail-on-skip
& .\.venv\Scripts\python.exe -m pytest --fail-on-skip -q
& .\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
& .\.venv\Scripts\python.exe tools/export_openapi.py
```

PR-11 runs in Colab via `notebooks/08_router_ablation.ipynb`. It builds a separate
major-road graph from the manifest-verified OSM PBF, runs 10 real depot-village
pairs on three issue dates, then checkpoints the API route cache. The candidate
search approximates time-dependent risk at free-flow arrival hours; the final
CVaR score uses each edge's true arrival time. The benchmark prints real times
against the two-second search and 90-second plan targets:

```powershell
& .\.venv\Scripts\python.exe -m pip install -e '.[data,geo,forecast,routing]'
$pair = (Get-Content reports/pr11_summary.json -Raw | ConvertFrom-Json).rows[0]
& .\.venv\Scripts\python.exe tools/bench_route.py --rates X:\arrakis\pr11\rates_2026-05-27.npy --rates-manifest X:\arrakis\pr11\rates_2026-05-27_manifest.json --graph X:\arrakis\pr11\roads_graph_major.npz --graph-manifest X:\arrakis\pr11\roads_graph_major_manifest.json --origin $pair.origin --destination $pair.destination
```

Use the paths where Drive is mounted locally. The notebook stops after any plan
over 90 seconds and saves each completed pair. In Colab, the plain command
`python tools/precompute_routes.py` resumes the 4-depot, 10-village, 10-day
cache; on Windows use `& .\.venv\Scripts\python.exe tools/precompute_routes.py --drive-root X:\arrakis`.

PR-12 evaluates verified replay inputs without `make`. On Windows, after copying
the PR-11 route cache to Drive, run `& .\.venv\Scripts\python.exe tools/eval_dispatch.py --drive-root X:\arrakis`
from the repository root, replacing `X:\arrakis` with your mounted Drive path.
The Colab wrapper is `notebooks/09_dispatch_eval.ipynb`. The evaluator checkpoints
each completed issue day on Drive and writes `reports/pr12_summary.json` and
`reports/dispatch_eval.md`; it reports negative comparisons without changing targets.
To refresh the explicit comparison from an existing manifest-verified summary
without rerunning routes, use `& .\.venv\Scripts\python.exe tools/refresh_dispatch_interpretation.py`.
The heat-need tie evaluation uses `& .\.venv\Scripts\python.exe tools/eval_dispatch.py --drive-root X:\arrakis --run-id heat_need_tie_v3`;
it writes separate checkpoints and reports, preserving both earlier real runs.
Requests outside its manifest-verified cache raise `NotPrecomputed`.

PR-13's local replay API requires the verified Drive files listed in
[docs/data_bundle.md](docs/data_bundle.md). Keep `config/api.yaml` in `mock` mode for
web development. After the bundle check and replay precompute pass, set `mode: real`
there and start the same API. The real route cache contains only its optimized
variant; unavailable routes return 404. The dispatch evaluation remains exploratory:
its latest replay had equal delivered person-days and higher realised route harm
than the nearest-fastest baseline, so the API does not claim a safety improvement.
PowerShell commands from the repository root (no `make` required):

```powershell
& .\.venv\Scripts\python.exe -m pip install -e '.[dev,data,geo,forecast,routing]'
& .\.venv\Scripts\python.exe tools/check_bundle.py --before-precompute
& .\.venv\Scripts\python.exe tools/precompute.py
& .\.venv\Scripts\python.exe tools/check_bundle.py
$env:ARRAKIS_API_MODE = "real"
& .\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
& .\.venv\Scripts\python.exe tools/scripted_session.py
& .\.venv\Scripts\python.exe tools/latency_check.py
```

`tools/scripted_session.py` and `tools/latency_check.py` require the real bundle;
they select real mode for their own process. `npm run gen:types` in `web/` regenerates
the strict TypeScript client after API schema edits.

PR-14 adds Mentat to `POST /mentat/chat`. Run `notebooks/10_mentat_record.ipynb`
in Colab with a `GEMINI_API_KEY` secret to record real model turns, then install its
small handoff and manifest patch for offline replay. Without a key or a matching
recording, the response says `template mode`. Missing backtest outcomes are stated
as unavailable. No key or transcript is committed. Plain PowerShell commands:

```powershell
& .\.venv\Scripts\python.exe -m pip install -e '.[dev,data,geo,forecast,routing,mentat]'
& .\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
& .\.venv\Scripts\python.exe tools/check_notebooks.py
& .\.venv\Scripts\python.exe -m ruff check engine tests tools api
& .\.venv\Scripts\python.exe -m pytest --fail-on-skip -q
```

The final test command needs the Colab transcript handoff and the verified local
replay bundle; until then the real transcript replay test names the missing fixture.
The original Python search took 23.47 seconds on a 429,933-node corridor;
the reduced two-pass search requires a new real benchmark before any speed claim.
The nominal PR-09 90% intervals covered 80.74% on 2025, so
scenario tail estimates are exploratory and should not be presented as calibrated
safety bounds. The `reproduce`, `demo`, `video`, and `deck` Make targets remain
placeholders; they have no runnable plain-command equivalent yet.

## ERA5-Land
ERA5-Land is a reanalysis product, not station observation. Daily statistics are updated with a delay of about 6 days. Google Earth Engine is the default source because a tiny CDS request waited five hours and the full CDS batch would require 476 sequential requests; Earth Engine hosts Google-computed daily UTC aggregates from the hourly ERA5-Land data. CDS remains available by setting `source: cds` in `config/era5.yaml`. This project deliberately starts in 2010 rather than 2000 to fit the deadline; PR-06 normals will therefore use 2010 to 2020. If Xee cannot read the native grid, the documented fallback is per-year GeoTIFF exports with `ee.batch.Export`; that path is not implemented unless needed.

Unofficial fan-made tribute, not affiliated with Dune or its rights holders.

Image and font credits: see [CREDITS.md](CREDITS.md).
