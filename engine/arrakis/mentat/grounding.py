"""Require answer numbers to be traceable to this turn's tool outputs."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

NUMBER = re.compile(r"(?<![A-Za-z0-9])[-+]?\d+(?:,\d{3})*(?:\.\d+)?%?(?![A-Za-z0-9])")


def _tokens(text: str) -> list[tuple[Decimal, Decimal]]:
    found = []
    for match in NUMBER.finditer(text):
        raw = match.group().replace(",", "")
        percent = raw.endswith("%")
        if percent:
            raw = raw[:-1]
        value = Decimal(raw)
        precision = Decimal(1).scaleb(-len(raw.partition(".")[2])) / 2
        if percent:
            value /= 100
            precision /= 100
        found.append((value, precision))
    return found


def _values(value: Any) -> list[Decimal]:
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, (int, float, Decimal)):
        return [Decimal(str(value))]
    if isinstance(value, str):
        return [number for number, _ in _tokens(value)]
    if isinstance(value, dict):
        return [number for item in value.values() for number in _values(item)]
    if isinstance(value, list):
        return [number for item in value for number in _values(item)]
    return []


def ungrounded_numbers(answer: str, question: str, tool_results: list[dict[str, Any]]) -> list[str]:
    """Allow exact or rounded result values, and values already in the question."""
    asked = {number for number, _ in _tokens(question)}
    supplied = [number for result in tool_results for number in _values(result)]
    misses = []
    for match in NUMBER.finditer(answer):
        line_start = answer.rfind("\n", 0, match.start()) + 1
        if (not answer[line_start:match.start()].strip()
                and answer[match.end():].startswith((". ", ") "))):
            continue  # Numbered-list markers are formatting, not factual claims.
        number, precision = _tokens(match.group())[0]
        if number in asked or not any(abs(number - source) <= precision for source in supplied):
            if number not in asked:
                misses.append(match.group())
    return misses
