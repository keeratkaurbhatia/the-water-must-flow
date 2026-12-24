from pathlib import Path
from typing import TypeVar

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from api.schemas import (
    BacktestSummary, ChatRequest, Dispatch, DispatchRequest, Forecast, IntegrityStatus, MentatChat,
    Meta, Placement, RiskGrid, Route, TamperDemo, TamperDemoRequest, Villages,
)

FIXTURES = Path(__file__).parent / "mock_fixtures"
app = FastAPI(title="The Water Must Flow API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

T = TypeVar("T", bound=BaseModel)


def fixture(name: str, schema: type[T]) -> T:
    return schema.model_validate_json((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@app.get("/meta", response_model=Meta)
def meta() -> Meta:
    return fixture("meta", Meta)


@app.get("/forecast", response_model=Forecast)
def forecast() -> Forecast:
    return fixture("forecast", Forecast)


@app.get("/risk-grid", response_model=RiskGrid)
def risk_grid() -> RiskGrid:
    return fixture("risk-grid", RiskGrid)


@app.get("/villages", response_model=Villages)
def villages() -> Villages:
    return fixture("villages", Villages)


@app.get("/route", response_model=Route)
def route() -> Route:
    return fixture("route", Route)


@app.post("/dispatch", response_model=Dispatch)
def dispatch(_request: DispatchRequest) -> Dispatch:
    return fixture("dispatch", Dispatch)


@app.get("/placement", response_model=Placement)
def placement() -> Placement:
    return fixture("placement", Placement)


@app.get("/backtest/summary", response_model=BacktestSummary)
def backtest_summary() -> BacktestSummary:
    return fixture("backtest-summary", BacktestSummary)


@app.get("/integrity/status", response_model=IntegrityStatus)
def integrity_status() -> IntegrityStatus:
    return fixture("integrity-status", IntegrityStatus)


@app.post("/integrity/tamper-demo", response_model=TamperDemo)
def integrity_tamper_demo(_request: TamperDemoRequest) -> TamperDemo:
    return fixture("tamper-demo", TamperDemo)


@app.post("/mentat/chat", response_model=MentatChat)
def mentat_chat(_request: ChatRequest) -> MentatChat:
    return fixture("mentat-chat", MentatChat)
