from __future__ import annotations

import re
import sys
from pathlib import Path


def has_mock(path: Path) -> bool:
    return any(
        re.search(rb'"mock"\s*:\s*true\b', file.read_bytes(), re.IGNORECASE)
        for file in path.rglob("*")
        if file.is_file()
    )


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python tools/forbid_mock.py DIRECTORY", file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    if has_mock(path):
        print(f"mock payload found in {path}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
