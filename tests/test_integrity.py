from __future__ import annotations

import json
import multiprocessing
from pathlib import Path

import pytest

from arrakis.integrity import chain, manifest
from tools.make_demo_log import create_demo


def _append_worker(log_path: str, count: int) -> None:
    for _ in range(count):
        chain.append(log_path, "forecast", {"worker": multiprocessing.current_process().name}, "out", "model")


def _three_records(path: Path) -> list[dict[str, object]]:
    for number in range(3):
        chain.append(path, "forecast", {"n": number}, "out", "model")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _write(path: Path, records: list[dict[str, object]]) -> None:
    path.write_bytes(b"".join(manifest.canonical_json(record) + b"\n" for record in records))


def test_clean_chain_verifies_and_empty_chain_is_valid(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    manifest_path = tmp_path / "manifest.json"
    manifest.write_manifest({"entries": []}, manifest_path)
    empty = chain.verify(path)
    assert empty.ok and empty.record_count == 0 and empty.head_hash == chain.ZERO_HASH
    appended = chain.append(path, "forecast", {"x": 1}, "out", "model", manifest_path)
    assert appended["manifest_hash"] == chain.manifest_digest(manifest_path)
    result = chain.verify(path)
    assert result.ok and result.record_count == 1
    assert chain.verify(path, result.head_hash).ok


@pytest.mark.parametrize(
    ("mutation", "bad_seq"),
    [("edit", 2), ("delete", 2), ("reorder", 1), ("insert", 2)],
    ids=["edited-field", "deleted-record", "reordered-records", "inserted-record"],
)
def test_chain_detects_record_mutations_and_reports_first_seq(tmp_path: Path, mutation: str, bad_seq: int) -> None:
    path = tmp_path / "audit.jsonl"
    records = _three_records(path)
    if mutation == "edit":
        records[1]["params"] = {"changed": True}
    elif mutation == "delete":
        del records[1]
    elif mutation == "reorder":
        records[0], records[1] = records[1], records[0]
    else:
        records.insert(1, records[0].copy())
    _write(path, records)
    result = chain.verify(path)
    assert not result.ok and result.first_bad_seq == bad_seq and result.reason


@pytest.mark.parametrize("bad_line", [b"{bad json}\n", b"\n"], ids=["malformed-json", "blank-line"])
def test_chain_reports_malformed_or_blank_middle_line(tmp_path: Path, bad_line: bytes) -> None:
    path = tmp_path / "audit.jsonl"
    records = _three_records(path)
    path.write_bytes(manifest.canonical_json(records[0]) + b"\n" + bad_line + manifest.canonical_json(records[2]) + b"\n")
    result = chain.verify(path)
    assert not result.ok and result.first_bad_seq == 2 and "line 2" in (result.reason or "")


def test_chain_reports_seq_and_prev_hash_mismatches(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    records = _three_records(path)
    records[1]["seq"] = 9
    _write(path, records)
    assert "seq" in (chain.verify(path).reason or "")
    records = _three_records(tmp_path / "other.jsonl")
    records[1]["prev_hash"] = chain.ZERO_HASH
    _write(path, records)
    result = chain.verify(path)
    assert result.first_bad_seq == 2 and "prev_hash" in (result.reason or "")


def test_chain_accepts_crlf_line_endings(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    records = _three_records(path)
    path.write_bytes(b"".join(manifest.canonical_json(record) + b"\r\n" for record in records))
    assert chain.verify(path).ok


def test_concurrent_spawned_process_appends_are_contiguous(tmp_path: Path) -> None:
    path = str(tmp_path / "audit.jsonl")
    context = multiprocessing.get_context("spawn")
    processes = [context.Process(target=_append_worker, args=(path, 4)) for _ in range(2)]
    for process in processes:
        process.start()
    for process in processes:
        process.join(30)
        assert process.exitcode == 0
    records = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    assert [record["seq"] for record in records] == list(range(1, 9))
    assert chain.verify(path).ok


def test_chain_rejects_nan_and_invalid_event_type(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        chain.append(tmp_path / "log", "forecast", {"value": float("nan")}, "o", "m")
    with pytest.raises(ValueError, match="invalid event_type"):
        chain.append(tmp_path / "log", "unknown", {}, "o", "m")


def test_manifest_add_uses_forward_slashes_and_load_verified_detects_change(tmp_path: Path) -> None:
    manifest_path = tmp_path / "MANIFEST.json"
    # Exercise repository-relative POSIX paths using an actual file in the repository.
    repo_file = Path("LICENSE")
    expected = manifest.sha256_file(repo_file)
    manifest.add_entry(repo_file, "https://example.invalid/license", "TBD", "2026-12-21T00:00:00Z", "global", "static", manifest_path)
    entry = manifest.read_manifest(manifest_path)["entries"][0]
    assert "\\" not in entry["path"] and entry["sha256"] == expected
    assert manifest.load_verified(repo_file, manifest_path) == repo_file
    changed = manifest.read_manifest(manifest_path)
    changed["entries"][0]["sha256"] = "0" * 64
    manifest.write_manifest(changed, manifest_path)
    with pytest.raises(manifest.ManifestMismatch):
        manifest.load_verified(repo_file, manifest_path)


def test_manifest_duplicate_path_is_rejected(tmp_path: Path) -> None:
    path = Path("LICENSE")
    target = tmp_path / "manifest.json"
    args = (path, "https://example.invalid", "TBD", "2026-12-21T00:00:00Z", "global", "static", target)
    manifest.add_entry(*args)
    with pytest.raises(ValueError, match="already contains"):
        manifest.add_entry(*args)


def test_truncation_only_detected_with_external_expected_head(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    records = _three_records(path)
    full_head = records[-1]["hash"]
    path.write_bytes(manifest.canonical_json(records[0]) + b"\n" + manifest.canonical_json(records[1]) + b"\n")
    assert chain.verify(path).ok
    result = chain.verify(path, full_head)
    assert not result.ok and result.first_bad_seq == 3 and "head hash mismatch" in (result.reason or "")


def test_demo_log_verifies_and_tampered_copy_fails_at_requested_seq(tmp_path: Path) -> None:
    path = tmp_path / "demo.jsonl"
    original, tampered = create_demo(path, 5, 3)
    assert chain.verify(original).ok
    result = chain.verify(tampered)
    assert not result.ok and result.first_bad_seq == 3
