from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.main import app

OUTPUT = Path("api/openapi.json")


def export(check: bool = False) -> int:
    expected = json.dumps(app.openapi(), sort_keys=True, indent=2, ensure_ascii=False) + "\n"
    if check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != expected:
            print(f"{OUTPUT} is stale; run python tools/export_openapi.py")
            return 1
        return 0
    OUTPUT.write_text(expected, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    raise SystemExit(export(parser.parse_args().check))
