"""Chunk worker entrypoint — reads manifest env vars, prices barrier paths, writes PV chunk to S3."""

from __future__ import annotations

import json
import os
import sys

# Implement: load Parquet shocks, call pricer.barrier.price_paths, upload chunk parquet.
# Emit one JSONL line per chunk on stdout for the orchestrator to collect:
# {"chunk_id": N, "wall_s": <seconds>, "error": false}
REQUIRED = ("RUN_ID", "CHUNK_ID", "PATH_START", "PATH_END", "MANIFEST_URI", "OUTPUT_PREFIX")


def main() -> int:
    missing = [k for k in REQUIRED if not os.environ.get(k)]
    if missing:
        print(json.dumps({"error": "missing_env", "keys": missing}), file=sys.stderr)
        return 2
    print(json.dumps({"status": "not_implemented", "hint": "wire pricer after scenario Parquet lands in S3"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())