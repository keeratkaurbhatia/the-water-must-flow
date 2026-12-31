"""Model adapters. Offline turns never replace live engine tool execution."""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Protocol

import yaml

from arrakis.integrity.manifest import canonical_json, load_verified
from arrakis.mentat.tools import ARGUMENTS, DEPOTS

CFG = yaml.safe_load(Path("config/mentat.yaml").read_text(encoding="utf-8"))
DAY = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
RETRY_AFTER = re.compile(r"(?:retry in |retryDelay['\"]?:\s*['\"]?)(\d+(?:\.\d+)?)\s*s", re.I)


def digest(value: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def rate_retry_delay(error: Exception, attempt: int) -> float:
    """Respect provider RetryInfo, with a configured exponential lower bound."""
    match = RETRY_AFTER.search(str(error))
    advised = float(match.group(1)) + 1 if match else 0.0
    return max(advised, CFG["rate_retry_backoff_seconds"] * 2**attempt)


def provider_retry_delay(error: Exception, attempt: int) -> float | None:
    """Retry only temporary rate or service failures, within their configured limits."""
    message = str(error).casefold()
    daily_limit = any(word in message for word in ("requests per day", "requests_per_day", "daily quota"))
    if ("429" in message or "resource_exhausted" in message) and not daily_limit:
        return rate_retry_delay(error, attempt) if attempt < CFG["rate_retry_attempts"] else None
    if "503" in message or "service_unavailable" in message:
        return CFG["server_retry_backoff_seconds"] * 2**attempt if attempt < CFG["server_retry_attempts"] else None
    return None


@dataclass(frozen=True)
class ModelTurn:
    tool: str | None = None
    arguments: dict[str, Any] = field(default_factory=dict)
    answer: str = ""


class LLMClient(Protocol):
    mode: str

    def turn(self, question: str, history: list[dict[str, Any]], prompt: str) -> ModelTurn: ...


class GeminiClient:
    mode = "gemini"
    _pace_lock = threading.Lock()
    _next_request_at = 0.0

    def __init__(self, key: str, model: str = CFG["model"]):
        from google import genai

        self.client = genai.Client(api_key=key)
        self.model = model

    def turn(self, question: str, history: list[dict[str, Any]], prompt: str) -> ModelTurn:
        from google.genai import types

        declarations = [types.FunctionDeclaration(
            name=name, description=f"Verified Mentat tool: {name.replace('_', ' ')}",
            parameters_json_schema=model.model_json_schema())
            for name, model in ARGUMENTS.items()]
        attempts = max(CFG["rate_retry_attempts"], CFG["server_retry_attempts"])
        for attempt in range(attempts + 1):
            with self._pace_lock:
                wait = self._next_request_at - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                GeminiClient._next_request_at = time.monotonic() + CFG["min_request_interval_seconds"]
            try:
                response = self.client.models.generate_content(
                    model=self.model,
                    contents=question + "\nTool results this turn:\n" + json.dumps(history, default=str),
                    config=types.GenerateContentConfig(system_instruction=prompt,
                        tools=None if history and history[0].get("planned") else
                        [types.Tool(function_declarations=declarations)]),
                )
                break
            except Exception as error:
                delay = provider_retry_delay(error, attempt)
                if delay is None:
                    raise
                time.sleep(delay)
        calls = response.function_calls or []
        if calls:
            call = calls[0]
            return ModelTurn(tool=call.name, arguments=dict(call.args or {}))
        candidate = response.candidates[0] if response.candidates else None
        parts = candidate.content.parts if candidate and candidate.content else []
        return ModelTurn(answer="".join(part.text for part in parts if part.text))


class OfflineClient:
    mode = "offline"

    def __init__(self, directory: str | Path = CFG["offline_dir"]):
        self.directory = Path(directory)

    def _path(self, question: str) -> Path:
        key = f"{CFG['recording_version']}\0{question}"
        return self.directory / (hashlib.sha256(key.encode()).hexdigest() + ".json")

    def available(self, question: str) -> bool:
        return self._path(question).exists()

    def turn(self, question: str, history: list[dict[str, Any]], prompt: str) -> ModelTurn:
        del prompt
        recording = json.loads(load_verified(self._path(question)).read_text(encoding="utf-8"))
        turns = recording["turns"]
        index = len(history)
        if index and turns[index - 1].get("tool"):
            expected = turns[index - 1]["result_digest"]
            live = {key: value for key, value in history[-1]["result"].items() if key != "run_id"}
            if digest(live) != expected:
                tool = turns[index - 1]["tool"]
                raise ValueError(f"recorded {tool} tool-result digest differs from the live engine result")
        if index >= len(turns):
            raise ValueError("offline recording ended before an answer")
        turn = turns[index]
        answer = turn.get("answer", "")
        if answer and history:
            answer = re.sub(r"\brun\s+\d+\b", f"run {history[-1]['result']['run_id']}", answer,
                            flags=re.IGNORECASE)
        return ModelTurn(turn.get("tool"), turn.get("arguments", {}), answer)


class TemplateClient:
    mode = "template mode"

    def turn(self, question: str, history: list[dict[str, Any]], prompt: str) -> ModelTurn:
        del prompt
        if history:
            item = history[-1]
            result = item["result"]
            run = result.get("run_id")
            citation = f" Audit run {run}." if run is not None else ""
            if "unavailable" in result:
                return ModelTurn(answer=result["unavailable"] + citation)
            name = item["tool"]
            if name == "get_forecast":
                cell = result["cell"]
                return ModelTurn(answer=f"Forecast maximum {cell['tmax_pred']:.1f} C; interval {cell['lower']:.1f} to {cell['upper']:.1f} C.{citation}")
            if name == "rank_villages":
                names = ", ".join(row["name"] for row in result["villages"])
                return ModelTurn(answer=f"Highest-need villages: {names}.{citation}")
            if name == "plan_route":
                route = result["variants"]["survivable"]
                return ModelTurn(answer=f"The cached route leaves {route['depart_utc']} with CVaR planning harm {route['cvar_harm']:.2f}. A fastest-route result is not bundled.{citation}")
            if name == "plan_dispatch":
                return ModelTurn(answer=f"The depot plan delivers {result['person_days']:.1f} person-days across {result['assignment_count']} assignments.{citation}")
            if name == "verify_integrity":
                return ModelTurn(answer=f"Audit chain intact: {result['ok']}.{citation}")
            if name == "explain_run":
                return ModelTurn(answer=f"Run {result['run_id']} records a {result['event_type']} call; the audit log stores its digest, not a narrative explanation.{citation}")
            if name == "backtest_summary":
                if "coverage" in question.casefold():
                    return ModelTurn(answer=result["interval_coverage"] + citation)
                if "harm model" in question.casefold():
                    return ModelTurn(answer=result["harm_assumptions"] + citation)
                if "actually happened" in question.casefold():
                    return ModelTurn(answer=f"The report has {result['nonzero_realised_fastest_pair_days']} nonzero realised fastest-route scores across {result['routing_pair_days']} pair-days. It has no audited plan outcome to compare.{citation}")
                return ModelTurn(answer=f"Path improved beyond timing on {result['path_better_than_timing_pair_days']} of {result['routing_pair_days']} pair-days in the verified routing report.{citation}")
            return ModelTurn(answer="The tool returned no further verified explanation." + citation)
        lower = question.casefold()
        day = DAY.search(question)
        values: dict[str, Any] = {"date": day.group() if day else ""}
        depot = next((name for name in DEPOTS if name.casefold() in lower), None)
        village = re.search(r"village\s+(\d+)", lower)
        run_ids = [int(value) for value in re.findall(r"\brun\s+(\d+)\b", lower)]
        if "medical" in lower or "doctor" in lower or "treatment" in lower:
            return ModelTurn(answer="I cannot give medical advice. The harm score is a planning index.")
        if "log" in lower or "integrity" in lower:
            return ModelTurn(tool="verify_integrity")
        if ("coverage" in lower or "backtest" in lower or "routing reduced" in lower
                or "harm model" in lower or "actually happened" in lower):
            return ModelTurn(tool="backtest_summary")
        if len(run_ids) == 2:
            return ModelTurn(tool="compare_plans", arguments={"run_ids": run_ids})
        if len(run_ids) == 1:
            return ModelTurn(tool="explain_run", arguments={"run_id": run_ids[0]})
        if "forecast" in lower and day and (depot or village):
            return ModelTurn(tool="get_forecast", arguments={**values, "place": depot or village.group(1)})
        if "village" in lower and "need" in lower and day:
            return ModelTurn(tool="rank_villages", arguments={**values, "horizon": 3})
        if "route" in lower and day and depot and village:
            return ModelTurn(tool="plan_route", arguments={**values, "depot": depot, "village": village.group(1)})
        if "dispatch" in lower and day and depot:
            return ModelTurn(tool="plan_dispatch", arguments={**values, "depot": depot, "vehicles": 1})
        return ModelTurn(answer="No available tool covers that question with verified data.")


class ResilientClient:
    """Cache requests, count daily calls, retry transient errors, then visibly fall back."""

    def __init__(self, primary: LLMClient | None, offline: OfflineClient | None = None):
        self.primary = primary
        self.offline = offline or OfflineClient()
        self.template = TemplateClient()
        self.cache: dict[str, tuple[ModelTurn, str, bool]] = {}
        self.counts: dict[str, int] = {}
        self.fallback_used = False
        self.mode = primary.mode if primary else "template mode"

    def turn(self, question: str, history: list[dict[str, Any]], prompt: str) -> ModelTurn:
        cache_key = digest({"question": question, "history": history})
        if cache_key in self.cache:
            turn, self.mode, self.fallback_used = self.cache[cache_key]
            return turn
        today = date.today().isoformat()
        client = self.primary
        if client and self.counts.get(today, 0) < CFG["daily_request_limit"]:
            for attempt in range(CFG["retry_attempts"] + 1):
                self.counts[today] = self.counts.get(today, 0) + 1
                try:
                    turn = client.turn(question, history, prompt)
                    self.mode = client.mode
                    self.fallback_used = False
                    self.cache[cache_key] = (turn, self.mode, self.fallback_used)
                    return turn
                except Exception as error:
                    if "429" in str(error) or attempt == CFG["retry_attempts"]:
                        break
                    time.sleep(CFG["backoff_seconds"] * 2**attempt)
        self.fallback_used = self.primary is not None
        fallback: LLMClient = self.offline if self.offline.available(question) else self.template
        self.mode = fallback.mode
        turn = fallback.turn(question, history, prompt)
        self.cache[cache_key] = (turn, self.mode, self.fallback_used)
        return turn


def default_client() -> ResilientClient:
    key = os.environ.get(CFG["key_env"])
    offline = OfflineClient()
    return ResilientClient(GeminiClient(key) if key else None, offline)
