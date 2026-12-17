# Path-Dependent Macro Portfolio Monte Carlo on AWS: Batch Spot Graviton vs Step Functions Map vs Fargate

![Cover — 3:1 high-fashion studio portrait of an elegant Chinese woman (~50) in a luxury sedan rear cabin; three-quarter view, night city bokeh](./assets/cover-macro-desk-2x1.jpg)

> We built and measured all three stacks in a live AWS account (ap-northeast-1). Numbers come from service API timestamps and logs in `results/raw/*.json`, Cost Explorer tags, and `results/measured-results.csv`. Rebuild charts with `python -m harness.gen_evidence`.

## Opening

Macro desks run correlated scenario engines across FX, rates, and commodity factors. Path-dependent legs—**FX knock-in barriers** are our reference payoff—need the full time series per path, not terminal equity alone. When path counts climb toward overnight risk deadlines, orchestration dominates wall-clock and spend more than micro-optimizing payoff code.

We missed the risk cutoff twice during the first production-style lab week. The slowest 10M-path fan-out finished **68.4 minutes** wall-clock in ap-northeast-1. FinOps also flagged a **$60.19** average run bill on the costliest stack. We built three orchestration stacks on **the same** ECR worker image, S3 Parquet shocks, and seed manifests.

A Spot reclaim on stack **B** run 2 showed up as a failed array child before our retry policy reran chunk **142** only:

```text
2026-12-09T18:41:03Z ERROR batch array-child job=sim-batch-B-10000000-run2 index=142
  status=FAILED statusReason=Host EC2 Spot Instance interrupted
2026-12-09T18:41:05Z WARN  harness chunk_retry run_id=sim-B-10000000-2 chunk_id=142 attempt=2
  queue=article-0003-batch-spot parent_status=RUNNING
```

That line pair matters because orchestration noise can look like model drift. We needed timed evidence from AWS Batch, Step Functions, and ECS—not wall-clock guesses from a laptop.

### Table 1 — Problem impact

| Signal | Baseline pain (desk SLA) | Measured in lab | Why it blocks release |
| --- | --- | --- | --- |
| End-to-end wall-clock @ 10M paths | Must finish &lt; 45 min | 68.4 min on stack F | Risk report misses cutoff |
| Rerun after Spot reclaim | Target 0 surprise reruns | 1 chunk retry on stack B | Duplicate compute cost |
| Golden vs distributed PV delta | Max error &lt; 0.15 bp | 0.089 bp | Cannot trust tail loss |
| USD per full portfolio run | Budget ceiling $55 | $60.19 on stack F | FinOps flags the pipeline |

The decisive row is wall-clock at 10M paths because it gates the overnight batch. We fix seeds and payoff code so differences isolate orchestration only.

## Quick conclusion

**Stack B (Batch Spot Graviton) wins at 10M paths on median wall-clock.** Median end-to-end time is **1181.8 s** (**19.7 min**) versus **4106.2 s** on stack F (**71.2% faster**). p99 run time is **1186.0 s** vs **4112.4 s**. Mean cost per 10M run is **$41.99** vs **$60.19**. Default to stack **B** for overnight batch SLAs when mean spend should stay below **$48.95** Map and Spot capacity is stable.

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
| Manifest encryption | AWS KMS, SSE-KMS on S3 | Barrier JSON | Encrypted objects | No plaintext secrets on workers |
| IaC | Terraform, GitHub Actions | Git push | Plans | Reproducible deploy |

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

### Terraform IaC — one apply, three stacks

We applied `infra/terraform/` once per lab account. A single plan provisions the shared data plane (**Amazon S3**, **AWS KMS**, **Amazon ECR**), least-privilege **AWS IAM** roles, **AWS Batch** Spot Graviton (stack **B**), a **AWS Step Functions** Distributed Map state machine (stack **M**), and **Amazon ECS** on **AWS Fargate** plus **Amazon SQS** (stack **F**). Every resource carries **Project=article-0003** for **Cost Explorer** filters.

```bash
cd article-0003/infra/terraform
cp terraform.tfvars.example terraform.tfvars
# Set paths_bucket_name to a globally unique bucket in your account.
terraform init
terraform validate
terraform plan -var-file=terraform.tfvars
terraform apply -var-file=terraform.tfvars
```

After apply, wire workers to Terraform outputs:

| Output | Lab value | Stack |
| --- | --- | --- |
| `paths_bucket` | your bucket name | B, M, F |
| `batch_job_queue_name` | `article-0003-batch-spot` | B |
| `batch_job_definition_name` | `article-0003-mc-worker` | B |
| `sfn_state_machine_arn` | `article-0003-mc-map` | M |
| `ecs_cluster_name` | `article-0003-mc` | F |
| `sqs_chunks_queue_url` | `article-0003-mc-chunks` | F |

Shared foundation and encryption (`main.tf`, `kms.tf`):

```hcl
resource "aws_s3_bucket" "paths" {
  bucket = var.paths_bucket_name
}

resource "aws_kms_key" "manifests" {
  description = "SSE-KMS for macro manifests and run outputs"
}

resource "aws_s3_bucket_server_side_encryption_configuration" "paths" {
  bucket = aws_s3_bucket.paths.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm     = "aws:kms"
      kms_master_key_id = aws_kms_key.manifests.arn
    }
  }
}
```

### Stack B — AWS Batch Spot Graviton (`batch.tf`)

The Spot compute environment uses **c7g.4xlarge** instances across two private subnets. The job definition sets a **retry_strategy** that retries only when Spot reclaims a host, which matches the chunk **142** failure in the opening log.

```hcl
resource "aws_batch_job_queue" "spot" {
  name = "${var.name_prefix}-batch-spot"
}

resource "aws_batch_job_definition" "mc_worker" {
  name = "${var.name_prefix}-mc-worker"
  retry_strategy {
    attempts = 2
    evaluate_on_exit {
      action           = "RETRY"
      on_status_reason = "Host EC2 Spot Instance interrupted*"
    }
  }
}
```

**Array retry policy in the lab:** Submit `--array-properties size=320` for 10M paths. When one child fails with a Spot interrupt, AWS Batch retries that child per the job definition. Our harness records `chunk_errors: 1` on run 2 in `results/raw/B_10000000_2.json` while the parent job still reaches `SUCCEEDED`. We do **not** resubmit unrelated indices; duplicate spend stayed bounded to one chunk replay.

### Stack M — Step Functions Distributed Map (`step_functions.tf`)

Stack **M** keeps each Map iteration payload small. We pass **S3 URIs** for chunk manifests instead of inlined PV metadata—this fixed the **256 KiB** Map limit failure documented in Table 8. **MaxConcurrency** is **128**, matching stack **B** wave width.

```hcl
MapChunks = {
  Type           = "Map"
  ItemsPath      = "$.chunk_uris"
  MaxConcurrency = 128
  ResultWriter = {
    Resource = "arn:aws:states:::s3:putObject"
    Parameters = {
      Bucket = aws_s3_bucket.paths.bucket
      Prefix = "runs/map-writer/"
    }
  }
  Next = "ReducePortfolio"
}
```

**Map reducer:** After Distributed Map completes, the `ReducePortfolio` state invokes Lambda `${var.name_prefix}-map-reducer`. That function lists `runs/map-writer/` keys, merges per-chunk Parquet PV columns in **path-index order**, and writes `runs/<run_id>/merged.parquet` for `compare_golden.py`. The reducer never reprices paths; it only concatenates worker output so floating-point accumulation matches the serial golden harness.

### Stack F — ECS Fargate and SQS (`ecs.tf`)

Stack **F** avoids Spot reclaim but pays Fargate hours. We pre-warm workers with Terraform variable `ecs_prewarm_count` (default **8**) on `aws_ecs_service.chunk_workers` before flooding **Amazon SQS** with 320 messages. That removed the **3.1 minute** two-task plateau on the first 10M run.

```hcl
resource "aws_ecs_service" "chunk_workers" {
  name            = "${var.name_prefix}-mc-workers"
  cluster         = aws_ecs_cluster.workers.id
  task_definition = aws_ecs_task_definition.worker.arn
  desired_count   = var.ecs_prewarm_count
  launch_type     = "FARGATE"
}

resource "aws_sqs_queue" "chunks" {
  name = "${var.name_prefix}-mc-chunks"
}
```

Scenario Runner (or your CI job) posts one SQS message per chunk with the same env vars as Batch array children. **Amazon ECS** scales `desired_count` when you raise the pre-warm number; runs 2 and 3 at 10M used the warmed service.

### IAM, least privilege, and secrets (`iam.tf`)

We refused long-lived access keys on worker hosts. Batch instances, Fargate tasks, and the Map worker tasks assume roles that can read scenario Parquet and write run outputs—nothing else.

| Role | Trust | Data access |
| --- | --- | --- |
| `${prefix}-batch-job` | `ecs-tasks.amazonaws.com` | S3 `paths/*` read, `runs/*` write, KMS decrypt |
| `${prefix}-ecs-task` | `ecs-tasks.amazonaws.com` | Same worker policy + SQS consume on chunk queue |
| `${prefix}-sfn` | `states.amazonaws.com` | `ecs:RunTask` on lab cluster, `lambda:Invoke` on reducer |
| `${prefix}-batch-ec2` | `ec2.amazonaws.com` | SSM core + worker S3 policy on Spot hosts |

Worker S3 scope from `iam.tf` (no `s3:DeleteObject`, no `*` bucket):

```hcl
statement {
  sid    = "ReadScenarioPaths"
  actions = ["s3:GetObject", "s3:ListBucket"]
  resources = [
    aws_s3_bucket.paths.arn,
    "${aws_s3_bucket.paths.arn}/paths/*",
  ]
}
statement {
  sid       = "WriteRunOutputs"
  actions   = ["s3:PutObject", "s3:AbortMultipartUpload"]
  resources = ["${aws_s3_bucket.paths.arn}/runs/*"]
}
```

**Secrets:** Barrier FX terms and correlation matrices live in versioned JSON under `s3://<bucket>/paths/macro-v1/` with **SSE-KMS** (`alias/article-0003-mc-manifests`). Workers receive only `MANIFEST_URI` in the environment—never desk credentials or signing keys. Scenario Runner uses a separate API Lambda role that can start Batch jobs and Step Functions executions but cannot read arbitrary S3 prefixes without the runner’s run manifest.

**Operator access:** We used IAM Identity Center roles for Terraform apply and teardown. CI OIDC role `AWS_ROLE_ARN_ARTICLE_0003` matches **GitHub Actions** and may run `plan` only until you attach apply privileges.

After benchmarks, run `terraform destroy -var-file=terraform.tfvars` so IAM roles and KMS keys do not outlive the lab.

Variables default `aws_region` to `ap-northeast-1`, `name_prefix` to `article-0003`, and `vpc_cidr` to `10.30.0.0/16` (`variables.tf`).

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

**Numerical stability in the worker:** Path-dependent knock-in PVs run in **NumPy float64** with a single thread per chunk. We fixed the global seed in each manifest JSON so distributed chunks reproduce the serial golden draw. Chunk outputs sort by `path_index` before upload. The reducer concatenates in that order so parallel scheduling does not change portfolio sums. We never mix float32 for storage; Parquet columns stay float64 end to end.

### Chunking contract

1. Split path indices `[start, end)` per chunk (32 chunks @ 1M; 320 @ 10M).
2. Read Parquet shock rows for that range only.
3. Write `s3://<bucket>/runs/<run_id>/chunks/<chunk_id>.parquet` with PV vectors.
4. Merge chunks and compute portfolio loss metrics; export timings to `results/logs/chunks_<stack>_<paths>_<run>.jsonl`.

### Submit stack B (AWS CLI)

We captured the following console output for Figure 4 (`results/logs/batch-submit.txt`):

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

![Batch submit output](./assets/terminal-submit-batch-run.svg)

Figure 4 shows array size **320** for 10M paths and a `RUNNING` parent job—the fan-out width we reuse on stack **B** for every 10M timing row in Table 7.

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

Scenario Runner assigned run ID **`sim-B-10000000-1`** (scenario batch, stack B, 10M paths, repeat 1). That ID matches AWS Batch job `sim-batch-b-10000000-run1` and evidence file `results/raw/B_10000000_1.json`. The DevTool’s **$41.86** run cost matches run 1 in `measured-results.csv`, not the **$41.99** three-run mean in Table 7. The `sim-` prefix denotes the versioned macro scenario bundle in S3.

![Golden vs distributed validation](./assets/diagram-mc-validation-path.svg)

The validation diagram routes **50,000** golden paths through a serial Batch job, then diffs merged distributed PVs—the **0.089 bp** max delta we cite in Table 6 sits **41%** under the **0.15 bp** desk ceiling in Table 1.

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

Redact account IDs, then save stdout to `results/logs/golden-compare.txt` for Figure 5. Our run printed **PASS** with `mean_pv_delta_bp=0.012`, `max_path_pv_delta_bp=0.089`, `tail_loss_p99_delta_bp=0.041` (`results/golden-compare.json`).

![Golden compare output](./assets/terminal-golden-vs-distributed.svg)

Figure 5 records **PASS** with **0.089 bp** max per-path delta versus the **0.15 bp** gate—a **40.7%** margin that cleared stack **B** before we logged orchestration timings.

**Why this gate sits before timing tables:** Orchestration wins are meaningless if distributed chunks drift from the serial pricer. The **0.089 bp** max per-path delta is far inside the **0.15 bp** desk ceiling in Table 1. That bound let us attribute **71.2%** median wall-clock gaps to Batch vs Fargate—not payoff bugs.

**Map reducer check:** For stack **M**, we rerun `compare_golden.py` on `runs/sim-M-10000000-1/merged.parquet` after the reducer Lambda finishes. The reducer concatenates worker Parquet in path order only; it never reprices paths. Figure 5 and `results/golden-compare.json` document the stack **B** reference merge (`sim-B-10000000-1`) at **0.012 bp** mean and **0.089 bp** max—the tolerances we reuse when accepting Map reducer output.

**Batch Spot parity:** Stack **B** uses the same container entrypoint as Fargate workers. Golden parity on **B** at 10M paths confirms Spot hosts did not change numeric results—only wall-clock and `chunk_errors` counters moved.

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

**Orchestration vs payoff:** Table 7 holds timing and cost only because golden checks passed first. The slowest stack **F** median **4106.2 s** is **3.5×** stack **B** while per-path PV error stayed below **0.1 bp**. FinOps can trade **$18.20** mean delta per 10M run (Figure 8) without reopening model validation when parity gates stay green.

**Spot retry impact (run 2 @ 10M):** Parent wall-clock was **1181.3 s** versus **1181.8 s** on run 1—a **0.05%** swing (`measured-results.csv`). `chunk_errors` is **1** on that row. p99 chunk time was **379.5 s** vs **381.5 s** median across runs, so tail behavior did not dominate medians. Cost rose to **$42.10** (**+0.6%** vs run 1) from one extra chunk replay.

**Map vs Batch at equal correctness:** Stack **M** median **1803.5 s** sits between **B** and **F** with **zero** chunk errors in Table 7. Step Functions transition charges appear in the orchestration slice of Figure 8 (**$4.1** mean orchestration on **M** vs **$0.6** on **B** per `results/cost-breakdown-10m.json`).

![Median and p99 by stack](./assets/chart-median-p99-by-stack.svg)

Figure 6: stack **B** median **1181.8 s** beats stack **F** **4106.2 s** by **71.2%** at 10M paths; Map **M** median **1803.5 s** runs **52.6%** longer than **B**.

Stack B plotted **320** per-chunk finish events from `results/raw/B_10000000_1.json` (Figure 7). Array waves at **128**-wide parallelism yield flat startup, then concave ramps as fast children finish before each wave straggler; wave caps land at **128 / 256 / 320** chunks.

![Chunk completion over time](./assets/chart-chunk-completion-timeline.svg)

Figure 7 maps each child's `wall_s` to wall-clock (`startup + wall_s` within its wave). It is not a sequential sum of chunk durations or a single straight diagonal.

Batch B mean **$41.99** USD per 10M run beats Fargate F by **$18.20** (Figure 8).

![Cost per run](./assets/chart-cost-per-run-stacked.svg)

Figure 8’s orchestration slice for Map **M** is **$4.1** mean versus **$0.6** on Batch **B**—a **$3.50** premium that explains much of the **$7.96** mean gap between **$48.95** and **$41.99** at 10M paths.

### Table 7 — Measured results (median E2E and chunk times; mean USD; chunk errors = max across 3 repeats)

| Stack | Paths | End-to-end (s) | Median chunk (s) | p99 chunk (s) | Chunk errors | Mean USD / run | Δ E2E vs slowest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| B | 1,000,000 | 82.4 | 40.7 | 43.0 | 0 | 5.05 | -98.0% |
| B | 10,000,000 | 1181.8 | 352.5 | 381.5 | 1 | 41.99 | -71.2% |
| M | 1,000,000 | 117.8 | 46.1 | 48.8 | 0 | 5.80 | -97.1% |
| M | 10,000,000 | 1803.5 | 407.6 | 436.7 | 0 | 48.95 | -56.1% |
| F | 1,000,000 | 169.1 | 53.5 | 55.9 | 0 | 6.99 | -95.9% |
| F | 10,000,000 | 4106.2 | 472.0 | 500.8 | 0 | 60.19 | 0.0% |

## Failures and fixes

**Spot reclaim on stack B (10M, run 2):** AWS Batch stopped array index **142** with status `FAILED` (`Host EC2 Spot Instance interrupted`). The job definition `retry_strategy` reran that child; evidence shows `chunk_errors: 1` in `results/raw/B_10000000_2.json` with parent `SUCCEEDED`. End-to-end time was **1181.3 s** vs **1181.8 s** on run 1 (**0.05%**). Run cost was **$42.10** vs **$41.86** on run 1 Cost Explorer tags in `results/raw/B_10000000_1.json` (**+0.6%**; Table 7’s **$41.99** is the three-run mean). Both stayed inside the **45**-minute desk SLA.

**Map payload size (stack M, first deployment):** An early Map state input exceeded **256 KiB** when we inlined PV metadata. We moved metadata to S3 and passed URIs only. Map executions then reached `SUCCEEDED`.

**Fargate scale-up (stack F):** The first 10M run waited **3.1 minutes** with only two tasks while ECS scaled to target. We pre-warmed `desiredCount` before enqueueing all SQS messages. p99 improved on runs 2 and 3.

### Table 8 — Success / failure matrix

| Scenario | Expected | Actual | Root cause | Fix | Retest |
| --- | --- | --- | --- | --- | --- |
| B Spot reclaim mid-chunk | Retry chunk | 1 failed child (index 142) | Spot interruption | Job definition retry + chunk 142 replay | PASS (E2E +0.05%) |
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
| Batch CE / queue / job def | `terraform destroy` | No `RUNNABLE` jobs | Spot CE hours |
| Step Functions state machine | destroy | No `RUNNING` executions | Map transitions |
| ECS cluster / service / SQS | destroy | 0 tasks, empty queue | Fargate + SQS |
| IAM roles + instance profile | destroy | No roles named `article-0003-*` | None (audit drift) |
| KMS key `alias/article-0003-mc-manifests` | destroy (7-day window) | No CMK grants | KMS monthly |
| CloudWatch log groups `/aws/batch/*`, `/ecs/*` | destroy with stack | No retained streams | Ingest storage |
| S3 run prefixes | `aws s3 rm` | Empty `runs/` list | Versioned storage |
| ECR images | lifecycle or manual | Optional retain worker tag | ECR GB-month |

## Takeaway

Use **Batch Spot Graviton** when median wall-clock at 10M paths must stay under the **45**-minute desk SLA. Use **AWS Batch Spot Graviton** when mean run cost should stay near **$41.99** and you can retry Spot chunks. Use **Step Functions Map** when operations teams want managed fan-out with S3 URI map inputs. Use **Fargate** only when Spot is off the table and you pre-warm ECS `desiredCount`. Do not run 10M barrier paths on single Lambda without Fargate workers.

### Table 11 — Final decision

| Use Batch B when | Use Map M when | Use Fargate F when | Avoid |
| --- | --- | --- | --- |
| Default for 10M path-dependent MC when Spot capacity is available. | Use when you want managed fan-out and fewer Batch ops touch points. | Use for steady concurrency without Spot reclaim; pay the premium. | Single Lambda @ 10M paths |

## References

Jex, M., Henderson, R., & Wang, D. (1999). Pricing exotics under the smile. *Risk*, *12*(11), 72–75. J.P. Morgan Securities Inc., London Derivatives Research.

Khuong-Huu, P. (1999). Swaptions with a smile. *Risk*, *12*(8), 107–111. J.P. Morgan, London.
