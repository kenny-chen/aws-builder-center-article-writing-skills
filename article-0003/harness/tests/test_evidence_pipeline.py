from __future__ import annotations

import json
from pathlib import Path

import pytest

from harness.evidence.build_csv import build_measured_results_csv
from harness.evidence.io_chunks import load_chunk_wall_seconds
from harness.evidence.schema import SCHEMA_VERSION, RunEvidence, evidence_filename


@pytest.fixture
def fixture_raw_dir(tmp_path: Path) -> Path:
    """Unit-test layout only — not valid article evidence."""
    chunks = tmp_path / "chunks.jsonl"
    chunks.write_text('{"chunk_id": 0, "wall_s": 10.0}\n{"chunk_id": 1, "wall_s": 12.0}\n', encoding="utf-8")
    chunk_seconds = load_chunk_wall_seconds(chunks)
    base = {
        "schema_version": SCHEMA_VERSION,
        "run_id": "unit-test",
        "region": "ap-northeast-1",
        "chunk_wall_seconds": chunk_seconds,
        "chunk_errors": 0,
        "usd_run": 1.23,
        "harness_log_path": None,
        "cost_evidence": None,
        "notes": "pytest fixture — do not cite in article",
    }
    aws = {
        "service": "batch",
        "resource_id": "test-job",
        "status": "SUCCEEDED",
        "started_at_ms": 1_700_000_000_000,
        "stopped_at_ms": 1_700_000_100_000,
    }
    end_to_end = 100.0
    raw = tmp_path / "raw"
    raw.mkdir()
    for stack in ("B", "M", "F"):
        for paths in (1_000_000, 10_000_000):
            for run_idx in (1, 2, 3):
                ev = RunEvidence(
                    **base,
                    stack=stack,
                    path_count=paths,
                    run_index=run_idx,
                    end_to_end_s=end_to_end + run_idx,
                    aws_evidence=aws,
                )
                ev.validate()
                (raw / evidence_filename(stack, paths, run_idx)).write_text(ev.to_json(), encoding="utf-8")
    return raw


def test_build_csv_matrix(fixture_raw_dir: Path, tmp_path: Path) -> None:
    out = tmp_path / "measured-results.csv"
    build_measured_results_csv(fixture_raw_dir, out)
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 19
    assert "end_to_end_s" in lines[0]


def test_run_evidence_rejects_missing_aws() -> None:
    with pytest.raises(ValueError, match="aws_evidence"):
        RunEvidence(
            schema_version=SCHEMA_VERSION,
            stack="B",
            path_count=1_000_000,
            run_index=1,
            run_id="x",
            region="ap-northeast-1",
            end_to_end_s=1.0,
            chunk_wall_seconds=[1.0],
            chunk_errors=0,
            usd_run=None,
            aws_evidence={},
        ).validate()