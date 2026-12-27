"""Manifest helpers. ``load_verified`` verifies first and returns a ``Path`` for the caller to open."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


class ManifestMismatch(ValueError):
    """A file is absent from, or differs from, the source manifest."""


MANIFEST_PATH = Path("data/MANIFEST.json")


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_directory(path: str | Path) -> str:
    """Hash sorted relative POSIX paths and the raw bytes of each contained file hash."""
    root = Path(path)
    digest = hashlib.sha256()
    for file_path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = file_path.relative_to(root).as_posix().encode("utf-8")
        digest.update(relative + b"\0" + bytes.fromhex(sha256_file(file_path)) + b"\n")
    return digest.hexdigest()


def sha256_path(path: str | Path) -> str:
    target = Path(path)
    return sha256_directory(target) if target.is_dir() else sha256_file(target)


def canonical_json(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def _manifest_path(path: str | Path) -> tuple[Path, str]:
    file_path = Path(path)
    try:
        relative = file_path.resolve().relative_to(Path.cwd().resolve())
    except ValueError as error:
        raise ValueError("manifest files must be inside the repository") from error
    return file_path, relative.as_posix()


def read_manifest(path: str | Path = MANIFEST_PATH) -> dict[str, object]:
    target = Path(path)
    if not target.exists():
        return {}
    return json.loads(target.read_text(encoding="utf-8"))


def write_manifest(content: dict[str, object], path: str | Path = MANIFEST_PATH) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def add_entry(
    path: str | Path,
    source_url: str,
    licence: str,
    retrieved_utc: str,
    area: str,
    period: str,
    manifest_path: str | Path = MANIFEST_PATH,
) -> None:
    file_path, stored_path = _manifest_path(path)
    if not retrieved_utc.endswith("Z"):
        raise ValueError("retrieved_utc must be UTC ISO 8601 ending in Z")
    manifest = read_manifest(manifest_path)
    entries = manifest.setdefault("entries", [])
    if not isinstance(entries, list):
        raise ValueError("manifest entries must be a list")
    if any(entry.get("path") == stored_path for entry in entries if isinstance(entry, dict)):
        raise ValueError(f"manifest already contains {stored_path}")
    entries.append({
        "path": stored_path,
        "sha256": sha256_path(file_path),
        "source_url": source_url,
        "licence": licence,
        "retrieved_utc": retrieved_utc,
        "area": area,
        "period": period,
    })
    write_manifest(manifest, manifest_path)


def verify(path: str | Path, manifest_path: str | Path = MANIFEST_PATH) -> None:
    file_path = Path(path)
    try:
        _, stored_path = _manifest_path(file_path)
    except ValueError:
        manifest = read_manifest(manifest_path)
        matches = [
            str(entry.get("path")) for entry in manifest.get("entries", [])
            if isinstance(entry, dict)
            and file_path.as_posix().endswith("/" + str(entry.get("path", "")))
        ]
        if len(matches) != 1:
            raise ManifestMismatch(f"{file_path}: no unique manifest entry for external path")
        stored_path = matches[0]
    manifest = read_manifest(manifest_path)
    entries = manifest.get("entries", [])
    match = next((entry for entry in entries if entry.get("path") == stored_path), None)
    if match is None:
        raise ManifestMismatch(f"{stored_path}: no manifest entry")
    actual = sha256_path(file_path)
    if actual != match.get("sha256"):
        raise ManifestMismatch(f"{stored_path}: SHA-256 mismatch")


def load_verified(path: str | Path, manifest_path: str | Path = MANIFEST_PATH) -> Path:
    """Verify a file before returning its path; the caller opens it after this succeeds."""
    verify(path, manifest_path)
    return Path(path)
