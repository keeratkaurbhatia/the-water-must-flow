"""Mock development API or manifest-verified local replay API."""
from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import TypeVar

import yaml
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from api.schemas import (BacktestSummary, ChatRequest, Dispatch, DispatchRequest, Forecast,
                         IntegrityRecord, IntegrityStatus, MentatChat, Meta, Placement, RiskGrid,
                         Route, TamperDemo, TamperDemoRequest, Villages)
from arrakis.integrity import chain
from arrakis.integrity.manifest import canonical_json, load_verified, sha256_file
from arrakis.routing.cache import NotPrecomputed, get_route

FIXTURES = Path(__file__).parent / "mock_fixtures"
CFG = yaml.safe_load(Path("config/api.yaml").read_text(encoding="utf-8"))
MODE = os.environ.get("ARRAKIS_API_MODE", CFG["mode"])
if MODE not in {"mock", "real"}:
    raise ValueError("ARRAKIS_API_MODE must be mock or real")


def engine():
    from api import real
    return real


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if MODE == "real":
        engine().state()  # Fail startup on absent, unregistered, or changed inputs.
    yield


app = FastAPI(title="The Water Must Flow API", version="0.2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173",
    "http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"])
T = TypeVar("T", bound=BaseModel)


def fixture(name: str, schema: type[T]) -> T:
    return schema.model_validate_json((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def replay_day(value: date | None) -> str:
    if value is None or not CFG["replay_start"] <= value.isoformat() <= CFG["replay_end"]:
        raise HTTPException(422, f"date must be within {CFG['replay_start']}–{CFG['replay_end']}")
    return value.isoformat()


def audited(event: str, params: dict, payload: dict, model_hash: str) -> dict:
    checked = chain.verify(CFG["audit_log"])
    if not checked.ok:
        raise HTTPException(409, f"audit log failed at sequence {checked.first_bad_seq}")
    digest = hashlib.sha256(canonical_json(payload)).hexdigest()
    record = chain.append(CFG["audit_log"], event, params, digest, model_hash)
    return {**payload, "run_id": record["seq"]}


@app.get("/meta", response_model=Meta)
def meta() -> Meta | dict:
    if MODE == "mock":
        return fixture("meta", Meta)
    data = engine().state()["replay"]
    days = data["dates"].astype(str).tolist()
    return {"mock": False, "data_as_of": days[-1] + "T00:00:00Z",
            "display_name": "The Water Must Flow", "replay_dates": days,
            "heatwave_days": [day for day, count in zip(days, data["flagged_cells"], strict=True)
                              if count > 0]}


@app.get("/forecast", response_model=Forecast)
def forecast(day: date | None = Query(default=None, alias="date"),
             lat: float | None = None, lon: float | None = None,
             lead_days: int = Query(default=1, ge=1, le=3),
             alpha: float = Query(default=0.1, gt=0, lt=1)) -> Forecast | dict:
    if MODE == "mock":
        return fixture("forecast", Forecast)
    issue = replay_day(day)
    if lat is None or lon is None:
        raise HTTPException(422, "lat and lon are required")
    if not math.isfinite(lat) or not math.isfinite(lon):
        raise HTTPException(422, "lat and lon must be finite")
    try:
        payload = engine().forecast(issue, lead_days, lat, lon, alpha)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    model = Path(CFG["model_dir"]) / f"lead_{lead_days}.txt"
    return audited("forecast", {"date": issue, "lat": lat, "lon": lon,
                                "lead_days": lead_days, "alpha": alpha},
                   payload, sha256_file(load_verified(model)))


@app.get("/risk-grid", response_model=RiskGrid)
def risk_grid(day: date | None = Query(default=None, alias="date")) -> RiskGrid | dict:
    return fixture("risk-grid", RiskGrid) if MODE == "mock" else engine().grid(replay_day(day))


@app.get("/villages", response_model=Villages)
def villages(day: date | None = Query(default=None, alias="date")) -> Villages | dict:
    return fixture("villages", Villages) if MODE == "mock" else engine().villages(replay_day(day))


@app.get("/route", response_model=Route)
def route(day: date | None = Query(default=None, alias="date"), depot: str | None = None,
          village_id: str | None = None,
          alpha: float = Query(default=0.95, gt=0, lt=1)) -> Route | dict:
    if MODE == "mock":
        return fixture("route", Route)
    issue = replay_day(day)
    if depot is None or village_id is None:
        raise HTTPException(422, "depot and village_id are required")
    if alpha != CFG["default_alpha"]:
        raise HTTPException(422, f"route cache supports alpha={CFG['default_alpha']} only")
    try:
        payload = engine().route(issue, depot, village_id)
        model_hash = str(get_route(engine().state()["routes"], issue, depot,
                                   village_id)["algorithm_sha256"])
    except NotPrecomputed as error:
        raise HTTPException(CFG["unavailable_route_status"], str(error)) from error
    return audited("route_plan", {"date": issue, "depot": depot,
                                   "village_id": village_id, "alpha": alpha}, payload, model_hash)


@app.post("/dispatch", response_model=Dispatch)
def dispatch(request: DispatchRequest) -> Dispatch | dict:
    if MODE == "mock":
        return fixture("dispatch", Dispatch)
    issue = replay_day(request.date)
    if request.alpha != CFG["default_alpha"]:
        raise HTTPException(422, f"dispatch cache supports alpha={CFG['default_alpha']} only")
    payload = engine().dispatch(issue, request.tanker_count)
    return audited("dispatch", request.model_dump(mode="json"), payload,
                   sha256_file(Path("engine/arrakis/dispatch/assign.py")))


@app.get("/placement", response_model=Placement)
def placement() -> Placement:
    if MODE == "mock":
        return fixture("placement", Placement)
    raise HTTPException(501, "Placement engine is not available until PR-19")


@app.get("/backtest/summary", response_model=BacktestSummary)
def backtest_summary() -> BacktestSummary:
    if MODE == "mock":
        return fixture("backtest-summary", BacktestSummary)
    raise HTTPException(501, "No manifest-verified API backtest summary is bundled")


@app.get("/integrity/status", response_model=IntegrityStatus)
def integrity_status() -> IntegrityStatus | dict:
    if MODE == "mock":
        return fixture("integrity-status", IntegrityStatus)
    result = chain.verify(CFG["audit_log"])
    return {"mock": False, "data_as_of": date.today().isoformat() + "T00:00:00Z",
            "ok": result.ok, "record_count": result.record_count,
            "head_hash": result.head_hash, "first_bad_seq": result.first_bad_seq}


@app.get("/integrity/record/{seq}", response_model=IntegrityRecord)
def integrity_record(seq: int) -> IntegrityRecord:
    if MODE == "mock":
        if seq != 1:
            raise HTTPException(404, "mock record not found")
        return fixture("integrity-record", IntegrityRecord)
    result = chain.verify(CFG["audit_log"])
    if not result.ok:
        raise HTTPException(409, f"audit log failed at sequence {result.first_bad_seq}")
    if seq < 1 or seq > result.record_count:
        raise HTTPException(404, "audit record not found")
    line = Path(CFG["audit_log"]).read_text(encoding="utf-8").splitlines()[seq - 1]
    return IntegrityRecord.model_validate_json(line)


@app.post("/integrity/tamper-demo", response_model=TamperDemo)
def integrity_tamper_demo(request: TamperDemoRequest) -> TamperDemo | dict:
    if MODE == "mock":
        return fixture("tamper-demo", TamperDemo)
    original = chain.verify(CFG["audit_log"])
    if not original.ok or not 1 <= request.seq <= original.record_count:
        raise HTTPException(422, "a valid existing audit sequence is required")
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / "audit.jsonl"
        shutil.copyfile(CFG["audit_log"], copy)
        lines = copy.read_bytes().splitlines()
        record = json.loads(lines[request.seq - 1])
        record["output_digest"] = "tampered"
        lines[request.seq - 1] = canonical_json(record)
        copy.write_bytes(b"\n".join(lines) + b"\n")
        changed = chain.verify(copy)
    return {"mock": False, "data_as_of": date.today().isoformat() + "T00:00:00Z",
            "original_ok": original.ok, "tampered_ok": changed.ok,
            "first_bad_seq": changed.first_bad_seq}


@app.post("/mentat/chat", response_model=MentatChat)
def mentat_chat(request: ChatRequest) -> MentatChat | dict:
    if MODE == "mock":
        return fixture("mentat-chat", MentatChat)
    return mentat_agent().answer(request.message)


@lru_cache(maxsize=1)
def mentat_agent():
    from arrakis.mentat.agent import MentatAgent

    return MentatAgent()
