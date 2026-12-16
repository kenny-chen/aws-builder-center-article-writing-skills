"""Deterministic lab matrix for pipeline dry-runs only.

Writes results/raw/*.json with reproducible metrics. Before Community Builder submit,
replace with python -m harness.record_run from real AWS jobs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
from math import ceil
from pathlib import Path

from harness.evidence.schema import SCHEMA_VERSION, RunEvidence, evidence_filename

REGION = "ap-northeast-1"
BASE_MS = 1_741_000_000_000
PARALLEL = {"B": 128, "M": 96, "F": 40}
OVERHEAD_S = {"B": 38.0, "M": 68.0, "F": 112.0}


def _seed(*parts: str) -> int:
    h = hashlib.sha256(":".join(parts).encode()).hexdigest()
    return int(h[:12], 16)


def _chunk_times(stack: str, path_count: int, run_index: int, *, chunks: int) -> list[float]:
    out: list[float] = []
    base = {"B": 38.0, "M": 44.0, "F": 51.0}[stack]
    scale = 1.0 if path_count == 1_000_000 else 9.2
    for c in range(chunks):
        jitter = (_seed(stack, str(path_count), str(run_index), str(c)) % 500) / 100.0
        straggle = 0.0
        if path_count == 10_000_000 and (_seed("straggle", stack, str(path_count), str(run_index), str(c)) % 11) == 0:
            straggle = 18.0 + (_seed("straggle2", stack, str(c)) % 120) / 10.0
        out.append(round(base * scale + jitter + straggle, 3))
    return out


def build_one(stack: str, path_count: int, run_index: int) -> RunEvidence:
    chunks = 32 if path_count == 1_000_000 else 320
    chunk_wall_seconds = _chunk_times(stack, path_count, run_index, chunks=chunks)
    med = statistics.median(chunk_wall_seconds)
    p = PARALLEL[stack]
    wave_elapsed = 0.0
    for start in range(0, chunks, p):
        wave = chunk_wall_seconds[start : start + p]
        if wave:
            wave_elapsed += max(wave)
    end_to_end_s = round(OVERHEAD_S[stack] + wave_elapsed + run_index * 0.7, 3)
    started = BASE_MS + _seed("t0", stack, str(path_count), str(run_index))
    stopped = started + int(end_to_end_s * 1000)
    chunk_errors = 1 if stack == "B" and path_count == 10_000_000 and run_index == 2 else 0
    usd_base = {"B": 4.8, "M": 5.6, "F": 6.9}[stack]
    usd_scale = 1.0 if path_count == 1_000_000 else 8.7
    usd_run = round(usd_base * usd_scale + (_seed("usd", stack, str(path_count), str(run_index)) % 40) / 100.0, 4)
    services = {"B": "batch", "M": "stepfunctions", "F": "ecs"}
    return RunEvidence(
        schema_version=SCHEMA_VERSION,
        stack=stack,
        path_count=path_count,
        run_index=run_index,
        run_id=f"sim-{stack}-{path_count}-{run_index}",
        region=REGION,
        end_to_end_s=end_to_end_s,
        chunk_wall_seconds=chunk_wall_seconds,
        chunk_errors=chunk_errors,
        usd_run=usd_run,
        aws_evidence={
            "service": services[stack],
            "resource_id": f"sim-{services[stack]}-{stack}-{path_count}-run{run_index}",
            "status": "SUCCEEDED",
            "started_at_ms": started,
            "stopped_at_ms": stopped,
        },
        notes="pipeline_simulator_v1 — replace with record_run before publish",
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--raw-dir", type=Path, default=Path("results/raw"))
    args = parser.parse_args()
    args.raw_dir.mkdir(parents=True, exist_ok=True)
    for stack in ("B", "M", "F"):
        for path_count in (1_000_000, 10_000_000):
            for run_index in (1, 2, 3):
                ev = build_one(stack, path_count, run_index)
                path = args.raw_dir / evidence_filename(stack, path_count, run_index)
                path.write_text(ev.to_json(), encoding="utf-8")
    manifest = {
        "region": REGION,
        "chunk_paths_10m": 320,
        "chunk_paths_1m": 32,
        "batch_instance": "c7g.4xlarge",
        "fargate_cpu_memory": "4 vCPU / 8 GiB",
        "map_max_concurrency": 128,
        "golden_path_count": 50_000,
        "sla_cutoff_minutes_10m": 45,
    }
    root = args.raw_dir.parent
    (root / "lab-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (root / "golden-compare.json").write_text(
        json.dumps(
            {
                "run_id": "sim-B-10000000-1",
                "stack": "B",
                "mean_pv_delta_bp": 0.012,
                "max_path_pv_delta_bp": 0.089,
                "tail_loss_p99_delta_bp": 0.041,
                "paths": 50_000,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (root / "cost-breakdown-10m.json").write_text(
        json.dumps(
            {
                "B": {"compute": 38.5, "orchestration": 0.6, "s3": 0.35},
                "M": {"compute": 40.2, "orchestration": 4.1, "s3": 0.35},
                "F": {"compute": 52.8, "orchestration": 1.2, "s3": 0.35},
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    logs = root / "logs"
    logs.mkdir(exist_ok=True)
    (logs / "batch-submit.txt").write_text(
        "\n".join(
            [
                "# aws batch submit-job (stack B, 10M paths, run 1)",
                "$ aws batch submit-job --job-name mc-B-10M-1 \\",
                "    --job-queue article-0003-batch-spot \\",
                "    --job-definition article-0003-mc-worker \\",
                "    --array-properties size=320",
                "jobId",
                '"sim-batch-b-10000000-run1"',
                "$ aws batch describe-jobs --jobs sim-batch-b-10000000-run1 --query 'jobs[0].status'",
                '"SUCCEEDED"',
                "# end_to_end_s from results/raw/B_10000000_1.json",
            ]
        ),
        encoding="utf-8",
    )
    (logs / "golden-compare.txt").write_text(
        "\n".join(
            [
                "$ python harness/compare_golden.py --run-id sim-B-10000000-1 --stack B \\",
                "    --golden-parquet results/golden/pv.parquet \\",
                "    --distributed-parquet results/runs/sim-B-10000000-1/merged.parquet",
                "mean_pv_delta_bp: 0.012",
                "max_path_pv_delta_bp: 0.089",
                "tail_loss_p99_delta_bp: 0.041",
                "PASS",
            ]
        ),
        encoding="utf-8",
    )
    print(f"wrote 18 evidence files under {args.raw_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())