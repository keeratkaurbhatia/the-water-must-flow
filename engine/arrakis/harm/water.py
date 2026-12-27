"""Village water demand and tanker person-day calculations."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def demand_table(villages: Any, days: float,
                 config: dict[str, Any] | None = None) -> Any:
    """Add population_known and demand; unknown population uses flagged configured weight."""
    settings = config or yaml.safe_load(Path("config/water.yaml").read_text(encoding="utf-8"))
    result = villages.copy()
    population_column = next((name for name in settings["population_column_preference"]
                              if name in result.columns), None)
    if population_column is None:
        population = [None] * len(result)
    else:
        population = result[population_column]
    if hasattr(population, "notna"):
        known = population.notna()
    else:
        import pandas as pd

        known = pd.Series([False] * len(result), index=result.index)
    numeric = population.fillna(0) if hasattr(population, "fillna") else [0] * len(result)
    weight = settings["unknown_population_demand_weight"]
    result["population_known"] = known
    result["population_source_column"] = population_column
    result["demand_population_weight"] = numeric.where(known, weight) if hasattr(numeric, "where") else weight
    result["population_unknown_default_used"] = ~known if hasattr(known, "__invert__") else True
    result["water_demand_litres"] = (result["demand_population_weight"] *
                                     settings["litres_per_person_day"] * days *
                                     settings["unmet_share_default"])
    return result


def person_days_per_load(config: dict[str, Any] | None = None) -> float:
    settings = config or yaml.safe_load(Path("config/water.yaml").read_text(encoding="utf-8"))
    return float(settings["tanker_capacity_litres"] / settings["litres_per_person_day"])
