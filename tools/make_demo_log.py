from __future__ import annotations

import argparse
import json
from pathlib import Path

from arrakis.integrity.chain import EVENT_TYPES, append


def create_demo(path: Path, count: int, tamper: int | None = None) -> list[Path]:
    if count < 0:
        raise ValueError("count must not be negative")
    for index in range(1, count + 1):
        event_type = sorted(EVENT_TYPES)[(index - 1) % len(EVENT_TYPES)]
        append(path, event_type, {"demo_index": index}, "demo-output", "demo-model")
    written = [path]
    if tamper is not None:
        if not 1 <= tamper <= count:
            raise ValueError("--tamper must identify a record created by this invocation")
        copy = path.with_name(path.name + ".tampered")
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        records[tamper - 1]["params"]["demo_index"] = -tamper
        copy.write_bytes(b"".join(json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode() + b"\n" for record in records))
        written.append(copy)
    return written


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--path", type=Path, default=Path("runs/demo_audit.jsonl"))
    parser.add_argument("--tamper", type=int)
    args = parser.parse_args()
    for path in create_demo(args.path, args.count, args.tamper):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
