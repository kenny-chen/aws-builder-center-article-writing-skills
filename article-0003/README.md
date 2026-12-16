# article-0003 — Path-dependent macro portfolio Monte Carlo on AWS

English draft: [`article.md`](./article.md). Simplified Chinese: [`article.zh-CN.md`](./article.zh-CN.md). Structural outline: [`outline.md`](./outline.md). Work tracking: [`TODO.md`](./TODO.md).

## Claim under test

For a fixed macro scenario engine and FX barrier path-dependent payoffs, which orchestration pattern delivers the lowest **median** end-to-end wall-clock and **USD per full portfolio run** at **1M** and **10M** simulated paths—**AWS Batch on Graviton Spot**, **Step Functions Distributed Map**, or **Fargate** worker pools?

## Repository layout

| Path | Purpose |
| --- | --- |
| `article.md` | Community Builder draft (outline tokens until lab data exists) |
| `assets/` | Eight SVG evidence files + `IMAGE_MANIFEST.md` |
| `infra/terraform/` | IaC for Batch, Map, Fargate, S3, IAM, observability |
| `harness/` | Golden pricer, chunk worker container, run aggregators |
| `devtools/scenario-runner/` | Web UI for run submission and status (DevTool screenshot source) |
| `results/` | Checked-in harness exports after AWS runs (empty until Phase E) |

## Quick start (after Terraform apply)

```bash
cd infra/terraform
terraform init
terraform plan
# terraform apply  # only in your lab account

cd ../../harness
docker build -t article-0003-mc-worker:latest .
# push to ECR repo created by Terraform

# Submit a golden run (serial, small path count) then a distributed run via DevTool or CLI.
```

Replace Region, account, and bucket names with outputs from Terraform. Do not commit secrets.