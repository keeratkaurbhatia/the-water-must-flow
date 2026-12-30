"""Report missing or unverified PR-13 local replay files."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from api.bundle import check_bundle


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before-precompute", action="store_true")
    args = parser.parse_args()
    problems = check_bundle(include_generated=not args.before_precompute)
    if problems:
        for name, message in problems.items():
            print(f"MISSING/UNVERIFIED {name}: {message}")
        return 1
    print("All required files are manifest-verified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
