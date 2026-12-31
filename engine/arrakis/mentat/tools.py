"""Validated, read-only engine queries exposed to Mentat."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

from arrakis.integrity import chain
from arrakis.integrity.manifest import load_verified
from arrakis.routing.cache import NotPrecomputed

API = yaml.safe_load(Path("config/api.yaml").read_text(encoding="utf-8"))
MENTAT = yaml.safe_load(Path("config/mentat.yaml").read_text(encoding="utf-8"))
DEPOTS = {item["district"]: item for item in
          yaml.safe_load(Path("config/depots.yaml").read_text(encoding="utf-8"))["towns"]}


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DayArgs(Args):
    date: date

    @field_validator("date")
    @classmethod
    def replay_date(cls, value: date) -> date:
        if not API["replay_start"] <= value.isoformat() <= API["replay_end"]:
            raise ValueError("date is outside the replay window")
        return value


class ForecastArgs(DayArgs):
    lead: Literal[1, 2, 3] = 1
    place: str = Field(min_length=1)


class RankArgs(DayArgs):
    horizon: Literal[3] = 3  # The verified p_any cache covers the next three days.


class RouteArgs(DayArgs):
    depot: str
    village: str = Field(min_length=1)
    alpha: float = Field(default=API["default_alpha"], gt=0, lt=1)

    @field_validator("depot")
    @classmethod
    def known_depot(cls, value: str) -> str:
        if value not in DEPOTS:
            raise ValueError("unknown depot")
        return value

    @field_validator("alpha")
    @classmethod
    def cached_alpha(cls, value: float) -> float:
        if value != API["default_alpha"]:
            raise ValueError("route cache supports the configured alpha only")
        return value


class DispatchArgs(DayArgs):
    depot: str
    vehicles: int = Field(ge=1, le=API["max_tankers"])

    @field_validator("depot")
    @classmethod
    def known_depot(cls, value: str) -> str:
        if value not in DEPOTS:
            raise ValueError("unknown depot")
        return value


class CompareArgs(Args):
    run_ids: list[int] = Field(min_length=2, max_length=2)


class EmptyArgs(Args):
    pass


class RunArgs(Args):
    run_id: int = Field(ge=1)


ARGUMENTS: dict[str, type[Args]] = {
    "get_forecast": ForecastArgs, "rank_villages": RankArgs,
    "plan_route": RouteArgs, "plan_dispatch": DispatchArgs,
    "compare_plans": CompareArgs, "backtest_summary": EmptyArgs,
    "verify_integrity": EmptyArgs, "explain_run": RunArgs,
}


def _record(run_id: int) -> dict[str, Any]:
    checked = chain.verify(API["audit_log"])
    if not checked.ok:
        raise ValueError(f"audit log failed at sequence {checked.first_bad_seq}")
    if run_id < 1 or run_id > checked.record_count:
        raise ValueError("audit run number does not exist")
    line = Path(API["audit_log"]).read_text(encoding="utf-8").splitlines()[run_id - 1]
    return json.loads(line)


def _integrity_result() -> dict[str, Any]:
    """Return the replay-stable verdict; valid appends must not change its digest."""
    result = chain.verify(API["audit_log"])
    return {"ok": result.ok, "first_bad_seq": result.first_bad_seq}


def execute(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Validate model-supplied JSON, then call only the named engine wrapper."""
    if name not in ARGUMENTS:
        raise ValueError(f"unknown Mentat tool: {name}")
    args = ARGUMENTS[name].model_validate(arguments)
    from api import real

    if name == "get_forecast":
        day = args.date.isoformat()
        place = args.place.casefold()
        depots = [item for key, item in DEPOTS.items() if key.casefold() == place]
        matches = [item for item in real.villages(day)["villages"]
                   if item["id"] == args.place or item["name"].casefold() == place]
        if len(depots) + len(matches) != 1:
            raise ValueError("place must identify one verified village or depot")
        point = (depots + matches)[0]
        return real.forecast(day, args.lead, point["lat"], point["lon"], MENTAT["forecast_alpha"])
    if name == "rank_villages":
        rows = real.villages(args.date.isoformat())["villages"]
        ranked = sorted(rows, key=lambda row: (-row["need_score"], row["id"]))
        return {"date": args.date.isoformat(), "horizon": args.horizon,
                "villages": ranked[:5]}
    if name == "plan_route":
        try:
            route = real.route(args.date.isoformat(), args.depot, args.village)
            return {**route, "date": args.date.isoformat(), "depot": args.depot,
                    "village": args.village, "alpha": args.alpha,
                    "fastest_route_available": "fastest" in route["variants"]}
        except NotPrecomputed as error:
            return {"unavailable": str(error)}
    if name == "plan_dispatch":
        plan = real.dispatch(args.date.isoformat(), args.vehicles)
        rows = [row for row in plan["assignments"] if row["depot"] == args.depot]
        return {"date": args.date.isoformat(), "depot": args.depot,
                "assignments": rows, "assignment_count": len(rows),
                "person_days": sum(row["person_days"] for row in rows),
                "cvar_harm": sum(row["cvar_harm"] for row in rows)}
    if name == "compare_plans":
        records = [_record(run_id) for run_id in args.run_ids]
        return {"runs": [{"run_id": row["seq"], "event_type": row["event_type"]}
                         for row in records],
                "unavailable": "Audit records contain digests, not plan outcomes; no numeric comparison is available."}
    if name == "backtest_summary":
        report = json.loads(load_verified("reports/pr11_summary.json").read_text(encoding="utf-8"))
        return {"routing_pair_days": report["evaluated_pairs"],
                "positive_baseline_pair_days": report["positive_baseline_pair_days"],
                "path_better_than_timing_pair_days": report["path_better_than_timing_pair_days"],
                "nonzero_realised_fastest_pair_days": report["nonzero_realised_fastest_pair_days"],
                "interval_coverage": "Unavailable: PR-09 summary has no manifest entry.",
                "plan_outcomes": "Unavailable: audit records retain output digests only.",
                "harm_assumptions": "Configured planning index, not a measured health outcome.",
                "source": "manifest-verified reports/pr11_summary.json"}
    if name == "verify_integrity":
        return _integrity_result()
    record = _record(args.run_id)
    return {"run_id": record["seq"], "event_type": record["event_type"],
            "output_digest": record["output_digest"]}
