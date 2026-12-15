"""Compare distributed run aggregates to golden serial Parquet outputs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq


def _load_pv_column(path: Path) -> np.ndarray:
    table = pq.read_table(path, columns=["pv"])
    return table.column("pv").to_numpy(zero_copy_only=False).astype(np.float64)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--stack", choices=["B", "M", "F"], required=True)
    parser.add_argument("--golden-parquet", type=Path, required=True)
    parser.add_argument("--distributed-parquet", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("results/golden-compare.json"))
    args = parser.parse_args()

    if not args.golden_parquet.is_file():
        print(f"golden parquet missing: {args.golden_parquet}", file=sys.stderr)
        return 2
    if not args.distributed_parquet.is_file():
        print(f"distributed parquet missing: {args.distributed_parquet}", file=sys.stderr)
        return 2

    golden = _load_pv_column(args.golden_parquet)
    dist = _load_pv_column(args.distributed_parquet)
    if golden.shape != dist.shape:
        print(f"shape mismatch {golden.shape} vs {dist.shape}", file=sys.stderr)
        return 2

    delta = dist - golden
    mean_pv_delta_bp = float(np.mean(delta) / np.mean(golden) * 10_000) if np.mean(golden) else 0.0
    max_path_pv_delta_bp = float(np.max(np.abs(delta)) / np.mean(golden) * 10_000) if np.mean(golden) else 0.0
    tail_loss_p99_delta_bp = float(
        (np.percentile(-dist, 99) - np.percentile(-golden, 99)) / np.mean(golden) * 10_000
    )

    payload = {
        "run_id": args.run_id,
        "stack": args.stack,
        "mean_pv_delta_bp": round(mean_pv_delta_bp, 6),
        "max_path_pv_delta_bp": round(max_path_pv_delta_bp, 6),
        "tail_loss_p99_delta_bp": round(tail_loss_p99_delta_bp, 6),
        "paths": int(golden.shape[0]),
        "golden_parquet": str(args.golden_parquet),
        "distributed_parquet": str(args.distributed_parquet),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())