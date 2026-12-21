from __future__ import annotations

import json
import sys
from pathlib import Path


def check(path: Path) -> bool:
    notebook = json.loads(path.read_text(encoding="utf-8"))
    for cell in notebook.get("cells", []):
        if cell.get("cell_type") == "code" and cell.get("outputs"):
            if "verification" not in cell.get("metadata", {}).get("tags", []):
                print(f"{path}: code cell has outputs without verification tag", file=sys.stderr)
                return False
    return True


def main() -> int:
    paths = list(Path("notebooks").rglob("*.ipynb"))
    return 0 if all(check(path) for path in paths) else 1


if __name__ == "__main__":
    raise SystemExit(main())
