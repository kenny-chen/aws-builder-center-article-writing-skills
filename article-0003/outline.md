# Outline — article-0003 (orchestration shootout)

**Status:** Outline. Measured numbers bind from `results/measured-results.csv` after Phase E in `TODO.md`.

**Title (working):** Path-Dependent Macro Portfolio Monte Carlo on AWS: Batch Spot Graviton vs Step Functions Map vs Fargate — 5M Paths, Median Runtime, p99, and Cost per Run

---

## 1. Opening (~350 words)

- **Problem:** Overnight macro books with **path-dependent** barriers need millions of correlated paths; wrong orchestration blows past the risk deadline or budget.
- **Impact table (T1):** missed cutoff minutes, rerun cost, stale PV exposure — populate from production-like SLA targets and pilot runs.
- **Terminal evidence:** failed or slow run log excerpts — `[EVIDENCE PENDING]`.

## 2. Quick conclusion (~200 words)

- **T2 summary:** winning stack, median/p99 deltas vs losers, $/run at 10M paths — `[EVIDENCE PENDING]`.
- State recommendation: default orchestration + when to fall back.

## 3. What you will build (~300 words)

- **Diagram 1:** `diagram-mc-orchestration-overview.svg` — S3 paths, three orchestration stacks, aggregation, CloudWatch, Cost tags.
- **T3 components:** Scenario Runner UI, golden harness, worker image, three control planes.

## 4. Design choices (~500 words)

- **Compared stacks:** Batch Spot Graviton, Step Functions Distributed Map, Fargate+SQS.
- **T5 comparison:** wall-clock, cost, ops complexity, Spot risk, state limits.
- **Scatter or bar (design phase):** optional pre-lab complexity scores; post-lab replace with measured chart.

## 5. Implementation (~1,400 words)

- Terraform modules, ECR image, pricer library, chunking contract, seed propagation (Secrets Manager / manifest).
- **DevTool:** `devtool-scenario-runner.svg` — run_id, path count, chunk size, stack selector.
- **T4 config:** Region, instance types, Map `MaxConcurrency`, Batch `arrayProperties`, Fargate CPU/memory.

## 6. Validation (~600 words)

- **Diagram 2:** `diagram-mc-validation-path.svg` — golden serial vs distributed chunks, aggregation checkpoints.
- **T6 criteria:** same seeds, 1M/10M, ≥3 runs, metrics from CloudWatch + harness timestamps.

## 7. Measured results (~750 words)

- **T7:** median, p90, p99 wall-clock; error counts; USD/run — from CSV only.
- **Charts:** `chart-median-p99-by-stack.svg`, `chart-chunk-completion-timeline.svg`, `chart-cost-per-run-stacked.svg`.

## 8. Failures and fixes (~350 words)

- **T8 matrix:** Spot reclaim, Map history/size, Fargate scale-up lag — `[EVIDENCE PENDING]`.
- **Terminal:** `terminal-golden-vs-distributed.svg`, `terminal-submit-batch-run.svg`.

## 9. Limits (~250 words)

- **T9:** single Region, one payoff family, no CRIS portfolio ops, no model validation vs market.

## 10. Clean up (~150 words)

- **T10:** destroy order, S3 prefix verification, Cost Explorer zero ongoing compute.

## 11. Takeaway (~150 words)

- **T11:** use Batch when …; use Map when …; avoid Fargate when … — tied to T2/T7 rows.

---

## Evidence map (11 tables)

| # | File anchor in `article.md` | Source artifact |
| --- | --- | --- |
| T1 | Problem impact | SLA + pilot notes |
| T2 | Quick conclusion | `measured-results.csv` summary row |
| T3 | Components | Terraform outputs + README |
| T4 | Config | `terraform.tfvars.example` |
| T5 | Design comparison | pre/post lab |
| T6 | Validation | harness manifest |
| T7 | Measured results | `measured-results.csv` |
| T8 | Failure matrix | run logs |
| T9 | Limits | author sign-off |
| T10 | Cleanup | terraform destroy log |
| T11 | Decision | derived from T7 |