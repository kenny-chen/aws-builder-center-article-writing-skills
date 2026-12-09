"""Recompute published percentiles from results/samples.json.

A fresh timing run will move. This command locks the quoted run.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from wide_fanout.protocol import percentile

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "runs.json"
SAMPLES = ROOT / "results" / "samples.json"
ARTICLE = ROOT / "article.md"


def _check_row(samples: list[int], row: dict) -> None:
    if percentile(samples, 50) != row["p50_ns"]:
        raise SystemExit(f"p50 mismatch for {row.get('name')}")
    if percentile(samples, 90) != row["p90_ns"]:
        raise SystemExit(f"p90 mismatch for {row.get('name')}")
    if percentile(samples, 99) != row["p99_ns"]:
        raise SystemExit(f"p99 mismatch for {row.get('name')}")
    if min(samples) != row["min_ns"] or max(samples) != row["max_ns"]:
        raise SystemExit(f"extrema mismatch for {row.get('name')}")
    if len(samples) != row["sample_count"]:
        raise SystemExit(f"sample count mismatch for {row.get('name')}")


def main() -> None:
    runs = json.loads(RUNS.read_text(encoding="utf-8"))
    stored = json.loads(SAMPLES.read_text(encoding="utf-8"))
    article = ARTICLE.read_text(encoding="utf-8")
    for item in runs["passes"]:
        for key in ("tcp", "batch_flush", "http_hmac"):
            sample_key = f"pass{item['pass']}_{key}"
            _check_row(stored[sample_key], item[key])
    _check_row(stored["batch_drop"], runs["batch_drop"])
    for index, row in enumerate(runs["sweep"]):
        _check_row(stored[f"sweep_{index}"], row)
    for key in ("tcp_nodelay", "tcp_nagle", "tcp_workers_1", "batch_workers_1"):
        _check_row(stored[key], runs["edges"][key])
    matrix = json.loads((ROOT / "results" / "matrix.json").read_text(encoding="utf-8"))
    by_key = {(row["ticks"], row["batch"], row["flush"]): row for row in matrix["rows"]}
    cap_loss = by_key[(4999, 500, False)]
    under_ok = by_key[(4800, 400, False)]
    wide = by_key[(400, 349, False)]
    if cap_loss["missing_per_worker"] != 499 or cap_loss["alarm"] != "ALARM":
        raise SystemExit("book 4999 did not lose 499")
    if under_ok["missing_per_worker"] != 0 or under_ok["alarm"] != "OK":
        raise SystemExit("book 4800 did not keep every tick")
    if wide["missing_per_worker"] != 51:
        raise SystemExit("wide book did not lose 51")
    if matrix["aws_api_calls"] != 0:
        raise SystemExit("matrix called AWS")
    extra = json.loads((ROOT / "results" / "extra.json").read_text(encoding="utf-8"))
    extra_samples = json.loads((ROOT / "results" / "extra_samples.json").read_text(encoding="utf-8"))
    _check_row(extra_samples["shard_pace"], extra["pace"])
    _check_row(extra_samples["tcp_nagle_5000"], extra["nagle_5000"])
    required = [
        str(runs["passes"][1]["tcp"]["p99_ns"]),
        str(runs["passes"][1]["http_hmac"]["p99_ns"]),
        str(runs["passes"][1]["batch_flush"]["p99_ns"]),
        str(runs["batch_drop"]["missing_per_worker"]),
        str(runs["fees"]["idle_hour_usd"]),
        str(runs["fees"]["with_one_book_usd"]),
        runs["production"]["drop"]["alarm"],
        runs["production"]["rollback"]["alarm"],
        str(runs["production"]["drop"]["decisions"]),
        str(runs["production"]["rollback"]["decisions"]),
        str(runs["rejects"]["rejects"]),
        str(extra["burst"]["rejected"]),
        str(extra["pace"]["p99_ns"]),
        str(extra["nagle_5000"]["p99_ns"]),
        str(extra["wide"]["missing_if_flush_off"]),
        extra["root"]["hour_usd"],
        extra["shards_for_drain"]["hour_usd"],
        *matrix["locks"],
    ]
    missing = [item for item in required if item not in article]
    if missing:
        raise SystemExit("article is missing locked values: " + ", ".join(missing))
    print(f"replay_ok samples={len(stored)} locked={len(required)}")


if __name__ == "__main__":
    main()
    sys.exit(0)
