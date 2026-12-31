"""Record and verify real Gemini turns against the manifest-verified replay engine."""
from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

import yaml

from arrakis.integrity.manifest import add_entry, load_verified, read_manifest
from arrakis.mentat.agent import MentatAgent
from arrakis.mentat.llm import CFG, GeminiClient, OfflineClient
from arrakis.routing.cache import load_routes


def _registered_transcript(path: Path, question: str) -> None:
    """Finish registering a transcript if the prior Colab run stopped after writing it."""
    if not any(entry["path"] == path.as_posix() for entry in read_manifest()["entries"]):
        add_entry(path, "https://ai.google.dev/gemini-api/docs/function-calling",
                  "User-generated transcript",
                  datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                  "Western Rajasthan", "2026 replay")
    saved = json.loads(load_verified(path).read_text(encoding="utf-8"))
    if saved.get("question") != question or not isinstance(saved.get("turns"), list):
        raise ValueError(f"transcript does not match its question: {path}")


def record_questions(drive_root: Path) -> dict:
    key = os.environ.get(CFG["key_env"])
    if not key:
        raise ValueError(f"Colab secret {CFG['key_env']} is required to record real Gemini turns")
    cache = load_routes()
    route = next((row for row in cache["entries"] if row["issue_date"] == "2026-05-24"
                  and row["depot"] == "Jaisalmer"), None)
    if route is None:
        raise ValueError("verified route cache has no Jaisalmer route on 2026-05-24")
    questions = yaml.safe_load(Path("config/mentat_eval.yaml").read_text(encoding="utf-8"))["questions"]
    directory = Path(CFG["offline_dir"])
    directory.mkdir(parents=True, exist_ok=True)
    agent = MentatAgent(GeminiClient(key))
    rows = []
    for item in questions:
        question = item["question"].format(village_id=route["village_id"])
        model_question = question
        if question == "Why leave at that hour?" and agent.last_route:
            previous = agent.last_route
            model_question += (f" Previous route: {previous['depot']} to village {previous['village']}"
                               f" on {previous['date']}.")
        path = OfflineClient(directory)._path(model_question)
        if path.exists():
            _registered_transcript(path, model_question)
        agent.client = OfflineClient(directory) if path.exists() else GeminiClient(key)
        reply = agent.answer(question)
        recording = {"question": agent.last_model_question, "turns": agent.last_trace,
                     "recording_version": CFG["recording_version"],
                     "tool_calls": reply["tool_calls"], "grounded": reply["grounded"]}
        if path.exists():
            _registered_transcript(path, model_question)
        else:
            path.write_text(json.dumps(recording, sort_keys=True, indent=2) + "\n", encoding="utf-8")
            _registered_transcript(path, model_question)
        target = drive_root / "pr14" / "mentat_transcripts" / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        entries = [entry for entry in read_manifest()["entries"]
                   if entry["path"].startswith("data/processed/mentat_transcripts/")]
        (drive_root / "pr14" / "mentat_manifest_patch.json").write_text(
            json.dumps({"entries": entries}, indent=2) + "\n", encoding="utf-8")
        rows.append({"id": item["id"], "question": question,
                     "expected_tools": item["expected_tools"],
                     "actual_tools": reply["tool_calls"], "grounded": reply["grounded"],
                     "unsupported_numbers": agent.last_grounding_misses,
                     "mode": reply["mode"], "fallback_used": reply["fallback_used"],
                     "transcript": str(path)})
    summary = {"recording_version": CFG["recording_version"], "rows": rows,
               "tool_matches": all(row["expected_tools"] == row["actual_tools"]
                                                     for row in rows),
               "grounded": all(row["grounded"] for row in rows)}
    report = Path("reports/pr14_summary.json")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary
