<div align="center">

<h1>The Water Must Flow</h1>

<p><i>Arrakis is fiction. The Thar is not.</i></p>

<p><b>Heat-wave relief logistics for Rajasthan's Thar districts</b></p>

<p>
  <img src="https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript"/>
  <img src="https://img.shields.io/badge/React-087EA4?style=flat-square&logo=react&logoColor=white" alt="React"/>
  <img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/LightGBM-578C36?style=flat-square" alt="LightGBM"/>
  <img src="https://img.shields.io/badge/SciPy-8CAAE6?style=flat-square&logo=scipy&logoColor=white" alt="SciPy"/>
  <img src="https://img.shields.io/badge/MapLibre-396CB2?style=flat-square" alt="MapLibre"/>
  <img src="https://img.shields.io/badge/deck.gl-7144B7?style=flat-square" alt="deck.gl"/>
  <img src="https://img.shields.io/badge/Gemini-4285F4?style=flat-square&logo=googlegemini&logoColor=white" alt="Gemini"/>
  <img src="https://img.shields.io/badge/Pydantic-E92063?style=flat-square&logo=pydantic&logoColor=white" alt="Pydantic"/>
</p>

<p>
  <img src="https://img.shields.io/badge/Data-ERA5--Land-546E7A?style=flat-square" alt="ERA5-Land"/>
  <img src="https://img.shields.io/badge/OpenStreetMap-7EBC6F?style=flat-square&logo=openstreetmap&logoColor=white" alt="OpenStreetMap"/>
  <img src="https://img.shields.io/badge/Data-WorldPop-457B9D?style=flat-square" alt="WorldPop"/>
  <img src="https://img.shields.io/badge/Uncertainty-Conformal_Prediction-8064A2?style=flat-square" alt="Conformal Prediction"/>
  <img src="https://img.shields.io/badge/Risk-CVaR-B88646?style=flat-square" alt="CVaR"/>
  <img src="https://img.shields.io/badge/Audit-SHA--256_Hash_Chain-455A64?style=flat-square" alt="SHA-256"/>
</p>

<p>
  <img src="https://img.shields.io/badge/GitHub_Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white" alt="GitHub Actions"/>
  <img src="https://img.shields.io/badge/pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white" alt="pytest"/>
  <img src="https://img.shields.io/badge/Ruff-7059A6?style=flat-square&logo=ruff&logoColor=white" alt="Ruff"/>
  <img src="https://img.shields.io/badge/Google_Colab-D99100?style=flat-square&logo=googlecolab&logoColor=white" alt="Google Colab"/>
</p>

<p>
A real 2026 heat-wave window, replayed.<br/>
Forecasts, routes, and assignments are tied to data and reports.
</p>

<p>
Built for <a href="https://unstop.com/hackathons/dunesday-igdtuw-delhi-1843390"><b>Dunesday</b></a>,
IGDTUW, under Track 2.
</p>

<p>
<b>Team:</b> Bene Git-sserit<br/>
<b>Developer:</b> Keerat Kaur, IGDTUW
</p>

<p>
<a href="docs/submission.pdf"><b>Hackathon Submission &amp; Presentation (PDF)</b></a>
</p>

</div>

---

> This is a retrospective decision-support prototype, not a live emergency service. Heat scores are planning indexes, not health outcomes or medical advice.

## Demo

https://github.com/user-attachments/assets/4a69c235-52bf-44e4-b39f-cb63c86693cb

## The problem

During extreme heat, relief teams must decide **when a tanker should leave, which road it should take, and which village should receive water first**. The decisions interact: a shorter trip may cross hotter hours, forecasts are uncertain, and a limited fleet cannot meet every village's demand.

The dashboard brings these choices into one replay. Select a date, inspect a village or grid point, review its heat risk, choose a depot and fleet size, and inspect the resulting plan. Forecast intervals, planning assumptions, and audit records help users understand why a result appears and what evidence it depends on.

## What it does

- Replays the **May 20–29, 2026** heat-wave window.
- Displays grid-cell heat-wave probability and forecast temperature intervals.
- Estimates hourly heat exposure along cached road trips.
- Ranks village need using estimated unmet water demand and heat-wave probability.
- Assigns a configured tanker fleet and reports delivered person-days.
- Records API actions in a tamper-evident hash chain.
- Provides Mentat, a tool-using assistant with numeric grounding and Gemini, recorded, and template modes.

## Methods

### Forecast and heat-wave risk

ERA5-Land daily maximum temperature is compared with per-cell day-of-year normals from **2010–2020**. Heat-wave labels apply an IMD-style rule to grid cells and require two consecutive qualifying days; the label is recorded on the second day. This is a grid approximation, not an official IMD station or subdivision declaration.

LightGBM predicts daily maximum temperature for leads 1–3. Split conformal intervals use 2024 calibration residuals. Scenario planning samples whole residual-day maps to retain spatial patterns.

### Heat-aware routing with CVaR

Hourly temperatures become a configurable step-rate **heat-exposure planning index**. The router searches a reduced major-road graph. Candidate search estimates risk at free-flow arrival hours for speed; each candidate's final score uses its true per-edge arrival times.

**CVaR** (Conditional Value at Risk) summarizes the average score in the worst tail of scenarios. At the default 95% risk setting, route CVaR is the mean heat-exposure index across the worst 5% of scenarios. It is a planning score, not a probability of injury.

### Village need and dispatch

Village need combines estimated unmet water over three days with the probability of at least one heat-wave day in the next three days. A greedy planner assigns tankers by person-days delivered per unit of CVaR harm, subject to the configured fleet and road-time limit. Fleet size is a planning parameter. The default assumes full demand is unmet because measured supply data is unavailable; tanker capacity is configured at 77 person-days.

## Architecture

```mermaid
flowchart LR
  subgraph Inputs[Inputs and assumptions]
    ERA[ERA5-Land temperatures]
    OSM[OpenStreetMap roads and villages]
    BND[Village boundaries and available population]
    CFG[Versioned grid, thresholds, splits and fleet settings]
  end
  MAN[SHA-256 manifest and verified loaders]
  subgraph Engine[arrakis Python engine]
    CLIM[Climatology and grid labels]
    FORE[LightGBM forecasts and conformal intervals]
    SCEN[Spatial residual-map scenarios]
    HARM[Hourly heat-exposure index]
    ROUTE[Major-road graph and cached routes]
    CVAR[Candidate route CVaR]
    NEED[Village need score]
    DISPATCH[Greedy tanker assignment]
  end
  API[Validated FastAPI endpoints]
  AUDIT[Hash-chained audit log and verifier]
  WEB[React and TypeScript dashboard]
  MAP[MapLibre and deck.gl map]
  MENTAT[Mentat tool-grounded explanations]
  ERA --> MAN
  OSM --> MAN
  BND --> MAN
  CFG --> MAN
  MAN --> CLIM --> FORE --> SCEN
  SCEN --> HARM --> CVAR
  MAN --> ROUTE --> CVAR
  SCEN --> CVAR
  MAN --> NEED --> DISPATCH
  CVAR --> DISPATCH
  FORE --> API
  CVAR --> API
  DISPATCH --> API
  API --> AUDIT
  API --> WEB --> MAP
  WEB --> MENTAT
```

## Measured results

| Evaluation | Result | Meaning |
|---|---:|---|
| 2025 nominal 90% interval coverage | **80.7%** | Below the intended 87–93% range; the intervals do not meet that target. |
| 2026 median route-path gain after timing | **0.000** | No median extra gain from route choice after departure-time choice. |
| PR-05b population estimates known | **17,082 / 17,082** | In that run, all values were modelled 2020 WorldPop estimates, not observed 2026 counts. |
| PR-11 reduced-router benchmark | **0.058 s/search; 3.256 s/plan** | Reported on the benchmark graph and scenario rates; timing depends on hardware and inputs. |

The dispatch evaluation delivered the same person-days as nearest-first and had higher realised route harm in that run. The results do not demonstrate a dispatch improvement. The 2025 month-split interval coverage was 81.2%, also below target. These are findings, not thresholds tuned to pass.

## Data sources and licences

- [ERA5-Land](https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_DAILY_AGGR), ECMWF/Copernicus via Google Earth Engine.
- [OpenStreetMap](https://www.openstreetmap.org/copyright), Open Database Licence (ODbL).
- [Survey of India village boundary data](https://surveyofindia.gov.in/pages/village-boundary-data-base-of-entire-india).
- Census of India tables where identifiers match; [WorldPop 2020](https://developers.google.com/earth-engine/datasets/catalog/WorldPop_GP_100m_pop) modelled estimates where used.
- Gemini is optional and uses a user-provided key; the key is not stored in the repository.
- Image and font credits: [CREDITS.md](CREDITS.md). Background credit: designed by Oleksandr Ryzhkov - Magnific.com.

## Limitations

- ERA5-Land is roughly 9 km reanalysis, not local station observation. Data begins in 2010; each year covers February 15–July 15.
- Grid labels approximate the IMD rule. The strongest early-to-mid-May 2026 spell is only weakly flagged.
- Eleven years of normals are noisy. The 2024 conformal calibration period is one season, and neighbouring cells are correlated.
- Heat step rates are assumptions, not measured health outcomes. Fleet sizes are planning parameters; full unmet demand is assumed by default.
- OSM population tags cover about 1% of villages. WorldPop values, when present, are modelled 2020 estimates. Unknown population stays unknown.
- Sensor placement is not included. Cached route coverage limits which trips can be requested; uncached fastest routes are not invented.
- A hash chain makes record changes detectable; it does not prevent edits or prove source data is true.

See [docs/limitations.md](docs/limitations.md) for more detail and [docs/data_bundle.md](docs/data_bundle.md) for required local data paths.

## Reproduce and run

### Requirements

Python 3.11, the project virtual environment, Node.js/npm, and the verified replay bundle described in `docs/data_bundle.md`. Large data files are not stored in Git.

### Install and check

From the repository root in Windows PowerShell:

```powershell
& .\.venv\Scripts\python.exe -m pip install -e '.[dev]'
& .\.venv\Scripts\python.exe -m ruff check engine tests tools api
& .\.venv\Scripts\python.exe tools/check_notebooks.py
& .\.venv\Scripts\python.exe -m pytest --fail-on-skip -q
```

### Prepare the real replay API

Copy the required Drive files to the paths in `docs/data_bundle.md`, then register their actual provenance in `data/MANIFEST.json`.

```powershell
& .\.venv\Scripts\python.exe tools/check_bundle.py --before-precompute
& .\.venv\Scripts\python.exe tools/precompute.py
& .\.venv\Scripts\python.exe tools/check_bundle.py
$env:ARRAKIS_API_MODE = "real"
& .\.venv\Scripts\python.exe -m uvicorn api.main:app --port 8000
```

### Start the dashboard

In a second PowerShell window:

```powershell
Set-Location web
npm install
npm run dev
```

Open `http://127.0.0.1:5173/`. Mock mode is available for frontend development; use real mode only after the verified bundle checks pass.

### Reproduce heavier evaluations

PR-11 routing and PR-12 dispatch evaluations run in Colab with verified Drive inputs and resumable checkpoints:

- Routing and ablation: `notebooks/08_router_ablation.ipynb`
- Dispatch evaluation: `notebooks/09_dispatch_eval.ipynb`

Reports are stored in `reports/`. Refresh this README's measured values with:

```powershell
& .\.venv\Scripts\python.exe tools/build_readme_results.py
```

## Credits and disclaimer

Unofficial fan-made tribute, not affiliated with Dune or its rights holders. See [CREDITS.md](CREDITS.md) for photo, map, and font details.
