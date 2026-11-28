"""Shared utilities for Phase 1 remote stratified sampling and manifests."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any


def allocate(pop: dict[str, int], n_total: int, floor: int = 30) -> dict[str, int]:
    """Proportional allocation across strata with a per-stratum floor."""
    if not pop:
        raise ValueError("Population dictionary must not be empty.")
    if n_total <= 0:
        raise ValueError("n_total must be positive.")

    base = {s: min(c, floor) for s, c in pop.items()}
    remaining = n_total - sum(base.values())
    if remaining < 0:
        raise ValueError(
            f"n_total ({n_total}) is smaller than the sum of strata floors ({sum(base.values())})."
        )

    room = {s: pop[s] - base[s] for s in pop}
    total_room = sum(room.values())
    if total_room == 0:
        return base

    raw = {s: remaining * room[s] / total_room for s in pop}
    alloc = {s: base[s] + min(room[s], int(raw[s])) for s in pop}
    leftover = n_total - sum(alloc.values())
    for s in sorted(pop, key=lambda k: (raw[k] - int(raw[k]), k), reverse=True):
        if leftover <= 0:
            break
        if alloc[s] < pop[s]:
            alloc[s] += 1
            leftover -= 1
    return alloc


def deterministic_hash_rank_key(seed: int, item_id: str) -> str:
    """Deterministic MD5 hex digest used to rank rows within a stratum."""
    return hashlib.md5(f"{seed}:{item_id}".encode("utf-8")).hexdigest()


def compute_git_blob_sha1(content: str) -> str:
    """Compute the Git blob SHA-1 hex digest for UTF-8 text content."""
    raw = content.encode("utf-8")
    header = f"blob {len(raw)}\0".encode("ascii")
    return hashlib.sha1(header + raw).hexdigest()


def get_git_commit() -> str:
    """Return current HEAD commit SHA, or 'unknown' if unavailable."""
    res = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        return res.stdout.strip()
    return "unknown"


def write_manifest(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
