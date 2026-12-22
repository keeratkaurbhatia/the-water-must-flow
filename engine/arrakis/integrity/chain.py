"""Tamper-evident hash chain; it cannot prevent edits and cannot detect truncation without an external head hash."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .manifest import MANIFEST_PATH, canonical_json

ZERO_HASH = "0" * 64
EVENT_TYPES = {"forecast", "route_plan", "dispatch", "mentat_tool_call", "mentat_answer"}


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    first_bad_seq: int | None
    reason: str | None
    record_count: int
    head_hash: str


def _lock(handle: Any) -> None:
    if os.name == "nt":
        import msvcrt

        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)


def _unlock(handle: Any) -> None:
    if os.name == "nt":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _record_hash(record: dict[str, Any]) -> str:
    fields = {key: value for key, value in record.items() if key != "hash"}
    return hashlib.sha256(canonical_json(fields)).hexdigest()


def manifest_digest(manifest_path: str | Path = MANIFEST_PATH) -> str:
    return hashlib.sha256(canonical_json(json.loads(Path(manifest_path).read_text(encoding="utf-8")))).hexdigest()


def append(
    path: str | Path,
    event_type: str,
    params: dict[str, Any],
    output_digest: str,
    model_hash: str,
    manifest_path: str | Path = MANIFEST_PATH,
) -> dict[str, Any]:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"invalid event_type: {event_type}")
    canonical_json(params)  # Reject NaN and Infinity before taking the lock.
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.with_name(target.name + ".lock")
    with lock_path.open("a+b") as lock_handle:
        _lock(lock_handle)
        try:
            with target.open("a+b") as handle:
                handle.seek(0)
                lines = handle.read().splitlines()
                previous = ZERO_HASH
                seq = 1
                if lines:
                    tail = json.loads(lines[-1])
                    previous = tail["hash"]
                    seq = tail["seq"] + 1
                record: dict[str, Any] = {
                    "seq": seq,
                    "ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
                    "event_type": event_type,
                    "params": params,
                    "output_digest": output_digest,
                    "model_hash": model_hash,
                    "manifest_hash": manifest_digest(manifest_path),
                    "prev_hash": previous,
                }
                record["hash"] = _record_hash(record)
                handle.seek(0, os.SEEK_END)
                handle.write(canonical_json(record) + b"\n")
                handle.flush()
                os.fsync(handle.fileno())
                return record
        finally:
            _unlock(lock_handle)


def verify(path: str | Path, expect_head: str | None = None) -> VerifyResult:
    target = Path(path)
    if not target.exists() or target.stat().st_size == 0:
        if expect_head is not None and expect_head != ZERO_HASH:
            return VerifyResult(False, 1, "head hash mismatch (log is empty or missing)", 0, ZERO_HASH)
        return VerifyResult(True, None, None, 0, ZERO_HASH)
    records: list[dict[str, Any]] = []
    previous = ZERO_HASH
    with target.open("rb") as source:
        for line_number, raw in enumerate(source, 1):
            try:
                record = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                return VerifyResult(False, line_number, f"malformed JSON on line {line_number}: {error}", len(records), previous)
            if not isinstance(record, dict):
                return VerifyResult(False, line_number, f"record on line {line_number} is not an object", len(records), previous)
            if record.get("event_type") not in EVENT_TYPES:
                return VerifyResult(False, line_number, "invalid event_type", len(records), previous)
            if record.get("seq") != line_number:
                return VerifyResult(False, line_number, f"seq does not match line position {line_number}", len(records), previous)
            if record.get("prev_hash") != previous:
                return VerifyResult(False, line_number, "prev_hash does not match previous record", len(records), previous)
            try:
                expected = _record_hash(record)
            except (TypeError, ValueError) as error:
                return VerifyResult(False, line_number, f"invalid canonical JSON: {error}", len(records), previous)
            if record.get("hash") != expected:
                return VerifyResult(False, line_number, "record hash mismatch", len(records), previous)
            records.append(record)
            previous = expected
    if expect_head is not None and previous != expect_head:
        return VerifyResult(False, len(records) + 1, "head hash mismatch", len(records), previous)
    return VerifyResult(True, None, None, len(records), previous)
