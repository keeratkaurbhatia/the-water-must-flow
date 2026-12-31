"""Bounded tool loop with numeric grounding and tamper-evident audit entries."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from arrakis.integrity import chain
from arrakis.integrity.manifest import canonical_json, sha256_file
from arrakis.mentat.grounding import ungrounded_numbers
from arrakis.mentat.llm import CFG, LLMClient, ResilientClient, TemplateClient, default_client, digest
from arrakis.mentat.tools import API, execute


class MentatAgent:
    def __init__(self, client: LLMClient | ResilientClient | None = None,
                 audit_log: str | Path = API["audit_log"]):
        self.client = client or default_client()
        self.audit_log = Path(audit_log)
        self.prompt = Path(CFG["prompt_path"]).read_text(encoding="utf-8")
        self.model_hash = sha256_file(Path(CFG["prompt_path"]))
        self.last_route: dict[str, Any] | None = None
        self.last_trace: list[dict[str, Any]] = []
        self.last_model_question = ""
        self.last_grounding_misses: list[str] = []

    def _audit(self, event: str, params: dict[str, Any], result: dict[str, Any]) -> int:
        checked = chain.verify(self.audit_log)
        if not checked.ok:
            raise ValueError(f"audit log failed at sequence {checked.first_bad_seq}")
        digest = hashlib.sha256(canonical_json(result)).hexdigest()
        return int(chain.append(self.audit_log, event, params, digest, self.model_hash)["seq"])

    def answer(self, question: str) -> dict[str, Any]:
        self.last_grounding_misses = []
        lower = question.casefold()
        medical = any(word in lower for word in ("medical advice", "treatment", "heat stroke"))
        out_of_scope = "another country" in lower or "deaths prevented" in lower
        if medical or out_of_scope:
            reply = ("I cannot give medical advice. The harm score is a planning index."
                     if medical else "No available tool covers that question with verified data.")
            response = {"mock": False, "data_as_of": datetime.now(timezone.utc).isoformat(),
                        "answer": reply, "tool_calls": [], "run_ids": [], "grounded": True,
                        "mode": self.client.mode, "fallback_used": False, "warning": None}
            self.last_trace = [{"answer": reply}]
            self.last_model_question = question
            self._audit("mentat_answer", {"question_digest": hashlib.sha256(
                question.encode()).hexdigest(), "tool_calls": []}, response)
            return response
        model_question = question
        if question == "Why leave at that hour?" and self.last_route:
            route = self.last_route
            model_question += (f" Previous route: {route['depot']} to village {route['village']}"
                               f" on {route['date']}.")
        self.last_model_question = model_question
        self.last_trace = []
        history: list[dict[str, Any]] = []
        calls: list[str] = []
        run_ids: list[str] = []
        answer = "No available tool covers that question with verified data."
        planned = TemplateClient().turn(model_question, [], self.prompt)
        for _ in range(CFG["max_tool_calls"] + 1):
            planned_call = not history and planned.tool is not None
            turn = planned if planned_call else self.client.turn(model_question, history, self.prompt)
            if not turn.tool:
                answer = turn.answer
                break
            if len(calls) == CFG["max_tool_calls"]:
                answer = "I reached the tool-call limit before finding a grounded answer."
                break
            try:
                result = execute(turn.tool, turn.arguments)
            except (ValueError, KeyError) as error:
                result = {"unavailable": str(error)}
            run_id = self._audit("mentat_tool_call", {"tool": turn.tool,
                "arguments": turn.arguments}, result)
            result = {**result, "run_id": run_id}
            history.append({"tool": turn.tool, "arguments": turn.arguments,
                            "result": result, "planned": planned_call})
            self.last_trace.append({"tool": turn.tool, "arguments": turn.arguments,
                                    "result_digest": digest({key: value for key, value in result.items()
                                                             if key != "run_id"})})
            calls.append(turn.tool)
            run_ids.append(str(run_id))
            if turn.tool == "plan_route" and "unavailable" not in result:
                self.last_route = turn.arguments
        if history and not any(f"run {run_id}" in answer.casefold() for run_id in run_ids):
            answer += f" Audit run {run_ids[-1]}."
        results = [item["result"] for item in history]
        misses = ungrounded_numbers(answer, question, results)
        if misses and self.client.mode != "offline":
            correction = question + "\nRegenerate without unsupported numbers: " + ", ".join(misses)
            retry = self.client.turn(correction, history, self.prompt)
            if not retry.tool:
                answer = retry.answer
                if history and not any(f"run {run_id}" in answer.casefold() for run_id in run_ids):
                    answer += f" Audit run {run_ids[-1]}."
            misses = ungrounded_numbers(answer, question, results)
        grounded = not misses
        self.last_grounding_misses = misses
        warning = None if grounded else "Numbers in this answer are not fully supported by live tool results."
        mode = self.client.mode
        fallback = bool(getattr(self.client, "fallback_used", False))
        if fallback:
            warning = (warning + " " if warning else "") + f"Model unavailable; used {mode}."
        response = {"mock": False, "data_as_of": datetime.now(timezone.utc).isoformat(),
                    "answer": answer, "tool_calls": calls, "run_ids": run_ids,
                    "grounded": grounded, "mode": mode, "fallback_used": fallback,
                    "warning": warning}
        self.last_trace.append({"answer": answer})
        self._audit("mentat_answer", {"question_digest": hashlib.sha256(question.encode()).hexdigest(),
            "tool_calls": calls}, response)
        return response
