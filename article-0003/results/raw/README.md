# results/raw/

One JSON file per matrix cell, produced only by `python -m harness.evidence.record_run` after a succeeded AWS job.

| File | Meaning |
| --- | --- |
| `B_1000000_1.json` | Stack Batch, 1M paths, run 1 |
| … | … |
| `F_10000000_3.json` | Stack Fargate, 10M paths, run 3 |

Do **not** hand-edit `end_to_end_s` or `chunk_wall_seconds`. Those fields must come from:

1. **AWS APIs** — `started_at_ms` / `stopped_at_ms` on Batch, Step Functions, or ECS.
2. **Harness export** — `results/logs/chunks_<stack>_<paths>_<run>.jsonl` with `wall_s` per chunk.

Optional: `--fetch-cost` adds Cost Explorer `usd_run` for tag `Project=article-0003`.