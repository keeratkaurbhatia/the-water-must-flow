import datetime as dt
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Response(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mock: bool
    data_as_of: datetime


class Meta(Response):
    display_name: str
    replay_dates: list[str]
    heatwave_days: list[str]


class ForecastCell(BaseModel):
    lat: float
    lon: float
    tmax_pred: float
    lower: float
    upper: float
    p_heatwave: float


class Forecast(Response):
    run_id: int
    alpha: float = 0.1
    date: str
    lead_days: int
    cell: ForecastCell


class RiskCell(BaseModel):
    lat: float
    lon: float
    p_heatwave: float
    interval_width: float


class RiskGrid(Response):
    cells: list[RiskCell]


class VillageItem(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    population: float | None
    population_known: bool = False
    need_score: float
    district: str


class Villages(Response):
    villages: list[VillageItem]


class RouteVariant(BaseModel):
    path: dict[str, object]
    depart_utc: datetime
    arrive_utc: datetime
    expected_harm: float | None
    cvar_harm: float
    water_delivered_person_days: float | None


class Route(Response):
    run_id: int
    variants: dict[Literal["fastest", "survivable"], RouteVariant]


class DispatchRequest(BaseModel):
    date: dt.date | None = None
    tanker_count: int = Field(default=1, ge=1, le=4)
    alpha: float = Field(default=0.95, gt=0, lt=1)


class Assignment(BaseModel):
    tanker: str
    depot: str
    village: str
    depart_utc: datetime
    person_days: float
    cvar_harm: float


class Dispatch(Response):
    run_id: int
    assignments: list[Assignment]
    totals: dict[str, float]


class Placement(Response):
    candidates: list[dict[str, object]]


class BacktestSummary(Response):
    metrics: dict[str, float]


class IntegrityStatus(Response):
    ok: bool
    record_count: int
    head_hash: str
    first_bad_seq: int | None


class TamperDemoRequest(BaseModel):
    seq: int = Field(default=1, ge=1)


class TamperDemo(Response):
    original_ok: bool
    tampered_ok: bool
    first_bad_seq: int | None


class IntegrityRecord(BaseModel):
    seq: int
    ts_utc: datetime
    event_type: str
    params: dict[str, object]
    output_digest: str
    model_hash: str
    manifest_hash: str
    prev_hash: str
    hash: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class MentatChat(Response):
    answer: str
    tool_calls: list[str]
    run_ids: list[str]
    grounded: bool
    mode: str
    fallback_used: bool
    warning: str | None
