import json
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app
from api.schemas import (
    BacktestSummary, Dispatch, Forecast, IntegrityStatus, MentatChat, Meta, Placement,
    RiskGrid, Route, TamperDemo, Villages,
)
from tools import export_openapi
from tools.forbid_mock import has_mock

client = TestClient(app)
FIXTURE_SCHEMAS = {
    "meta": Meta, "forecast": Forecast, "risk-grid": RiskGrid, "villages": Villages,
    "route": Route, "dispatch": Dispatch, "placement": Placement,
    "backtest-summary": BacktestSummary, "integrity-status": IntegrityStatus,
    "tamper-demo": TamperDemo, "mentat-chat": MentatChat,
}
ENDPOINTS = [
    ("GET", "/meta", None, Meta), ("GET", "/forecast", None, Forecast),
    ("GET", "/risk-grid", None, RiskGrid), ("GET", "/villages", None, Villages),
    ("GET", "/route", None, Route), ("POST", "/dispatch", {"tanker_count": 1}, Dispatch),
    ("GET", "/placement", None, Placement), ("GET", "/backtest/summary", None, BacktestSummary),
    ("GET", "/integrity/status", None, IntegrityStatus),
    ("POST", "/integrity/tamper-demo", {"seq": 1}, TamperDemo),
]


def test_every_mock_fixture_validates_and_is_labelled() -> None:
    for name, schema in FIXTURE_SCHEMAS.items():
        payload = json.loads((Path("api/mock_fixtures") / f"{name}.json").read_text(encoding="utf-8"))
        assert payload["mock"] is True
        schema.model_validate(payload)


def test_every_endpoint_returns_valid_mock_response() -> None:
    for method, path, body, schema in ENDPOINTS:
        response = client.request(method, path, json=body)
        assert response.status_code == 200
        result = schema.model_validate(response.json())
        assert result.mock is True and result.data_as_of.tzinfo is not None


def test_mentat_mock_contract() -> None:
    response = client.post("/mentat/chat", json={"message": "hello"})
    assert response.status_code == 200
    result = MentatChat.model_validate(response.json())
    assert result.mock and result.mode == "mock"


def test_mock_integrity_record_contract() -> None:
    response = client.get("/integrity/record/1")
    assert response.status_code == 200
    assert response.json()["seq"] == 1


def test_forbid_mock_rejects_mock_and_accepts_clean_directory(tmp_path: Path) -> None:
    assert not has_mock(tmp_path)
    (tmp_path / "mock.json").write_text('{"mock" : true}', encoding="utf-8")
    assert has_mock(tmp_path)


def test_openapi_export_check_passes_and_detects_stale_file(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(export_openapi, "OUTPUT", tmp_path / "openapi.json")
    assert export_openapi.export() == 0
    assert export_openapi.export(check=True) == 0
    export_openapi.OUTPUT.write_text("{}\n", encoding="utf-8")
    assert export_openapi.export(check=True) == 1
