"""Verify and unpack an offline bundle, then launch the local replay."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import webbrowser
from shutil import copyfileobj
from pathlib import Path
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from arrakis.integrity.manifest import load_verified


def run(bundle: Path) -> None:
    checksum_path = bundle.with_suffix(bundle.suffix + ".sha256")
    if not bundle.is_file() or not checksum_path.is_file():
        raise FileNotFoundError(f"Demo bundle or checksum is missing: {bundle}. Run tools/make_bundle.py first.")
    expected = json.loads(checksum_path.read_text(encoding="utf-8"))
    checksum = hashlib.sha256()
    with bundle.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    if expected["file"] != bundle.name or checksum.hexdigest() != expected["sha256"]:
        raise ValueError("bundle checksum mismatch")
    root = Path.cwd().resolve()
    with ZipFile(bundle) as archive:
        for member in archive.infolist():
            target = (root / member.filename).resolve()
            if not target.is_relative_to(root):
                raise ValueError(f"unsafe bundle path: {member.filename}")
            if member.is_dir():
                continue
            if target.exists():
                with archive.open(member) as source:
                    if hashlib.sha256(source.read()).digest() != hashlib.sha256(target.read_bytes()).digest():
                        raise ValueError(f"bundle conflicts with existing file: {target}")
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, target.open("wb") as destination:
                copyfileobj(source, destination)
    from api.bundle import required_files

    files = required_files()
    for path in files.values():
        if Path(path).exists():
            load_verified(path)
        elif path != files["replay_cache"]:
            raise FileNotFoundError(f"bundle is missing required file: {path}")
    cache = Path(files["replay_cache"])
    if not cache.exists():
        subprocess.run([sys.executable, "tools/precompute.py"], check=True)
    env = {**os.environ, "ARRAKIS_API_MODE": "real"}
    subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--port", "8000"], env=env)
    subprocess.Popen(["npm", "run", "dev", "--", "--host", "127.0.0.1"], cwd="web")
    webbrowser.open("http://127.0.0.1:5173/")
    print("Opening replay dashboard at http://127.0.0.1:5173/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    run(parser.parse_args().bundle)
