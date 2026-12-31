"""PR-13 contract and audit checks using the manifest-verified ERA5 excerpt."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from api import main, real
from api.schemas import DispatchRequest, TamperDemoRequest
from arrakis.integrity.chain import verify
from arrakis.integrity.manifest import load_verified, sha256_path


def test_replay_window_and_request_validation() -> None:
    assert main.replay_day(date(2026, 5, 20)) == "2026-05-20"
    with pytest.raises(HTTPException, match="date must be within"):
        main.replay_day(date(2026, 5, 19))
    with pytest.raises(ValidationError):
        DispatchRequest(date="2026-05-20", tanker_count=5)
    with pytest.raises(ValidationError):
        DispatchRequest(date="invalid")
    with pytest.raises(ValidationError):
        DispatchRequest(alpha=1.0)


def test_backtest_scorecards_use_verified_reports() -> None:
    summary = real.backtest_summary()
    metrics = summary["metrics"]
    assert summary["mock"] is False
    assert 0 < metrics["coverage_2025_90"] < 1
    assert metrics["forecast_rmse_2025_lead3"] > 0
    assert metrics["persistence_rmse_2025_lead3"] > 0
    assert metrics["routing_path_gain_median_2026"] >= 0
    assert metrics["person_days_per_realised_harm_fleet1_2026"] > 0


def test_audit_record_and_tamper_demo_leave_real_log_intact(tmp_path: Path, monkeypatch) -> None:
    fixture = Path("handoff/era5_excerpt.zarr")
    verified = load_verified(fixture)
    log = tmp_path / "audit.jsonl"
    monkeypatch.setattr(main, "MODE", "real")
    monkeypatch.setattr(main, "CFG", {**main.CFG, "audit_log": str(log)})
    answer = main.audited("forecast", {"fixture": str(verified)},
                          {"fixture_sha256": sha256_path(verified)}, sha256_path(verified))
    assert answer["run_id"] == 1
    assert main.integrity_record(1).model_dump()["seq"] == 1
    demonstration = main.integrity_tamper_demo(TamperDemoRequest(seq=1))
    assert demonstration["original_ok"] and not demonstration["tampered_ok"]
    assert demonstration["first_bad_seq"] == 1
    assert verify(log).ok
