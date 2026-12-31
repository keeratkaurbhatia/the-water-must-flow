# Local PR-13 replay bundle

Copy these real Drive outputs into the exact repository paths below. Register each copied
data file or directory with `arrakis manifest add` using the source URL, licence,
UTC retrieval time, study area, and period from its Drive manifest patch. Never
reuse a hash for different bytes. `tools/check_bundle.py` rejects missing or changed files.

| Drive output | Local destination |
|---|---|
| `arrakis/pr04/era5_daily.zarr` | `data/processed/era5_daily.zarr` |
| `arrakis/pr08/models/lead_1.txt`, `lead_2.txt`, `lead_3.txt` | `data/processed/models/` |
| `arrakis/pr08/models/validation_residuals.parquet` | `data/processed/validation_residuals.parquet` |
| `arrakis/pr09/scale_models/lead_1.txt`, `lead_2.txt`, `lead_3.txt` | `data/processed/scale_models/` |
| `arrakis/pr11/roads_graph_major.npz` | `data/processed/roads_graph_major.npz` |
| `arrakis/pr11/routes_cache/routes.json` | `data/processed/replay/routes/routes.json` |
| PR-05 `villages.parquet` | `data/processed/villages.parquet` |
| PR-05b `village_population_worldpop.parquet` | `handoff/village_population_worldpop.parquet` |
| PR-08/09/11/12 small score reports | `reports/pr08_summary.json`, `reports/pr09_summary.json`, `reports/pr11_summary.json`, `reports/pr12_heat_need_tie_v3_summary.json` (already in the repository) |

The PR-05 village and PR-05b population files already have entries in `data/MANIFEST.json`;
verify their hashes after copying. The repo's `config/*.yaml` files are versioned and do not
need a Drive download. `tools/precompute.py` uses the verified ERA5 store, 2024 calibration
season, and PR-08/09 models to generate `data/processed/replay/replay.npz`, with 200 real
model scenarios per issue date and lead. It registers the generated file in the manifest.
The route cache contains only an optimized route per key; no fastest-route score is invented.
The dashboard scorecards read the manifest-verified reports above. Realised harm for a
selected dispatch is shown only when its village IDs, delivered person-days and CVaR
match the PR-12 evaluation row. The route cache contains no fastest route variant.

From PowerShell, in the repo root:

```powershell
& .\.venv\Scripts\python.exe tools/check_bundle.py --before-precompute
& .\.venv\Scripts\python.exe tools/precompute.py
& .\.venv\Scripts\python.exe tools/check_bundle.py
```

To register a copied file, use `& .\.venv\Scripts\python.exe -m arrakis.cli manifest add --help`
and enter that file's actual provenance from its Drive manifest. Set `mode: real` in
`config/api.yaml` after the final check passes. `mode: mock` keeps the PR-03 development API.
