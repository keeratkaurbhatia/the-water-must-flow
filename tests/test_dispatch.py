"""Small hand-computed arithmetic inputs test planner mechanics, not project data."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from api.schemas import Dispatch
from arrakis.dispatch.assign import assign, plan_json, preferred_trip
from arrakis.dispatch.need import heatwave_probability, village_needs
from arrakis.dispatch.report import interpretation


WATER = {"population_column_preference": ["population"], "unknown_population_demand_weight": 1.0,
         "litres_per_person_day": 55.0, "tanker_capacity_litres": 4236.0, "unmet_share_default": 1.0}
FLEET = {"top_villages_per_depot": 2, "max_road_hours": 14.0,
         "harm_floor": 0.000001, "person_days_per_tanker": 77.0}


def synthetic_inputs() -> tuple[pd.DataFrame, dict]:
    villages = pd.DataFrame({"village_id": ["1", "2"], "cell_id": [0, 1],
                             "population": [100.0, np.nan]})
    needs = village_needs(villages, np.array([0.5, 1.0]), WATER)
    entries = [{"issue_date": "2026-05-20", "depot": "Jaisalmer", "village_id": vid,
                "departure_hour": 3, "road_hours": hours, "cvar_road_harm": harm,
                "fastest_hour": {"departure_hour": 0, "road_hours": hours,
                                 "cvar_road_harm": harm + 1.0}}
               for vid, hours, harm in (("1", 2.0, 2.0), ("2", 15.0, 0.1))]
    return needs, {"format": "arrakis.routes.v1", "entries": entries}


def test_need_probability_hand_computed() -> None:
    temp = np.array([[[44.0], [44.0], [30.0]], [[40.0], [30.0], [30.0]]])
    normal = np.full((3, 1), 35.0)
    probability = heatwave_probability(temp, normal, np.array([30.0]), np.array([35.0]))
    assert probability.tolist() == [0.5]
    needs, _ = synthetic_inputs()
    assert needs.loc[0, "need_score"] == 100 * 55 * 3 * 0.5
    assert not bool(needs.loc[1, "population_known"])


def test_capacity_time_limit_and_demand_cap() -> None:
    needs, cache = synthetic_inputs()
    plan = assign(needs, cache, "2026-05-20", ["Jaisalmer"], 3, WATER, FLEET)
    assert all(a["village"] == "1" for a in plan["assignments"])
    assert all(a["person_days"] <= 77 for a in plan["assignments"])
    assert sum(a["person_days"] for a in plan["assignments"]) <= 300
    Dispatch.model_validate({**plan, "run_id": 1})
    needs.loc[0, "water_demand_litres"] = 27.5
    capped = assign(needs, cache, "2026-05-20", ["Jaisalmer"], 2, WATER, FLEET)
    assert sum(a["person_days"] for a in capped["assignments"]) == 0.5


def test_determinism_and_fleet_prefix() -> None:
    needs, cache = synthetic_inputs()
    small = assign(needs, cache, "2026-05-20", ["Jaisalmer"], 1, WATER, FLEET)
    large = assign(needs, cache, "2026-05-20", ["Jaisalmer"], 3, WATER, FLEET)
    assert large["assignments"][:len(small["assignments"])] == small["assignments"]
    assert plan_json(large) == plan_json(assign(needs, cache, "2026-05-20",
                                               ["Jaisalmer"], 3, WATER, FLEET))


def test_baseline_requires_fastest_trip() -> None:
    needs, cache = synthetic_inputs()
    cache["entries"][0].pop("fastest_hour")
    with pytest.raises(ValueError, match="fastest-hour"):
        assign(needs, cache, "2026-05-20", ["Jaisalmer"], 1, WATER, FLEET,
               baseline=True)


def test_interpretation_reports_negative_realised_result() -> None:
    synthetic_summary = {"rows": [
        {"fleet_per_depot": 1, "variant": "nearest_fastest", "person_days": 77,
         "cvar_harm": 0, "realised_harm": 0, "population_unknown_assignments": 0},
        {"fleet_per_depot": 1, "variant": "planner", "person_days": 77,
         "cvar_harm": 0, "realised_harm": 1, "population_unknown_assignments": 0}]}
    report = interpretation(synthetic_summary)
    assert "undefined" in report
    assert "It did not beat the baseline" in report


def test_zero_harm_tie_uses_heat_need_then_shorter_trip() -> None:
    needs, cache = synthetic_inputs()
    needs["water_demand_litres"] = 5500.0
    cache["entries"][0].update(road_hours=10.0, cvar_road_harm=0.0)
    cache["entries"][0]["fastest_hour"].update(road_hours=10.0, cvar_road_harm=0.0)
    cache["entries"][1].update(road_hours=4.0, cvar_road_harm=0.0)
    cache["entries"][1]["fastest_hour"].update(road_hours=2.0, cvar_road_harm=0.0)
    chosen = assign(needs, cache, "2026-05-20", ["Jaisalmer"], 1, WATER, FLEET)
    assert chosen["assignments"][0]["village"] == "1"
    assert chosen["totals"]["heat_weighted_person_days"] == 77 * 0.5
    needs.loc[1, "need_score"] = needs.loc[0, "need_score"]
    chosen = assign(needs, cache, "2026-05-20", ["Jaisalmer"], 1, WATER, FLEET)
    assert chosen["assignments"][0]["village"] == "2"
    assert chosen["assignments"][0]["depart_utc"].endswith("00:00:00Z")
    assert preferred_trip(cache["entries"][1])[1]
    cache["entries"][1]["fastest_hour"]["cvar_road_harm"] = 1.0
    assert not preferred_trip(cache["entries"][1])[1]
