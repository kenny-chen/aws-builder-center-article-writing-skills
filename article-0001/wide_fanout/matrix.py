"""Measured remainder grid. Loss counts are deterministic. No AWS calls.

The product docs state the PutRecords cap of 500. They do not state that a
flush-off producer loses book % count, including when count is the cap.
"""

from __future__ import annotations

import json
from pathlib import Path

from wide_fanout.measure import run_batch
from wide_fanout.production import read_path
from wide_fanout.protocol import tail_count

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "template.yaml"
OUT = ROOT / "results" / "matrix.json"
WORKERS = 8

# ticks, batch, flush. The surprising rows are the cap that does not divide
# the book, and the under-cap count that does.
CASES = (
    (4999, 500, False),
    (5000, 500, False),
    (4800, 400, False),
    (5000, 400, False),
    (4999, 500, True),
    (5000, 400, True),
    (5001, 500, False),
    (400, 349, False),
    (400, 349, True),
)


def expect_missing(ticks: int, batch: int, flush: bool) -> int:
    """Flush keeps the tail. Otherwise the loss is the remainder."""

    if ticks < 0 or batch <= 0:
        raise ValueError("ticks and batch must be valid")
    if flush:
        return 0
    return tail_count(ticks, batch)


def template_census(text: str) -> dict:
    """Count resource types under Resources, not the parameter block."""

    in_resources = False
    found: list[str] = []
    for line in text.splitlines():
        if line.startswith("Resources:"):
            in_resources = True
            continue
        if in_resources and line.startswith("Outputs:"):
            break
        if in_resources and "Type: AWS::" in line:
            found.append(line.split("Type: ", 1)[1].strip())
    if not found:
        raise RuntimeError("template has no resources")
    return {"resources": len(found), "types": len(set(found)), "checklist": 21}


def _row(ticks: int, batch: int, flush: bool) -> dict:
    result = run_batch(ticks, WORKERS, batch, flush)
    expected = expect_missing(ticks, batch, flush)
    if result.missing_per_worker != expected:
        raise RuntimeError(
            f"book {ticks} count {batch} flush {flush} missing {result.missing_per_worker} != {expected}"
        )
    if result.dupes != 0:
        raise RuntimeError("grid row duplicated a tick")
    reader = read_path(
        "grid",
        result.ticks,
        result.last_seq,
        result.missing_per_worker,
        result.delivered_per_worker,
    )
    return {
        "ticks": ticks,
        "batch": batch,
        "flush": flush,
        "workers": WORKERS,
        "missing_per_worker": result.missing_per_worker,
        "delivered_per_worker": result.delivered_per_worker,
        "last_seq": result.last_seq,
        "dupes": result.dupes,
        "decisions": reader["decisions"],
        "first_skipped": reader["first_skipped"],
        "alarm": reader["alarm"],
    }


def main() -> None:
    rows = [_row(*case) for case in CASES]
    census = template_census(TEMPLATE.read_text(encoding="utf-8"))
    report = {
        "workers": WORKERS,
        "aws_api_calls": 0,
        "law": "flush off loses ticks % count; flush on loses 0",
        "rows": rows,
        "template": census,
        "locks": [
            "499 of 4999",
            "0 of 4800",
            "200 of 5000",
            "51 of 400",
            "python -m wide_fanout.matrix",
            "29 resources",
            "24 resource types",
        ],
    }
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    brief = ", ".join(
        f"{row['ticks']}/{row['batch']}/flush={row['flush']} missing={row['missing_per_worker']}"
        for row in rows
    )
    print(f"matrix_ok rows={len(rows)} {brief}")
    print(f"template resources={census['resources']} types={census['types']}")


if __name__ == "__main__":
    main()
