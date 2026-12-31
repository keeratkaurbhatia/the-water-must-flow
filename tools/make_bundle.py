"""Package the manifest-verified local replay files for an offline demo."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.bundle import required_files
from arrakis.integrity.manifest import load_verified


def build(output: Path) -> None:
    paths = {Path(path) for path in required_files().values()}
    paths.update(Path("config").glob("*.yaml"))
    paths.update(Path("reports").glob("*_summary.json"))
    config_paths = set(Path("config").glob("*.yaml"))
    report_paths = set(Path("reports").glob("*_summary.json"))
    transcript_dir = Path("data/processed/mentat_transcripts")
    if transcript_dir.exists():
        paths.update(transcript_dir.glob("*.json"))
    paths.add(Path("data/MANIFEST.json"))
    for path in sorted(paths):
        if path == Path("data/MANIFEST.json") or path in config_paths or path in report_paths:
            continue
        load_verified(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(paths):
            if path.is_dir():
                for child in sorted(path.rglob("*")):
                    if child.is_file():
                        archive.write(child, child.as_posix())
            elif path.is_file():
                archive.write(path, path.as_posix())
    checksum = hashlib.sha256()
    with output.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    digest = checksum.hexdigest()
    output.with_suffix(output.suffix + ".sha256").write_text(
        json.dumps({"file": output.name, "sha256": digest}, indent=2) + "\n", encoding="utf-8"
    )
    print(f"{output}: {output.stat().st_size:,} bytes; SHA-256 {digest}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("handoff/arrakis_demo_bundle.zip"))
    build(parser.parse_args().output)
