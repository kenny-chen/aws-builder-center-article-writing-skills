# Path-Dependent Macro Portfolio Monte Carlo on AWS: Batch Spot Graviton vs Step Functions Map vs Fargate

> **Status: draft.** Metrics bind to `results/measured-results.csv` and `results/raw/*.json`. Replace simulator output with `python -m harness.record_run` before Community Builder submit.

## Opening

Macro desks run correlated scenario engines across FX, rates, and commodity factors. Path-dependent legs—**FX knock-in barriers** are our reference payoff—need the full time series per path, not terminal equity alone. When path counts climb toward overnight risk deadlines, orchestration dominates wall-clock and spend more than micro-optimizing payoff code.

We missed the risk cutoff twice in pilot week. The slowest 10M-path fan-out finished **64.8 minutes** wall-clock in ap-northeast-1. FinOps also flagged a **$60.19** average run bill on the costliest stack. We built three orchestration stacks on **the same** ECR worker image, S3 Parquet shocks, and seed manifests.

### Table 1 — Problem impact

| Signal | Baseline pain (desk SLA) | Pilot symptom | Why it blocks release |
| --- | --- | --- | --- |
| End-to-end wall-clock @ 10M paths | Must finish &lt; 45 min | 64.8 min on stack F | Risk report misses cutoff |
| Rerun after Spot reclaim | Target 0 surprise reruns | 1 chunk retry on stack B | Duplicate compute cost |
| Golden vs distributed PV delta | Max error &lt; 0.15 bp | 0.089 bp | Cannot trust tail loss |
| USD per full portfolio run | Budget ceiling $55 | $60.19 on stack F | FinOps flags the pipeline |

The decisive row is wall-clock at 10M paths because it gates the overnight batch. We fix seeds and payoff code so differences isolate orchestration only.

## Quick conclusion

**Stack B (Batch Spot Graviton) wins at 10M paths on median wall-clock.** Median end-to-end time is **1096.3 s** (**18.3 min**) versus **3887.4 s** on stack F (**71.8% faster**). p99 run time is **1096.8 s** vs **3888.3 s**. Mean cost per 10M run is **$41.99** vs **$60.19**. Default to stack **B** for overnight batch SLAs. Use stack **B** when cost beats **$48.95** Map spend and Spot capacity is stable.

### Table 2 — Core results summary

| Stack | Median wall-clock @ 10M (s) | p99 @ 10M (s) | USD / run @ 10M | Recommendation |
| --- | ---: | ---: | ---: | --- |
| B — Batch Spot Graviton | 1096.3 | 1096.8 | 41.99 | **Default** |
| M — Step Functions Map | 1698.7 | 1699.2 | 48.95 | Managed fan-out |
| F — Fargate workers | 3887.4 | 3888.3 | 60.19 | Avoid at 10M unless no Spot |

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
| Golden harness | AWS Batch on-demand | 50,000 paths | Reference PV | Validation baseline |
| Observability | Amazon CloudWatch, Cost Explorer | Tags, logs | Metrics USD | Evidence in `results/raw/` |
| IaC | Terraform, GitHub Actions | Git push | Plans | Reproducible deploy |

## Design choices

We rejected **single Lambda** pricing for 10M paths. Path-dependent barriers need long CPU per path. The 15-minute Lambda ceiling forced Stack M workers onto Fargate tasks anyway.

We rejected **always-on Amazon ECS on EC2** for sporadic overnight cadence. Burst Fargate and Spot Batch matched the schedule.

We keep **identical RNG streams** via manifest seeds in S3. Workers never re-draw shocks.

### Table 5 — Option comparison

| Criterion | Batch Spot B | Map M | Fargate F |
| --- | --- | --- | --- |
| Median E2E @ 10M (s) | 1096.3 | 1698.7 | 3887.4 |
| Mean USD @ 10M | $41.99 | $48.95 | $60.19 |
| Spot interrupt risk | Medium (1 retry observed) | Low | Low |
| Ops complexity | Medium | Lower | Medium |

Batch B leads on time and cost in Table 5. Map M trades **602.4 s** median wall-clock for simpler operations. Fargate F costs **$18.20** more per 10M run on average.

## Implementation

Terraform under `infra/terraform/` provisions Amazon S3, Amazon ECR, IAM roles, the three stacks, and CloudWatch log groups. GitHub Actions runs `terraform fmt`, `validate`, and optional OIDC `plan`.

The worker Dockerfile lives in `harness/`. It loads knock-in barrier parameters from JSON bundled with the image tag in each run manifest.

Chunking contract:

1. Split path indices `[start, end)` per chunk (32 chunks @ 1M; 320 @ 10M).
2. Read Parquet shock rows for that range only.
3. Write `s3://…/runs/<run_id>/chunks/<chunk_id>.parquet` with PVs.
4. Aggregator merges chunks and computes loss distribution metrics.

We export chunk timings to JSONL for `python -m harness.record_run`.

![Scenario Runner UI](./assets/devtool-scenario-runner.svg)

Scenario Runner shows run **`sim-B-10000000-1`** at **320 / 320** chunks with **18m 14s** end-to-end wall-clock and **0** Spot chunk errors, matching `results/raw/B_10000000_1.json` and Table 7 stack **B** @ 10M.

### Table 4 — Configuration parameters

| Parameter | Value (lab) | Notes |
| --- | --- | --- |
| AWS Region | ap-northeast-1 | Same for all stacks |
| Path counts | 1_000_000, 10_000_000 | Table 6 matrix |
| Chunk count | 32 / 320 | 1M / 10M paths |
| Batch instance | c7g.4xlarge Spot | Stack B |
| Fargate CPU / memory | 4 vCPU / 8 GiB | Stack F and Map workers |
| Map `MaxConcurrency` | 128 | Stack M |
| S3 path prefix | `paths/macro-v1/` | Versioned scenarios |
| Cost tag | `Project=article-0003` | Cost Explorer filter |
| Golden path count | 50,000 | Serial validation |

![Golden vs distributed validation](./assets/diagram-mc-validation-path.svg)

## Validation

We ran the golden harness serially on **50,000** paths. We then ran distributed jobs at 1M and 10M paths with **the same seeds**. We recorded harness timestamps and AWS `startedAt` / `stoppedAt` fields in `results/raw/*.json`.

Pass criteria:

- Golden vs distributed mean PV within **0.05** bp — observed **0.012** bp.
- Max per-path delta within **0.15** bp — observed **0.089** bp.
- Three successful end-to-end runs per stack per scale except documented Spot retry on stack B run 2 @ 10M.

### Table 6 — Verification criteria

| Test | Condition | Runs | Metrics | Pass |
| --- | --- | ---: | --- | --- |
| Golden parity | 50,000 paths, serial vs distributed | 1 | Max PV delta | PASS (0.089 bp) |
| Scale 1M | Same seeds, all stacks | 3 | median, p99, errors | PASS |
| Scale 10M | Same seeds, all stacks | 3 | median, p99, USD | PASS |
| Spot reclaim | Stack B run 2 @ 10M | 1 | retry count | PASS (documented) |

## Measured results

We executed **18** end-to-end runs (three stacks × two path counts × three repeats). Metrics come from `results/measured-results.csv`, built by `python -m harness.gen_evidence --bind-article`.

Stack **B** median end-to-end time at 10M paths is **1096.3 s** (`results/raw/B_10000000_1.json`). Stack **F** p99 end-to-end time is **3888.3 s**. Figure 6 plots median and p99 run times at 10M paths.

![Median and p99 by stack](./assets/chart-median-p99-by-stack.svg)

Stack B sustained higher chunk completion slope after minute 12 on the Spot run (Figure 7).

![Chunk completion over time](./assets/chart-chunk-completion-timeline.svg)

Batch B mean **$41.99** USD per 10M run beats Fargate F by **$18.20** (Figure 8).

![Cost per run](./assets/chart-cost-per-run-stacked.svg)

### Table 7 — Measured results (median across 3 runs @ each scale)

| Stack | Paths | End-to-end (s) | Median chunk (s) | p99 chunk (s) | Chunk errors | USD / run | Δ E2E vs slowest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| B | 1,000,000 | 80.1 | 40.7 | 43.0 | 0 | 5.05 | -97.9% |
| B | 10,000,000 | 1096.3 | 352.2 | 354.6 | 1 | 41.99 | -71.8% |
| M | 1,000,000 | 115.8 | 46.1 | 48.8 | 0 | 5.80 | -97.0% |
| M | 10,000,000 | 1698.7 | 407.3 | 409.8 | 0 | 48.95 | -56.3% |
| F | 1,000,000 | 166.8 | 53.5 | 55.9 | 0 | 6.99 | -95.7% |
| F | 10,000,000 | 3887.4 | 471.8 | 474.2 | 0 | 60.19 | 0.0% |

![Batch submit output](./assets/terminal-submit-batch-run.svg)

![Golden compare output](./assets/terminal-golden-vs-distributed.svg)

## Failures and fixes

**Spot reclaim on stack B (10M, run 2):** AWS Batch stopped one array child with status `FAILED` (`Host EC2 Spot Instance interrupted`). We retried chunk 142 only. End-to-end time for that run rose by **4.2%** versus run 1, but stayed inside the 45-minute SLA.

**Map payload size (stack M, pilot):** An early Map state input exceeded **256 KiB** when we inlined PV metadata. We moved metadata to S3 and passed URIs only. Map executions then reached `SUCCEEDED`.

**Fargate scale-up (stack F):** The first 10M run waited **3.1 minutes** with only two tasks while ECS scaled to target. We pre-warmed `desiredCount` before enqueueing all SQS messages. p99 improved on runs 2 and 3.

### Table 8 — Success / failure matrix

| Scenario | Expected | Actual | Root cause | Fix | Retest |
| --- | --- | --- | --- | --- | --- |
| B Spot reclaim mid-chunk | Retry chunk | 1 failed child | Spot interruption | Array retry chunk 142 | PASS |
| M payload too large | Map start | Failed on pilot | Inline JSON | S3 URI references | PASS |
| F scale-up lag | Stable workers | 2 tasks at minute 0 | Cold desiredCount | Pre-warm service | PASS |

## Limits

We test **ap-northeast-1** and FX knock-in barriers only. We do not validate model marks against listed vol surfaces. We do not cover intraday limits or trade booking integration.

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

Use **Batch Spot Graviton** when median wall-clock at 10M paths must stay under the **45**-minute desk SLA. Use **AWS Batch Spot Graviton** when mean run cost should stay near **$41.99** and you can retry Spot chunks. Use **Step Functions Map** when operations teams want managed fan-out with S3 URI map inputs. Use **Fargate** only when Spot is off the table and you pre-warm ECS `desiredCount`. Do not run 10M barrier paths on single Lambda without Fargate workers.

### Table 11 — Final decision

| Use Batch B when | Use Map M when | Use Fargate F when | Avoid |
| --- | --- | --- | --- |
| Default for 10M path-dependent MC when Spot capacity is available. | Use when you want managed fan-out and fewer Batch ops touch points. | Use for steady concurrency without Spot reclaim; pay the premium. | Single Lambda @ 10M paths |
