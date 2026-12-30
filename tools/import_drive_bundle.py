"""Verify extracted Drive artifacts, copy PR-13 inputs, and register local paths."""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from arrakis.integrity.manifest import add_entry, load_verified, sha256_path

SOURCE_MANIFESTS = (
    Path("data/MANIFEST.json"),
    Path("handoff/pr11/roads_graph_major_manifest.json"),
    Path("handoff/pr11/routes_cache_manifest_patch.json"),
)
COPY = {
    "arrakis/pr04/era5_daily.zarr": "data/processed/era5_daily.zarr",
    "arrakis/pr05/villages.parquet": "data/processed/villages.parquet",
    "arrakis/pr08/models/validation_residuals.parquet": "data/processed/validation_residuals.parquet",
    "arrakis/pr11/roads_graph_major.npz": "data/processed/roads_graph_major.npz",
    "arrakis/pr11/routes_cache/routes.json": "data/processed/replay/routes/routes.json",
    **{f"arrakis/pr08/models/lead_{lead}.txt": f"data/processed/models/lead_{lead}.txt"
       for lead in (1, 2, 3)},
    **{f"arrakis/pr09/scale_models/lead_{lead}.txt":
       f"data/processed/scale_models/lead_{lead}.txt" for lead in (1, 2, 3)},
}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path,
                        default=Path("data/processed/_downloaded_arrakis/arrakis"))
    args = parser.parse_args()
    known = {entry["path"]: entry for manifest in SOURCE_MANIFESTS
             for entry in json.loads(manifest.read_text(encoding="utf-8"))["entries"]}
    verified = []
    for name, target_name in COPY.items():
        source = args.source / name.removeprefix("arrakis/")
        key = "data/processed/replay/routes/routes.json" if name.endswith("routes_cache/routes.json") else name
        entry = known.get(key)
        if entry is None and name == "arrakis/pr05/villages.parquet":
            entry = known["data/processed/villages.parquet"]
        if entry is None or not source.exists():
            raise FileNotFoundError(f"missing source or manifest entry: {source}")
        digest = sha256_path(source)
        if digest != entry["sha256"]:
            raise ValueError(f"source SHA-256 mismatch: {source}")
        target = Path(target_name)
        if target.exists() and sha256_path(target) != digest:
            raise ValueError(f"existing local file differs from verified Drive source: {target}")
        verified.append((source, target, entry))
        print(f"Verified {name}", flush=True)
    for source, target, entry in verified:
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target)
            else:
                shutil.copy2(source, target)
        if sha256_path(target) != entry["sha256"]:
            raise ValueError(f"copy SHA-256 mismatch: {target}")
        try:
            load_verified(target)
        except ValueError as error:
            if "no manifest entry" not in str(error):
                raise
            add_entry(target, entry["source_url"], entry["licence"],
                      entry["retrieved_utc"], entry["area"], entry["period"])
            load_verified(target)
        print(f"Registered {target}", flush=True)


if __name__ == "__main__":
    main()
