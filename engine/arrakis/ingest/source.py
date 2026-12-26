from __future__ import annotations

from typing import TypeVar

Branch = TypeVar("Branch")


def select_source(source: str, ee_branch: Branch, cds_branch: Branch) -> Branch:
    """Return the configured ingest branch, allowing the selection to be tested offline."""
    if source == "ee":
        return ee_branch
    if source == "cds":
        return cds_branch
    raise ValueError(f"Unknown ERA5 source {source!r}; expected 'ee' or 'cds'")
