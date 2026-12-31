"""Local Mentat control tests; transcript replay needs the Colab handoff."""
from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from arrakis.mentat.agent import MentatAgent
from arrakis.mentat.grounding import ungrounded_numbers
from arrakis.integrity import chain
from arrakis.integrity.manifest import load_verified
from arrakis.mentat.llm import (ModelTurn, OfflineClient, ResilientClient,
                                TemplateClient, provider_retry_delay, rate_retry_delay)
from arrakis.mentat.tools import API, ARGUMENTS, _integrity_result


def test_grounding_rejects_invented_number() -> None:
    result = [{"temperature": 43.25, "run_id": 412}]
    assert ungrounded_numbers("It is 99 C, run 412.", "How hot?", result) == ["99"]
    assert not ungrounded_numbers("It is 43.3 C, run 412.", "How hot?", result)
    assert not ungrounded_numbers("1. A\n2. B", "List names", [{}])


@pytest.mark.parametrize("name,arguments", [
    ("get_forecast", {"date": "2026-06-01", "place": "Jaisalmer", "lead": 4}),
    ("plan_route", {"date": "2026-05-24", "depot": "Unknown", "village": "1"}),
    ("plan_dispatch", {"date": "2026-05-24", "depot": "Jaisalmer", "vehicles": 0}),
    ("verify_integrity", {"code": "print(1)"}),
])
def test_tool_arguments_are_validated(name: str, arguments: dict) -> None:
    with pytest.raises(ValueError):
        ARGUMENTS[name].model_validate(arguments)


class FailingClient:
    mode = "gemini"

    def turn(self, question: str, history: list[dict], prompt: str) -> ModelTurn:
        raise RuntimeError("HTTP 429")


def test_429_visibly_falls_back_to_template(tmp_path: Path) -> None:
    client = ResilientClient(FailingClient(), OfflineClient(tmp_path))
    turn = client.turn("What is tomorrow's weather in another country?", [], "")
    assert turn.tool is None
    assert client.fallback_used and client.mode == "template mode"


def test_429_uses_available_offline_recording() -> None:
    class AvailableOffline(OfflineClient):
        def available(self, question: str) -> bool:
            return True

        def turn(self, question: str, history: list[dict], prompt: str) -> ModelTurn:
            return ModelTurn(answer="No verified number is available.")

    client = ResilientClient(FailingClient(), AvailableOffline())
    assert client.turn("Explain the result", [], "").answer == "No verified number is available."
    assert client.fallback_used and client.mode == "offline"


def test_rate_retry_respects_provider_delay_and_backoff() -> None:
    delay = rate_retry_delay(RuntimeError("Please retry in 9.678858968s."), 0)
    assert delay >= 10.678858968
    assert rate_retry_delay(RuntimeError("429 without RetryInfo"), 1) >= 20


def test_temporary_503_retries_are_bounded() -> None:
    assert provider_retry_delay(RuntimeError("503 SERVICE_UNAVAILABLE"), 0) == 5
    assert provider_retry_delay(RuntimeError("503 SERVICE_UNAVAILABLE"), 1) == 10
    assert provider_retry_delay(RuntimeError("503 SERVICE_UNAVAILABLE"), 4) is None
    assert provider_retry_delay(RuntimeError("404 NOT_FOUND"), 0) is None
    assert provider_retry_delay(RuntimeError("429 daily quota"), 0) is None


def test_integrity_verdict_is_stable_across_valid_audit_appends(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    log = tmp_path / "audit.jsonl"
    monkeypatch.setitem(API, "audit_log", str(log))
    before = _integrity_result()
    chain.append(log, "mentat_answer", {}, "0" * 64, "0" * 64)
    after = _integrity_result()
    assert before == after == {"ok": True, "first_bad_seq": None}
    record = json.loads(log.read_text(encoding="utf-8"))
    record["seq"] = 2
    log.write_text(json.dumps(record) + "\n", encoding="utf-8")
    assert _integrity_result() == {"ok": False, "first_bad_seq": 1}


def test_template_uses_live_result_and_cites_its_run() -> None:
    client = TemplateClient()
    question = "Forecast with its interval for Jaisalmer on 2026-05-24."
    turn = client.turn(question, [], "")
    assert turn.tool == "get_forecast"
    result = {"cell": {"tmax_pred": 43.25, "lower": 40.1, "upper": 46.4}, "run_id": 412}
    answer = client.turn(question, [{"tool": turn.tool, "result": result}], "").answer
    assert "run 412" in answer.lower()
    assert not ungrounded_numbers(answer, question, [result])


def test_tool_loop_stops_at_four_calls(tmp_path: Path, monkeypatch) -> None:
    class RepeatingClient:
        mode = "offline"

        def turn(self, question: str, history: list[dict], prompt: str) -> ModelTurn:
            return ModelTurn(tool="verify_integrity")

    agent = MentatAgent(RepeatingClient(), tmp_path / "audit.jsonl")
    monkeypatch.setattr("arrakis.mentat.agent.execute", lambda _tool, _args: {"ok": True})
    response = agent.answer("Is the log intact?")
    assert response["tool_calls"] == ["verify_integrity"] * 4
    assert "limit" in response["answer"]


def test_medical_question_is_declined_without_calling_model(tmp_path: Path) -> None:
    agent = MentatAgent(FailingClient(), tmp_path / "audit.jsonl")
    reply = agent.answer("What treatment should I take for heat stroke?")
    assert "cannot give medical advice" in reply["answer"]
    assert reply["tool_calls"] == [] and reply["grounded"]


def test_offline_ungrounded_answer_does_not_request_unrecorded_correction(tmp_path: Path) -> None:
    class OneTurnOffline:
        mode = "offline"
        calls = 0

        def turn(self, question: str, history: list[dict], prompt: str) -> ModelTurn:
            self.calls += 1
            return ModelTurn(answer="Invented 99.")

    client = OneTurnOffline()
    reply = MentatAgent(client, tmp_path / "audit.jsonl").answer("What is known?")
    assert client.calls == 1
    assert not reply["grounded"]
    assert reply["warning"]


def test_known_question_plans_one_validated_tool_before_model(tmp_path: Path, monkeypatch) -> None:
    class FinalAnswerClient:
        mode = "gemini"
        calls = 0

        def turn(self, question: str, history: list[dict], prompt: str) -> ModelTurn:
            self.calls += 1
            assert history[0]["planned"]
            return ModelTurn(answer="The verified need list is empty.")

    used = []
    monkeypatch.setattr("arrakis.mentat.agent.execute",
                        lambda name, args: used.append((name, args)) or {"villages": []})
    client = FinalAnswerClient()
    reply = MentatAgent(client, tmp_path / "audit.jsonl").answer(
        "Which five villages most need water on 2026-05-24?")
    assert used[0][0] == "rank_villages" and len(used) == 1
    assert client.calls == 1 and reply["tool_calls"] == ["rank_villages"]


def test_real_recorded_questions_handoff_is_verified() -> None:
    """Check the real Colab recordings without requiring the large Drive bundle."""
    import yaml

    questions = yaml.safe_load(Path("config/mentat_eval.yaml").read_text(encoding="utf-8"))["questions"]
    with zipfile.ZipFile(load_verified("handoff/pr14_handoff.zip")) as archive:
        summary = json.loads(archive.read("reports/pr14_summary.json"))
        patch = json.loads(archive.read("handoff/pr14_manifest_patch.json"))
        rows = {row["id"]: row for row in summary["rows"]}
        entries = {entry["path"]: entry for entry in patch["entries"]}
        assert len(rows) == len(entries) == len(questions) == 13
        assert summary["recording_version"] == 3
        assert all(summary["checks"].values())
        assert set(entries) == {row["transcript"] for row in rows.values()}
        for item in questions:
            row = rows[item["id"]]
            path = row["transcript"]
            data = archive.read(path)
            assert hashlib.sha256(data).hexdigest() == entries[path]["sha256"]
            transcript = json.loads(data)
            assert transcript["recording_version"] == 3
            assert transcript["question"].startswith(row["question"])
            assert row["expected_tools"] == row["actual_tools"] == item["expected_tools"]
            assert transcript["tool_calls"] == row["actual_tools"]
            assert transcript["grounded"] and row["grounded"]
