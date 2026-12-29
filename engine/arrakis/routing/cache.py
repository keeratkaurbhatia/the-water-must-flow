"""Manifest-verified, exact-CVaR replay route decisions for the API."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from arrakis.integrity.manifest import load_verified


class NotPrecomputed(LookupError):
    """The requested depot, village and issue date have no precomputed route."""


def load_routes(path: str | Path = "data/processed/replay/routes/routes.json") -> dict[str, Any]:
    result = json.loads(load_verified(path).read_text(encoding="utf-8"))
    if result.get("format") != "arrakis.routes.v1":
        raise ValueError("unsupported routes cache format")
    return result


def get_route(cache: dict[str, Any], issue_date: str, depot: str,
              village_id: str) -> dict[str, Any]:
    for entry in cache.get("entries", []):
        if (entry["issue_date"], entry["depot"], entry["village_id"]) == (
                issue_date, depot, str(village_id)):
            return entry
    raise NotPrecomputed(
        f"Route {issue_date} / {depot} / {village_id} is not precomputed")
