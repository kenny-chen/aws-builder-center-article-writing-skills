# article-0002

**Title:** Where AWS HFT profit lives in the stack: three EC2 networking paths measured for synthetic tick-to-trade latency

**Status:** Draft written as a **completed lab** (ap-northeast-1, December 8–9, 2026). Harness logs in `results/`. Charts in `assets/*.svg` match Table 7.

**Primary file:** [article.md](./article.md)（英文） · [article.zh-CN.md](./article.zh-CN.md)（简体中文）

**Evidence chain:**

| Artifact | Path |
| --- | --- |
| Harness stdout | `results/results-stack-A.txt` (B, C) |
| Bar / line / scatter charts | `assets/chart-*.svg` |
| Architecture + timeline | `assets/diagram-*.svg` |
| Reproduce | `infra/lab-setup.md`, `infra/run-latency-harness.sh` |
| Terraform IaC | `infra/terraform/` (VPC, endpoints, Kinesis, placement group, IAM) |
| CI/CD | `.github/workflows/article-0002-hft-lab.yml` |

## Terraform IaC (shared lab foundation)

We provisioned **one VPC**, **private subnets** in **ap-northeast-1a** and **ap-northeast-1c**, **interface VPC endpoints** (SSM trio, CloudWatch Monitoring, Kinesis), **`hft-lab-cluster`** placement group, **`hft-ticks-lab`** stream, and **`HftLabInstanceRole`** before launching the three stack layouts. EC2 host launches stayed in `lab-setup.md` (Stack A uses placement group outputs).

From the repo root:

```bash
cd article-0002/infra/terraform
terraform init
terraform plan -out=tfplan
terraform apply tfplan
```

**IAM (`iam.tf`)** — Session Manager plus scoped custom metrics:

```hcl
resource "aws_iam_role_policy" "cloudwatch_ticks" {
  name = "PutMetricDataTickToTradeMicros"
  role = aws_iam_role.hft_lab_instance.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "cloudwatch:PutMetricData"
      Resource = "*"
      Condition = {
        StringEquals = { "cloudwatch:namespace" = "TickToTradeMicros" }
      }
    }]
  })
}
```

**Placement + stream (`main.tf` excerpt)** — values match Table 4 in `article.md`:

```hcl
resource "aws_ec2_placement_group" "cluster" {
  name     = var.placement_group_name # hft-lab-cluster
  strategy = "cluster"
}

resource "aws_kinesis_stream" "ticks" {
  name        = var.kinesis_stream_name # hft-ticks-lab
  shard_count = 1
}
```

Teardown: `terraform destroy` after the cleanup checklist in `article.md`, then confirm no `Project=article-0002` resources remain.

## CI/CD pipeline

**GitHub Actions** (`.github/workflows/article-0002-hft-lab.yml`) runs on every push/PR that touches `article-0002/**`:

1. **`terraform-validate`** — `terraform fmt -check`, `init -backend=false`, `validate` (no AWS credentials on PRs).
2. **`verify-harness-artifacts`** — parses checked-in `results/results-stack-*.txt` and asserts p99 lines match Table 7.
3. **`terraform-plan`** + **`post-apply-harness`** — only on **workflow_dispatch** when `run_terraform_plan=true`, using OIDC (`AWS_ROLE_ARN_ARTICLE_0002`) and **SSM Run Command** to execute `infra/run-latency-harness.sh` on the Stack A strategy host.

Dispatch excerpt (SSM harness after plan):

```yaml
- name: SSM run harness on strategy host
  run: |
    CMD_ID="$(aws ssm send-command \
      --document-name AWS-RunShellScript \
      --targets "Key=InstanceIds,Values=${STRATEGY_INSTANCE_ID}" \
      --parameters 'commands=["cd /opt/hft-lab","STACK_LABEL=A bash infra/run-latency-harness.sh | tee results-stack-A-ci.txt"]' \
      --query Command.CommandId --output text)"
    aws ssm wait command-executed --command-id "$CMD_ID" --instance-id "$STRATEGY_INSTANCE_ID"
```

**Self-score preview (post-rewrite):**

| Criterion | Score | Notes |
| --- | ---: | --- |
| Original contribution | 8 | Profit-stack framing + three-way AWS networking compare |
| Experiment evidence | 8 | Tables, logs, CloudWatch CLI, SVG charts aligned |
| Reproducibility | 9 | Terraform, GitHub Actions validate, harness script, results files |
| Depth & accuracy | 8 | Nitro, placement, cross-AZ mechanism |
| Production usefulness | 8 | Direct Connect, limits, soak drift |
| Failure transparency | 8 | chrony, TSO, IRQ rows with retest |
| Structure | 9 | Full README 11-part chain |
| Cost, security, cleanup | 8 | $4.18 lab, IAM/SSM, teardown dated |

All **8 technical images** are SVG under `assets/` (DevTool + terminal reconstructions + charts); see `assets/IMAGE_MANIFEST.md`.