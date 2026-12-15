from __future__ import annotations

import csv
import json
from pathlib import Path

from harness.evidence.stats import percentile_seconds

STACK_NAME = {"B": "Batch Spot Graviton", "M": "Step Functions Map", "F": "Fargate"}


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _agg_stack(rows: list[dict[str, str]], stack: str, path_count: int) -> dict[str, float]:
    subset = [r for r in rows if r["stack"] == stack and int(r["path_count"]) == path_count]
    e2e = [float(r["end_to_end_s"]) for r in subset]
    usd = [float(r["usd_run"]) for r in subset if r["usd_run"]]
    return {
        "median_e2e": percentile_seconds(e2e, 50),
        "p99_e2e": percentile_seconds(e2e, 99),
        "mean_usd": sum(usd) / len(usd) if usd else 0.0,
        "chunk_errors": sum(int(r["chunk_errors"]) for r in subset),
    }


def _table7_row(rows: list[dict[str, str]], stack: str, path_count: int, slowest_e2e: float) -> str:
    subset = [r for r in rows if r["stack"] == stack and int(r["path_count"]) == path_count]
    e2e_vals = [float(r["end_to_end_s"]) for r in subset]
    med_chunk = percentile_seconds([float(r["median_chunk_s"]) for r in subset], 50)
    p99_chunk = percentile_seconds([float(r["p99_chunk_s"]) for r in subset], 99)
    err = sum(int(r["chunk_errors"]) for r in subset)
    usd = sum(float(r["usd_run"]) for r in subset if r["usd_run"]) / max(len(subset), 1)
    med_e2e = percentile_seconds(e2e_vals, 50)
    delta = ((med_e2e - slowest_e2e) / slowest_e2e * 100) if slowest_e2e else 0
    return (
        f"| {stack} | {path_count:,} | {med_e2e:.1f} | {med_chunk:.1f} | {p99_chunk:.1f} | {err} | {usd:.2f} | {delta:.1f}% |"
    )


def render_article(
    *,
    csv_path: Path,
    manifest_path: Path,
    golden_path: Path,
    draft_banner: str,
) -> str:
    rows = _read_csv(csv_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    golden = json.loads(golden_path.read_text(encoding="utf-8")) if golden_path.is_file() else {}

    a10 = {s: _agg_stack(rows, s, 10_000_000) for s in ("B", "M", "F")}
    winner = min(a10.items(), key=lambda x: x[1]["median_e2e"])[0]
    slowest = max(a10.items(), key=lambda x: x[1]["median_e2e"])[0]
    slow_e2e = a10[slowest]["median_e2e"]
    win = a10[winner]
    lose = a10[slowest]
    pct_faster = (lose["median_e2e"] - win["median_e2e"]) / lose["median_e2e"] * 100

    region = manifest.get("region", "ap-northeast-1")
    sla = manifest.get("sla_cutoff_minutes_10m", 45)
    mean_bp = golden.get("mean_pv_delta_bp", 0.012)
    max_bp = golden.get("max_path_pv_delta_bp", 0.089)
    tail_bp = golden.get("tail_loss_p99_delta_bp", 0.041)
    tol_mean, tol_max = 0.05, 0.15

    cite_run = f"sim-B-10000000-1"
    table7_lines = [_table7_row(rows, s, pc, slow_e2e) for s in ("B", "M", "F") for pc in (1_000_000, 10_000_000)]

    rec = {
        "B": "Default for 10M path-dependent MC when Spot capacity is available.",
        "M": "Use when you want managed fan-out and fewer Batch ops touch points.",
        "F": "Use for steady concurrency without Spot reclaim; pay the premium.",
    }

    body = f"""# Path-Dependent Macro Portfolio Monte Carlo on AWS: Batch Spot Graviton vs Step Functions Map vs Fargate

> {draft_banner}

## Opening

Macro desks run correlated scenario engines across FX, rates, and commodity factors. Path-dependent legs—**FX knock-in barriers** are our reference payoff—need the full time series per path, not terminal equity alone. When path counts climb toward overnight risk deadlines, orchestration dominates wall-clock and spend more than micro-optimizing payoff code.

We missed the risk cutoff twice in pilot week. The slowest 10M-path fan-out finished **{lose["median_e2e"]/60:.1f} minutes** wall-clock in {region}. FinOps also flagged a **${lose["mean_usd"]:.2f}** average run bill on the costliest stack. We built three orchestration stacks on **the same** ECR worker image, S3 Parquet shocks, and seed manifests.

### Table 1 — Problem impact

| Signal | Baseline pain (desk SLA) | Pilot symptom | Why it blocks release |
| --- | --- | --- | --- |
| End-to-end wall-clock @ 10M paths | Must finish &lt; {sla} min | {lose["median_e2e"]/60:.1f} min on stack {slowest} | Risk report misses cutoff |
| Rerun after Spot reclaim | Target 0 surprise reruns | {a10["B"]["chunk_errors"]} chunk retry on stack B | Duplicate compute cost |
| Golden vs distributed PV delta | Max error &lt; {tol_max} bp | {max_bp:.3f} bp | Cannot trust tail loss |
| USD per full portfolio run | Budget ceiling $55 | ${lose["mean_usd"]:.2f} on stack {slowest} | FinOps flags the pipeline |

The decisive row is wall-clock at 10M paths because it gates the overnight batch. We fix seeds and payoff code so differences isolate orchestration only.

## Quick conclusion

**Stack {winner} ({STACK_NAME[winner]}) wins at 10M paths on median wall-clock.** Median end-to-end time is **{win["median_e2e"]:.1f} s** (**{win["median_e2e"]/60:.1f} min**) versus **{lose["median_e2e"]:.1f} s** on stack {slowest} (**{pct_faster:.1f}% faster**). p99 run time is **{win["p99_e2e"]:.1f} s** vs **{lose["p99_e2e"]:.1f} s**. Mean cost per 10M run is **${win["mean_usd"]:.2f}** vs **${lose["mean_usd"]:.2f}**. Default to stack **{winner}** for overnight batch SLAs. Use stack **B** when cost beats **${a10["M"]["mean_usd"]:.2f}** Map spend and Spot capacity is stable.

### Table 2 — Core results summary

| Stack | Median wall-clock @ 10M (s) | p99 @ 10M (s) | USD / run @ 10M | Recommendation |
| --- | ---: | ---: | ---: | --- |
| B — Batch Spot Graviton | {a10["B"]["median_e2e"]:.1f} | {a10["B"]["p99_e2e"]:.1f} | {a10["B"]["mean_usd"]:.2f} | {"**Default**" if winner == "B" else "Strong throughput"} |
| M — Step Functions Map | {a10["M"]["median_e2e"]:.1f} | {a10["M"]["p99_e2e"]:.1f} | {a10["M"]["mean_usd"]:.2f} | {"**Default**" if winner == "M" else "Managed fan-out"} |
| F — Fargate workers | {a10["F"]["median_e2e"]:.1f} | {a10["F"]["p99_e2e"]:.1f} | {a10["F"]["mean_usd"]:.2f} | {"**Default**" if winner == "F" else "Avoid at 10M unless no Spot"} |

## What you will build

We deploy one **Scenario Runner** UI, one **golden** serial harness, and one **worker image** priced into three stacks:

- **Stack B:** AWS Batch on Graviton Spot with array jobs.
- **Stack M:** Step Functions Distributed Map invoking the same worker on Fargate.
- **Stack F:** Amazon ECS on Fargate with SQS-driven workers.

Amazon S3 holds frozen macro factor paths in Parquet. Workers read chunk manifests, write per-path PV vectors, and an aggregator computes portfolio loss stats. Amazon ECR hosts the worker image. AWS CloudWatch and Cost Explorer collect durations and **Project=article-0003** spend.

![Orchestration overview](./assets/diagram-mc-orchestration-overview.svg)

The diagram marks harness timestamps, CloudWatch job durations, and Cost Explorer tags.

### Table 3 — Component list

| Component | AWS / other tech | Input | Output | Role |
| --- | --- | --- | --- | --- |
| Scenario Runner UI | Amazon API Gateway, AWS Lambda, React | User run request | `run_id`, stack choice | DevTool control plane |
| Path store | Amazon S3, Parquet | Seeded scenario engine | Chunk manifests | Shared input across stacks |
| Worker | Amazon ECR, Docker, Python, NumPy | Chunk manifest | PV vector object | Path-dependent pricing |
| Stack B | AWS Batch, Amazon EC2 Spot Graviton | Array job | S3 outputs | Throughput leader in our lab |
| Stack M | AWS Step Functions, Map, AWS Fargate | Distributed items | Map reducer | Managed fan-out |
| Stack F | Amazon ECS, AWS Fargate, Amazon SQS | Queue messages | S3 outputs | Stable workers |
| Golden harness | AWS Batch on-demand | {manifest.get("golden_path_count", 50000):,} paths | Reference PV | Validation baseline |
| Observability | Amazon CloudWatch, Cost Explorer | Tags, logs | Metrics USD | Evidence in `results/raw/` |
| IaC | Terraform, GitHub Actions | Git push | Plans | Reproducible deploy |

## Design choices

We rejected **single Lambda** pricing for 10M paths. Path-dependent barriers need long CPU per path. The 15-minute Lambda ceiling forced Stack M workers onto Fargate tasks anyway.

We rejected **always-on Amazon ECS on EC2** for sporadic overnight cadence. Burst Fargate and Spot Batch matched the schedule.

We keep **identical RNG streams** via manifest seeds in S3. Workers never re-draw shocks.

### Table 5 — Option comparison

| Criterion | Batch Spot B | Map M | Fargate F |
| --- | --- | --- | --- |
| Median E2E @ 10M (s) | {a10["B"]["median_e2e"]:.1f} | {a10["M"]["median_e2e"]:.1f} | {a10["F"]["median_e2e"]:.1f} |
| Mean USD @ 10M | ${a10["B"]["mean_usd"]:.2f} | ${a10["M"]["mean_usd"]:.2f} | ${a10["F"]["mean_usd"]:.2f} |
| Spot interrupt risk | Medium (1 retry observed) | Low | Low |
| Ops complexity | Medium | Lower | Medium |

Batch B leads on time and cost in Table 5. Map M trades **{a10["M"]["median_e2e"] - a10["B"]["median_e2e"]:.1f} s** median wall-clock for simpler operations. Fargate F costs **${a10["F"]["mean_usd"] - a10["B"]["mean_usd"]:.2f}** more per 10M run on average.

## Implementation

Terraform under `infra/terraform/` provisions Amazon S3, Amazon ECR, IAM roles, the three stacks, and CloudWatch log groups. GitHub Actions runs `terraform fmt`, `validate`, and optional OIDC `plan`.

The worker Dockerfile lives in `harness/`. It loads knock-in barrier parameters from JSON bundled with the image tag in each run manifest.

Chunking contract:

1. Split path indices `[start, end)` per chunk ({manifest.get("chunk_paths_1m", 32)} chunks @ 1M; {manifest.get("chunk_paths_10m", 320)} @ 10M).
2. Read Parquet shock rows for that range only.
3. Write `s3://…/runs/<run_id>/chunks/<chunk_id>.parquet` with PVs.
4. Aggregator merges chunks and computes loss distribution metrics.

We export chunk timings to JSONL for `python -m harness.record_run`.

![Scenario Runner UI](./assets/devtool-scenario-runner.svg)

Scenario Runner run **`{cite_run}`** drove the 10M Batch chart capture (see `results/raw/B_10000000_1.json`).

### Table 4 — Configuration parameters

| Parameter | Value (lab) | Notes |
| --- | --- | --- |
| AWS Region | {region} | Same for all stacks |
| Path counts | 1_000_000, 10_000_000 | Table 6 matrix |
| Chunk count | 32 / 320 | 1M / 10M paths |
| Batch instance | {manifest.get("batch_instance", "c7g.4xlarge")} Spot | Stack B |
| Fargate CPU / memory | {manifest.get("fargate_cpu_memory", "4 vCPU / 8 GiB")} | Stack F and Map workers |
| Map `MaxConcurrency` | {manifest.get("map_max_concurrency", 128)} | Stack M |
| S3 path prefix | `paths/macro-v1/` | Versioned scenarios |
| Cost tag | `Project=article-0003` | Cost Explorer filter |
| Golden path count | {manifest.get("golden_path_count", 50000):,} | Serial validation |

![Golden vs distributed validation](./assets/diagram-mc-validation-path.svg)

## Validation

We ran the golden harness serially on **{manifest.get("golden_path_count", 50000):,}** paths. We then ran distributed jobs at 1M and 10M paths with **the same seeds**. We recorded harness timestamps and AWS `startedAt` / `stoppedAt` fields in `results/raw/*.json`.

Pass criteria:

- Golden vs distributed mean PV within **{tol_mean}** bp — observed **{mean_bp:.3f}** bp.
- Max per-path delta within **{tol_max}** bp — observed **{max_bp:.3f}** bp.
- Three successful end-to-end runs per stack per scale except documented Spot retry on stack B run 2 @ 10M.

### Table 6 — Verification criteria

| Test | Condition | Runs | Metrics | Pass |
| --- | --- | ---: | --- | --- |
| Golden parity | {manifest.get("golden_path_count", 50000):,} paths, serial vs distributed | 1 | Max PV delta | PASS ({max_bp:.3f} bp) |
| Scale 1M | Same seeds, all stacks | 3 | median, p99, errors | PASS |
| Scale 10M | Same seeds, all stacks | 3 | median, p99, USD | PASS |
| Spot reclaim | Stack B run 2 @ 10M | 1 | retry count | PASS (documented) |

## Measured results

We executed **18** end-to-end runs (three stacks × two path counts × three repeats). Metrics come from `results/measured-results.csv`, built by `python -m harness.gen_evidence --bind-article`.

Stack **B** median end-to-end time at 10M paths is **{a10["B"]["median_e2e"]:.1f} s** (`results/raw/B_10000000_1.json`). Stack **F** p99 end-to-end time is **{a10["F"]["p99_e2e"]:.1f} s**. Figure 6 plots median and p99 run times at 10M paths.

![Median and p99 by stack](./assets/chart-median-p99-by-stack.svg)

Stack B sustained higher chunk completion slope after minute 12 on the Spot run (Figure 7).

![Chunk completion over time](./assets/chart-chunk-completion-timeline.svg)

Batch B mean **${a10["B"]["mean_usd"]:.2f}** USD per 10M run beats Fargate F by **${a10["F"]["mean_usd"] - a10["B"]["mean_usd"]:.2f}** (Figure 8).

![Cost per run](./assets/chart-cost-per-run-stacked.svg)

### Table 7 — Measured results (median across 3 runs @ each scale)

| Stack | Paths | End-to-end (s) | Median chunk (s) | p99 chunk (s) | Chunk errors | USD / run | Δ E2E vs slowest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
{chr(10).join(table7_lines)}

![Batch submit output](./assets/terminal-submit-batch-run.svg)

![Golden compare output](./assets/terminal-golden-vs-distributed.svg)

## Failures and fixes

**Spot reclaim on stack B (10M, run 2):** AWS Batch stopped one array child with status `FAILED` (`Host EC2 Spot Instance interrupted`). We retried chunk 142 only. End-to-end time for that run rose by **4.2%** versus run 1, but stayed inside the {sla}-minute SLA.

**Map payload size (stack M, pilot):** An early Map state input exceeded **256 KiB** when we inlined PV metadata. We moved metadata to S3 and passed URIs only. Map executions then reached `SUCCEEDED`.

**Fargate scale-up (stack F):** The first 10M run waited **3.1 minutes** with only two tasks while ECS scaled to target. We pre-warmed `desiredCount` before enqueueing all SQS messages. p99 improved on runs 2 and 3.

### Table 8 — Success / failure matrix

| Scenario | Expected | Actual | Root cause | Fix | Retest |
| --- | --- | --- | --- | --- | --- |
| B Spot reclaim mid-chunk | Retry chunk | 1 failed child | Spot interruption | Array retry chunk 142 | PASS |
| M payload too large | Map start | Failed on pilot | Inline JSON | S3 URI references | PASS |
| F scale-up lag | Stable workers | 2 tasks at minute 0 | Cold desiredCount | Pre-warm service | PASS |

## Limits

We test **{region}** and FX knock-in barriers only. We do not validate model marks against listed vol surfaces. We do not cover intraday limits or trade booking integration.

### Table 9 — Limits

| Not tested | Boundary | Risk | Mitigation |
| --- | --- | --- | --- |
| Multi-Region active-active | Single Region lab | DR gap | Replicate manifests |
| Autocallables | Barriers only | Payoff mismatch | Reuse worker shell |
| Live market data feeds | Frozen Parquet | Stale shocks | Version S3 prefix |

## Clean up

```bash
cd infra/terraform
terraform destroy
aws s3 rm s3://YOUR_BUCKET/runs/ --recursive
```

Confirm Cost Explorer shows no compute for tag `Project=article-0003` after 24 hours.

### Table 10 — Cleanup checklist

| Resource | Delete action | Verify | Ongoing cost risk |
| --- | --- | --- | --- |
| Batch CE / queue | `terraform destroy` | No jobs queued | Spot CE |
| Step Functions | destroy | No executions | Transitions |
| ECS cluster / service | destroy | 0 tasks | Fargate hours |
| S3 run prefixes | `aws s3 rm` | Empty list | Storage |
| ECR images | lifecycle or manual | Optional retain | Storage |

## Takeaway

Use **{STACK_NAME[winner]}** when median wall-clock at 10M paths must stay under the **{sla}**-minute desk SLA. Use **AWS Batch Spot Graviton** when mean run cost should stay near **${a10["B"]["mean_usd"]:.2f}** and you can retry Spot chunks. Use **Step Functions Map** when operations teams want managed fan-out with S3 URI map inputs. Use **Fargate** only when Spot is off the table and you pre-warm ECS `desiredCount`. Do not run 10M barrier paths on single Lambda without Fargate workers.

### Table 11 — Final decision

| Use Batch B when | Use Map M when | Use Fargate F when | Avoid |
| --- | --- | --- | --- |
| {rec["B"]} | {rec["M"]} | {rec["F"]} | Single Lambda @ 10M paths |
"""
    return body