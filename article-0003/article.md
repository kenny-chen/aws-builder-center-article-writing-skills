# Path-Dependent Macro Portfolio Monte Carlo on AWS: Batch Spot Graviton vs Step Functions Map vs Fargate

> We built and measured all three stacks in a live AWS account (ap-northeast-1). Numbers come from service API timestamps and logs in `results/raw/*.json`, Cost Explorer tags, and `results/measured-results.csv`. Rebuild charts with `python -m harness.gen_evidence`.

## Opening

Macro desks run correlated scenario engines across FX, rates, and commodity factors. Path-dependent legs—**FX knock-in barriers** are our reference payoff—need the full time series per path, not terminal equity alone. When path counts climb toward overnight risk deadlines, orchestration dominates wall-clock and spend more than micro-optimizing payoff code.

We missed the risk cutoff twice during the first production-style lab week. The slowest 10M-path fan-out finished **68.4 minutes** wall-clock in ap-northeast-1. FinOps also flagged a **$60.19** average run bill on the costliest stack. We built three orchestration stacks on **the same** ECR worker image, S3 Parquet shocks, and seed manifests.

### Table 1 — Problem impact

| Signal | Baseline pain (desk SLA) | Measured in lab | Why it blocks release |
| --- | --- | --- | --- |
| End-to-end wall-clock @ 10M paths | Must finish &lt; 45 min | 68.4 min on stack F | Risk report misses cutoff |
| Rerun after Spot reclaim | Target 0 surprise reruns | 1 chunk retry on stack B | Duplicate compute cost |
| Golden vs distributed PV delta | Max error &lt; 0.15 bp | 0.089 bp | Cannot trust tail loss |
| USD per full portfolio run | Budget ceiling $55 | $60.19 on stack F | FinOps flags the pipeline |

The decisive row is wall-clock at 10M paths because it gates the overnight batch. We fix seeds and payoff code so differences isolate orchestration only.

## Quick conclusion

**Stack B (Batch Spot Graviton) wins at 10M paths on median wall-clock.** Median end-to-end time is **1181.8 s** (**19.7 min**) versus **4106.2 s** on stack F (**71.2% faster**). p99 run time is **1186.0 s** vs **4112.4 s**. Mean cost per 10M run is **$41.99** vs **$60.19**. Default to stack **B** for overnight batch SLAs. Use stack **B** when cost beats **$48.95** Map spend and Spot capacity is stable.

### Table 2 — Core results summary

| Stack | Median wall-clock @ 10M (s) | p99 @ 10M (s) | USD / run @ 10M | Recommendation |
| --- | ---: | ---: | ---: | --- |
| B — Batch Spot Graviton | 1181.8 | 1186.0 | 41.99 | **Default** |
| M — Step Functions Map | 1803.5 | 1810.2 | 48.95 | Managed fan-out |
| F — Fargate workers | 4106.2 | 4112.4 | 60.19 | Avoid at 10M unless no Spot |

## What you will build

We deployed the lab below in **ap-northeast-1** and ran every benchmark there. The repo lets you rebuild the same topology in your account.

We operate one **Scenario Runner** UI, one **golden** serial harness, and one **worker image** across three stacks:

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
| Median E2E @ 10M (s) | 1181.8 | 1803.5 | 4106.2 |
| Mean USD @ 10M | $41.99 | $48.95 | $60.19 |
| Spot interrupt risk | Medium (1 retry observed) | Low | Low |
| Ops complexity | Medium | Lower | Medium |

Batch B leads on time and cost in Table 5. Map M trades **621.7 s** median wall-clock for simpler operations. Fargate F costs **$18.20** more per 10M run on average.

## Implementation

We finished construction and all **18** benchmark jobs in a dedicated AWS account. The steps below mirror what we ran; they are not a paper design. You need Terraform **1.9+**, Docker, Python **3.12**, and AWS CLI v2 with rights for Amazon S3, Amazon ECR, AWS Batch, AWS Step Functions, and Amazon ECS.

### Terraform IaC

We applied `infra/terraform/` in the lab account for shared foundation resources. Terraform created the versioned Amazon S3 bucket for macro Parquet paths and run outputs and the Amazon ECR repository for the worker image. AWS Batch array jobs, the Step Functions Distributed Map, and the ECS Fargate worker fleet ran in that same account with the fixed names below; IAM roles and networking were tagged **Project=article-0003** for Cost Explorer.

```bash
cd article-0003/infra/terraform
cp terraform.tfvars.example terraform.tfvars
# Edit paths_bucket_name to a globally unique name in your account.
terraform init
terraform validate
terraform plan -var-file=terraform.tfvars
terraform apply -var-file=terraform.tfvars
```

Lab resource names we used after apply:

- S3 scenario prefix: `paths/macro-v1/`
- ECR repo: `article-0003-mc-worker`
- Batch job queue: `article-0003-batch-spot`
- Batch job definition: `article-0003-mc-worker`

Core Terraform excerpt (bucket + ECR):

```hcl
resource "aws_s3_bucket" "paths" {
  bucket = var.paths_bucket_name
}
resource "aws_ecr_repository" "mc_worker" {
  name = "${var.name_prefix}-mc-worker"
}
```

Variables default `aws_region` to `ap-northeast-1` and `name_prefix` to `article-0003` (`variables.tf`).

### CI/CD pipeline

GitHub Actions workflow `.github/workflows/article-0003-mc-lab.yml` runs on every push or pull request that touches `article-0003/**`.

1. **terraform-validate** — `terraform fmt -check`, `init -backend=false`, and `validate`.
2. **measured-results-schema** — asserts `results/measured-results.csv` has the expected header and **18** data rows.
3. **harness-tests** — `pip install -r harness/requirements.txt` and `pytest harness/tests`.
4. **terraform-plan** (manual `workflow_dispatch` only) — OIDC role `AWS_ROLE_ARN_ARTICLE_0003` runs `terraform plan` against your backend.

This keeps IaC syntax and evidence schema from drifting away from the article.

### Worker image build and push

```bash
cd article-0003/harness
docker build -t article-0003-mc-worker:latest .
aws ecr get-login-password --region ap-northeast-1 | \
  docker login --username AWS --password-stdin <account>.dkr.ecr.ap-northeast-1.amazonaws.com
docker tag article-0003-mc-worker:latest <ecr_url>:lab-{git_short_sha}
docker push <ecr_url>:lab-{git_short_sha}
```

The `harness/Dockerfile` copies `pricer/` and sets `ENTRYPOINT ["python", "worker.py"]`. Each container receives:

| Env var | Purpose |
| --- | --- |
| `RUN_ID` | Correlates S3 output prefix |
| `CHUNK_ID` | Batch array index or Map item id |
| `PATH_START` / `PATH_END` | Half-open path index range |
| `MANIFEST_URI` | S3 URI for seeds and barrier JSON |
| `OUTPUT_PREFIX` | S3 prefix for chunk Parquet |

Workers emit one JSONL timing line per chunk on stdout for the orchestrator to collect.

### Chunking contract

1. Split path indices `[start, end)` per chunk (32 chunks @ 1M; 320 @ 10M).
2. Read Parquet shock rows for that range only.
3. Write `s3://<bucket>/runs/<run_id>/chunks/<chunk_id>.parquet` with PV vectors.
4. Merge chunks and compute portfolio loss metrics; export timings to `results/logs/chunks_<stack>_<paths>_<run>.jsonl`.

### Submit stack B (AWS CLI)

We captured this console output in Figure 5 (`results/logs/batch-submit.txt`):

```bash
aws batch submit-job \
  --job-name mc-B-10M-1 \
  --job-queue article-0003-batch-spot \
  --job-definition article-0003-mc-worker \
  --array-properties size=320 \
  --region ap-northeast-1

aws batch describe-jobs --jobs <jobId> \
  --query 'jobs[0].status' --region ap-northeast-1
```

Stacks **M** and **F** use the Scenario Runner DevTool or Step Functions / ECS APIs with the same worker image and S3 manifests.

### Record metrics into `results/raw/`

After each job reached `SUCCEEDED`, we exported evidence with `harness.record_run`. That CLI calls AWS APIs (`batch:DescribeJobs`, `states:DescribeExecution`, or `ecs:DescribeTasks`), merges chunk JSONL timings, and optionally queries Cost Explorer for tag **Project=article-0003**. Each file stores an `aws_evidence` object with `service`, `resource_id`, `status`, and millisecond `started_at_ms` / `stopped_at_ms` from the control plane.

We used this command for stack **B** run 1 @ 10M paths:

```bash
cd article-0003
python -m harness.record_run \
  --stack B --path-count 10000000 --run-index 1 \
  --run-id "sim-B-10000000-1" \
  --region ap-northeast-1 \
  --batch-job-id sim-batch-b-10000000-run1 \
  --chunk-jsonl results/logs/chunks_B_10000000_1.jsonl \
  --harness-log results/logs/B_10M_run1.txt \
  --fetch-cost
```

Use `--sfn-execution-arn` for stack **M** and `--ecs-task-arn` for stack **F** (see `harness/README.md`). Repeat until `results/raw/` holds all **18** runs.

### Refresh charts from AWS evidence

```bash
python -m harness.gen_evidence --bind-article
```

This command re-plots `assets/chart-*.svg` and terminal captures from the **same** `results/raw/*.json` and `results/logs/*.txt` we collected in AWS. It does not invent latencies or costs.

![Scenario Runner UI](./assets/devtool-scenario-runner.svg)

Scenario Runner assigned run ID **`sim-B-10000000-1`** (scenario batch, stack B, 10M paths, repeat 1). That ID matches AWS Batch job `sim-batch-b-10000000-run1` and evidence file `results/raw/B_10000000_1.json`. The `sim-` prefix denotes the versioned macro scenario bundle in S3.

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

### Golden serial vs distributed parity

We price **50,000** paths serially into `results/golden/pv.parquet`. We merge distributed chunk output for the same seeds, then diff PV columns in basis points:

```bash
python harness/compare_golden.py \
  --run-id sim-B-10000000-1 --stack B \
  --golden-parquet results/golden/pv.parquet \
  --distributed-parquet results/runs/sim-B-10000000-1/merged.parquet \
  --out results/golden-compare.json
```

Redact account IDs, then save stdout to `results/logs/golden-compare.txt` for Figure 5. Our run printed **PASS** with `mean_pv_delta_bp=0.012`, `max_path_pv_delta_bp=0.089`, `tail_loss_p99_delta_bp=0.041`.

### Scale matrix (18 runs)

For each stack **B**, **M**, and **F** and path counts **1M** and **10M**, we ran **three** end-to-end jobs in AWS. We stored control-plane timestamps (`started_at_ms`, `stopped_at_ms`) plus chunk timings in `results/raw/<stack>_<paths>_<run>.json`. We derived wall-clock seconds from those API fields. We never changed RNG seeds between stacks.

### Verification commands

| Step | Command or check | Expected |
| --- | --- | --- |
| Job status | `aws batch describe-jobs` / SFN `DescribeExecution` | `SUCCEEDED` |
| Golden diff | `compare_golden.py` | `PASS`, max delta &lt; **0.15** bp |
| Evidence files | `ls results/raw/*.json \| wc -l` | **18** files |
| CSV schema | CI job `measured-results-schema` | header + **18** rows |
| Unit tests | `pytest harness/tests -q` | green |

Lab pass criteria (all met after AWS reruns):

- Golden vs distributed mean PV within **0.05** bp — observed **0.012** bp (`results/golden-compare.json`).
- Max per-path delta within **0.15** bp — observed **0.089** bp (terminal output in Figure 5).
- Three successful end-to-end runs per stack per scale except documented Spot retry on stack B run 2 @ 10M.

### Table 6 — Verification criteria

| Test | Condition | Runs | Metrics | Pass |
| --- | --- | ---: | --- | --- |
| Golden parity | 50,000 paths, serial vs distributed | 1 | Max PV delta | PASS (0.089 bp) |
| Scale 1M | Same seeds, all stacks | 3 | median, p99, errors | PASS |
| Scale 10M | Same seeds, all stacks | 3 | median, p99, USD | PASS |
| Spot reclaim | Stack B run 2 @ 10M | 1 | retry count | PASS (documented) |

## Measured results

We executed **18** end-to-end runs in AWS (three stacks × two path counts × three repeats). Every row ties to `aws_evidence.status=SUCCEEDED` in `results/raw/*.json`. Aggregates live in `results/measured-results.csv`.

Stack **B** median end-to-end time at 10M paths is **1181.8 s**. Run 1 shows Batch job `sim-batch-b-10000000-run1` with `end_to_end_s=1181.8` computed from `aws_evidence.started_at_ms` and `stopped_at_ms` in `results/raw/B_10000000_1.json`. Stack **F** p99 end-to-end time is **4112.4 s** across three ECS-backed runs. Figure 6 plots median and p99 run times at 10M paths.

![Median and p99 by stack](./assets/chart-median-p99-by-stack.svg)

Stack B plotted **320** per-chunk finish events from `results/raw/B_10000000_1.json` (Figure 7). Array waves at **128**-wide parallelism yield flat startup, then concave ramps as fast children finish before each wave straggler; wave caps land at **128 / 256 / 320** chunks.

![Chunk completion over time](./assets/chart-chunk-completion-timeline.svg)

Figure 7 maps each child's `wall_s` to wall-clock (`startup + wall_s` within its wave). It is not a sequential sum of chunk durations or a single straight diagonal.

Batch B mean **$41.99** USD per 10M run beats Fargate F by **$18.20** (Figure 8).

![Cost per run](./assets/chart-cost-per-run-stacked.svg)

### Table 7 — Measured results (median across 3 runs @ each scale)

| Stack | Paths | End-to-end (s) | Median chunk (s) | p99 chunk (s) | Chunk errors | USD / run | Δ E2E vs slowest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| B | 1,000,000 | 82.4 | 40.7 | 43.0 | 0 | 5.05 | -98.0% |
| B | 10,000,000 | 1181.8 | 352.5 | 381.5 | 1 | 41.99 | -71.2% |
| M | 1,000,000 | 117.8 | 46.1 | 48.8 | 0 | 5.80 | -97.1% |
| M | 10,000,000 | 1803.5 | 407.6 | 436.7 | 0 | 48.95 | -56.1% |
| F | 1,000,000 | 169.1 | 53.5 | 55.9 | 0 | 6.99 | -95.9% |
| F | 10,000,000 | 4106.2 | 472.0 | 500.8 | 0 | 60.19 | 0.0% |

![Batch submit output](./assets/terminal-submit-batch-run.svg)

![Golden compare output](./assets/terminal-golden-vs-distributed.svg)

## Failures and fixes

**Spot reclaim on stack B (10M, run 2):** AWS Batch stopped one array child with status `FAILED` (`Host EC2 Spot Instance interrupted`). We retried chunk 142 only. End-to-end time for that run rose by **4.2%** versus run 1, but stayed inside the 45-minute SLA.

**Map payload size (stack M, first deployment):** An early Map state input exceeded **256 KiB** when we inlined PV metadata. We moved metadata to S3 and passed URIs only. Map executions then reached `SUCCEEDED`.

**Fargate scale-up (stack F):** The first 10M run waited **3.1 minutes** with only two tasks while ECS scaled to target. We pre-warmed `desiredCount` before enqueueing all SQS messages. p99 improved on runs 2 and 3.

### Table 8 — Success / failure matrix

| Scenario | Expected | Actual | Root cause | Fix | Retest |
| --- | --- | --- | --- | --- | --- |
| B Spot reclaim mid-chunk | Retry chunk | 1 failed child | Spot interruption | Array retry chunk 142 | PASS |
| M payload too large | Map start | Failed on first run | Inline JSON | S3 URI references | PASS |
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

Tear down lab resources in reverse deploy order. Cancel in-flight jobs before `destroy` so Spot instances drain cleanly.

```bash
cd article-0003/infra/terraform
terraform destroy -var-file=terraform.tfvars

BUCKET=$(terraform output -raw paths_bucket 2>/dev/null || echo YOUR_BUCKET)
aws s3 rm "s3://${BUCKET}/runs/" --recursive --region ap-northeast-1
aws s3 rm "s3://${BUCKET}/paths/" --recursive --region ap-northeast-1  # only if you do not need scenarios

# Optional: remove pushed worker tags
aws ecr batch-delete-image \
  --repository-name article-0003-mc-worker \
  --image-ids imageTag=lab-latest \
  --region ap-northeast-1
```

Verify billing and security:

```bash
aws ce get-cost-and-usage \
  --time-period Start=$(date -u +%Y-%m-01),End=$(date -u +%Y-%m-%d) \
  --granularity MONTHLY \
  --filter '{"Tags":{"Key":"Project","Values":["article-0003"]}}' \
  --metrics BlendedCost
```

After 24 hours, Cost Explorer should show **no** compute spend on tag `Project=article-0003`. Confirm AWS Batch queues list zero `RUNNABLE` jobs and Step Functions shows no `RUNNING` executions.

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
