from __future__ import annotations

import json
from pathlib import Path


def load_chunk_wall_seconds(path: Path) -> list[float]:
    """Harness export: JSONL with one object per line {chunk_id, wall_s, error?}."""
    seconds: list[float] = []
    errors = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        if row.get("error"):
            errors += 1
            continue
        seconds.append(float(row["wall_s"]))
    if not seconds:
        raise ValueError(f"no successful chunk timings in {path}")
    return seconds


def count_chunk_errors(path: Path) -> int:
    n = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        if json.loads(line).get("error"):
            n += 1
    return n