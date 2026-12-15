from __future__ import annotations

import csv
from pathlib import Path

from harness.evidence.schema import RunEvidence, evidence_filename
from harness.evidence.stats import summarize_chunks

CSV_HEADER = [
    "stack",
    "path_count",
    "run_index",
    "end_to_end_s",
    "median_chunk_s",
    "p90_chunk_s",
    "p99_chunk_s",
    "chunk_errors",
    "usd_run",
    "evidence_file",
]

MATRIX = [
    (stack, paths, run_idx)
    for stack in ("B", "M", "F")
    for paths in (1_000_000, 10_000_000)
    for run_idx in (1, 2, 3)
]


def load_all_raw(raw_dir: Path) -> dict[tuple[str, int, int], RunEvidence]:
    if not raw_dir.is_dir():
        raise FileNotFoundError(f"raw evidence dir missing: {raw_dir}")
    by_key: dict[tuple[str, int, int], RunEvidence] = {}
    for stack, paths, run_idx in MATRIX:
        name = evidence_filename(stack, paths, run_idx)
        path = raw_dir / name
        if not path.is_file():
            raise FileNotFoundError(f"missing raw evidence file: {path}")
        ev = RunEvidence.from_path(path)
        key = (ev.stack, ev.path_count, ev.run_index)
        if key != (stack, paths, run_idx):
            raise ValueError(f"{path} key mismatch {key} vs {(stack, paths, run_idx)}")
        by_key[key] = ev
    if len(by_key) != len(MATRIX):
        raise ValueError("incomplete raw evidence set")
    return by_key


def build_measured_results_csv(raw_dir: Path, out_csv: Path) -> None:
    evidence = load_all_raw(raw_dir)
    rows: list[dict[str, str | float | int]] = []
    for stack, paths, run_idx in MATRIX:
        ev = evidence[(stack, paths, run_idx)]
        med, p90, p99 = summarize_chunks(ev.chunk_wall_seconds)
        rows.append(
            {
                "stack": stack,
                "path_count": paths,
                "run_index": run_idx,
                "end_to_end_s": round(ev.end_to_end_s, 3),
                "median_chunk_s": round(med, 3),
                "p90_chunk_s": round(p90, 3),
                "p99_chunk_s": round(p99, 3),
                "chunk_errors": ev.chunk_errors,
                "usd_run": "" if ev.usd_run is None else round(ev.usd_run, 4),
                "evidence_file": evidence_filename(stack, paths, run_idx),
            }
        )

    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADER)
        writer.writeheader()
        writer.writerows(rows)