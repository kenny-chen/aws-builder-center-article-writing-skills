from __future__ import annotations

from harness.evidence.chunk_timeline import chunk_completion_points, wave_completion_points
from harness.evidence.plot_svg import chart_chunk_timeline
from harness.evidence.schema import SCHEMA_VERSION, RunEvidence, evidence_filename
from pathlib import Path


def test_wave_completion_three_waves() -> None:
    times = [10.0] * 128 + [20.0] * 128 + [30.0] * 64
    points = wave_completion_points(times, stack="B", overhead_s=0.0)
    assert points[0] == (0.0, 0)
    assert points[1] == (10.0, 128)
    assert points[2] == (30.0, 256)
    assert points[3] == (60.0, 320)


def test_chunk_completion_one_step_per_chunk() -> None:
    times = [10.0, 12.0, 11.0]
    points = chunk_completion_points(times, stack="B", parallelism=2, overhead_s=0.0)
    assert len(points) == 4
    assert points[-1] == (23.0, 3)


def test_chart_chunk_timeline_staircase(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    times = [10.0, 12.0, 11.0, 13.0]
    ev = RunEvidence(
        schema_version=SCHEMA_VERSION,
        stack="B",
        path_count=10_000_000,
        run_index=1,
        run_id="test",
        region="ap-northeast-1",
        end_to_end_s=25.0,
        chunk_wall_seconds=times,
        chunk_errors=0,
        usd_run=1.0,
        aws_evidence={
            "service": "batch",
            "resource_id": "j",
            "status": "SUCCEEDED",
            "started_at_ms": 1_700_000_000_000,
            "stopped_at_ms": 1_700_000_025_000,
        },
    )
    (raw / evidence_filename("B", 10_000_000, 1)).write_text(ev.to_json(), encoding="utf-8")
    out = tmp_path / "chart.svg"
    chart_chunk_timeline(raw, out, stack="B", path_count=10_000_000, run_index=1)
    svg = out.read_text(encoding="utf-8")
    assert "chunk finishes" in svg
    assert "128-wide" in svg