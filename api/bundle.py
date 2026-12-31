"""Required local PR-13 files; all data files must pass SHA-256 verification."""
from __future__ import annotations

from pathlib import Path

import yaml

from arrakis.integrity.manifest import load_verified


def required_files() -> dict[str, str]:
    cfg = yaml.safe_load(Path("config/api.yaml").read_text(encoding="utf-8"))
    result = {name: cfg[name] for name in ("era5_store", "road_graph", "village_table",
                                          "population_table", "route_cache")}
    for lead in (1, 2, 3):
        result[f"forecast_model_{lead}"] = str(Path(cfg["model_dir"]) / f"lead_{lead}.txt")
        result[f"scale_model_{lead}"] = str(Path(cfg["scale_dir"]) / f"lead_{lead}.txt")
    result["validation_residuals"] = "data/processed/validation_residuals.parquet"
    for name in ("forecast_report", "interval_report", "routing_report", "dispatch_report"):
        result[name] = cfg[name]
    result["replay_cache"] = cfg["replay_cache"]
    return result


def check_bundle(*, include_generated: bool = True) -> dict[str, str]:
    missing = {}
    for name, path in required_files().items():
        if name == "replay_cache" and not include_generated:
            continue
        try:
            load_verified(path)
        except (OSError, ValueError) as error:
            missing[name] = f"{path}: {error}"
    return missing
