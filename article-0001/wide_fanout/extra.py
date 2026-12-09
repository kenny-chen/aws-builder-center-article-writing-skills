"""Extra measured bounds that do not retouch the locked three passes."""

from __future__ import annotations

import json
from pathlib import Path

from wide_fanout.bounds import burst_accept, pace_shard, request_groups
from wide_fanout.measure import run_tcp
from wide_fanout.pricing import root_hour, shards_for_rate
from wide_fanout.protocol import TICKS, WORKERS, change_pct, percentile

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "runs.json"
OUT = ROOT / "results" / "extra.json"
SAMPLES = ROOT / "results" / "extra_samples.json"


def _row(samples: list[int], name: str) -> dict:
    return {
        "name": name,
        "min_ns": min(samples),
        "p50_ns": percentile(samples, 50),
        "p90_ns": percentile(samples, 90),
        "p99_ns": percentile(samples, 99),
        "max_ns": max(samples),
        "sample_count": len(samples),
    }


def main() -> None:
    runs = json.loads(RUNS.read_text(encoding="utf-8"))
    head = runs["passes"][1]["batch_flush"]
    record_bytes = runs["limits"]["json_seq_last_bytes"]
    burst = burst_accept(head["loop_ns"], TICKS, record_bytes)
    wide = request_groups(400, 30_000)
    small = request_groups(TICKS, record_bytes)
    print("pace")
    paced = pace_shard(TICKS)
    pace_samples = paced.pop("samples_ns")
    print("nagle")
    nagle = run_tcp(TICKS, WORKERS, False)
    nagle_row = _row(nagle.samples_ns, "tcp_nagle_5000")
    nagle_row["missing_per_worker"] = nagle.missing_per_worker
    nagle_row["delivered_per_worker"] = nagle.delivered_per_worker
    base = runs["passes"][1]["tcp"]["p99_ns"]
    nagle_row["change_pct_vs_tcp_p99"] = change_pct(base, nagle_row["p99_ns"])
    report = {
        "burst": burst,
        "wide": wide,
        "small_request": small,
        "pace": paced,
        "nagle_5000": nagle_row,
        "root": root_hour(),
        "shards_for_drain": shards_for_rate(head["ticks_per_s"]),
        "aws_api_calls": 0,
    }
    OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    SAMPLES.write_text(
        json.dumps({"shard_pace": pace_samples, "tcp_nagle_5000": nagle.samples_ns}),
        encoding="utf-8",
    )
    print(
        f"burst accepted {burst['accepted']} rejected {burst['rejected']} "
        f"pace_p99 {paced['p99_ns']} nagle_p99 {nagle_row['p99_ns']} "
        f"wide_tail {wide['missing_if_flush_off']} root {report['root']['hour_usd']}"
    )


if __name__ == "__main__":
    main()
