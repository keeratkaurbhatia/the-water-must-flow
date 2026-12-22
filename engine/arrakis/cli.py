"""Command line entry points for arrakis integrity checks."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from arrakis.integrity.chain import verify as verify_chain
from arrakis.integrity.manifest import MANIFEST_PATH, ManifestMismatch, read_manifest, verify as verify_file


def _verify(args: argparse.Namespace) -> int:
    result = verify_chain(args.log, args.expect_head)
    if not result.ok:
        print(f"chain: first broken seq {result.first_bad_seq}: {result.reason}", file=sys.stderr)
        return 1
    try:
        manifest = read_manifest(args.manifest)
        for entry in manifest.get("entries", []):
            verify_file(Path(entry["path"]), args.manifest)
    except (ManifestMismatch, KeyError, ValueError) as error:
        print(f"manifest: {error}", file=sys.stderr)
        return 1
    print(f"verified {result.record_count} audit records; head {result.head_hash}; manifest ok")
    return 0


def _manifest_add(args: argparse.Namespace) -> int:
    from datetime import datetime, timezone

    from arrakis.integrity.manifest import add_entry

    retrieved = args.retrieved_utc or datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    add_entry(args.path, args.source_url, args.licence, retrieved, args.area, args.period, args.manifest)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="arrakis")
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("verify", help="verify the audit chain and source manifest")
    check.add_argument("--log", type=Path, default=Path("runs/audit.jsonl"))
    check.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    check.add_argument("--expect-head")
    check.set_defaults(run=_verify)
    manifest = commands.add_parser("manifest", help="manage source manifest entries")
    manifest_commands = manifest.add_subparsers(dest="manifest_command", required=True)
    add = manifest_commands.add_parser("add")
    add.add_argument("path", type=Path)
    add.add_argument("--source-url", required=True)
    add.add_argument("--licence", required=True)
    add.add_argument("--area", required=True)
    add.add_argument("--period", required=True)
    add.add_argument("--retrieved-utc")
    add.add_argument("--manifest", type=Path, default=MANIFEST_PATH)
    add.set_defaults(run=_manifest_add)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
