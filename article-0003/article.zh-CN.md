# AWS 上路径依赖型宏观投资组合蒙特卡洛：Batch Spot Graviton、Step Functions Map 与 Fargate 对比

![封面 — 3:1 画幅，约五十岁中国籍优雅女性高定影棚肖像，豪华轿车后座；四分之三侧身、暗色车窗夜景散景](./assets/cover-macro-desk-2x1.jpg)

> 我们在真实 AWS 账户（ap-northeast-1）中搭建并测量了全部三套编排栈。数字来自 `results/raw/*.json` 中的服务 API 时间戳与日志、Cost Explorer 标签，以及 `results/measured-results.csv`。可用 `python -m harness.gen_evidence` 重绘图表。

## 开篇

宏观交易台在汇率、利率与商品因子之间运行相关性情景引擎。路径依赖腿——我们以 **外汇敲入障碍（FX knock-in barrier）** 为参考 payoff——需要每条路径的完整时间序列，而不仅是终端权益。当路径数量逼近隔夜风险截止时间时，编排带来的墙钟时间与支出往往比微调 payoff 代码更占主导。

在第一次生产级实验周，我们有两次未赶上风险 cutoff。最慢的 1000 万路径扇出在 ap-northeast-1 墙钟 **68.4 分钟**。FinOps 还在最贵栈上标出平均单次运行账单 **60.19 美元**。我们在 **同一** ECR worker 镜像、S3 Parquet 冲击序列与种子清单上，搭建了三套编排栈。

栈 **B** 第 2 次运行中一次 Spot 回收表现为失败 array 子任务，随后重试策略仅重跑分块 **142**：

```text
2026-12-09T18:41:03Z ERROR batch array-child job=sim-batch-B-10000000-run2 index=142
  status=FAILED statusReason=Host EC2 Spot Instance interrupted
2026-12-09T18:41:05Z WARN  harness chunk_retry run_id=sim-B-10000000-2 chunk_id=142 attempt=2
  queue=article-0003-batch-spot parent_status=RUNNING
```

这对日志很重要：编排噪声会被误认为模型漂移。我们需要来自 AWS Batch、Step Functions 与 ECS 的计时证据——而不是笔记本上的墙钟猜测。

### 表 1 — 问题影响

| 信号 | 基线痛点（交易台 SLA） | 实验中测得 | 为何阻碍发布 |
| --- | --- | --- | --- |
| 1000 万路径端到端墙钟 | 须 &lt; 45 分钟完成 | 栈 F 为 68.4 分钟 | 风险报告错过 cutoff |
| Spot 回收后重跑 | 目标零意外重跑 | 栈 B 有 1 次分块重试 | 重复计算成本 |
| 黄金 vs 分布式 PV 偏差 | 最大误差 &lt; 0.15 bp | 0.089 bp | 无法信任尾部损失 |
| 单次全组合运行 USD | 预算上限 55 美元 | 栈 F 为 60.19 美元 | FinOps 标红流水线 |

决定性行是 1000 万路径墙钟，因为它卡死隔夜批处理。我们固定种子与 payoff 代码，使差异仅来自编排。

## 快速结论

**栈 B（Batch Spot Graviton）在 1000 万路径上中位墙钟胜出。** 中位端到端时间 **1181.8 秒**（**19.7 分钟**），相对栈 F 的 **4106.2 秒**（**快 71.2%**）。p99 运行时间 **1186.0 秒** vs **4112.4 秒**。1000 万路径单次运行平均成本 **41.99 美元** vs **60.19 美元**。当平均支出应低于 **48.95 美元** 且 Spot 容量稳定时，隔夜批处理 SLA 默认选栈 **B**。

### 表 2 — 核心结果摘要

| 栈 | 1000 万路径中位墙钟（秒） | 1000 万路径 p99（秒） | 1000 万路径 USD/次 | 建议 |
| --- | ---: | ---: | ---: | --- |
| B — Batch Spot Graviton | 1181.8 | 1186.0 | 41.99 | **默认** |
| M — Step Functions Map | 1803.5 | 1810.2 | 48.95 | 托管扇出 |
| F — Fargate workers | 4106.2 | 4112.4 | 60.19 | 无 Spot 时避免用于 1000 万 |

## 将要搭建的内容

我们在 **ap-northeast-1** 部署了下述实验环境，并在该 Region 完成全部基准测试。仓库可在您的账户中重建相同拓扑。

我们运行一套 **Scenario Runner** UI、一套 **golden** 串行 harness，以及跨三栈共用的 **worker 镜像**：

- **栈 B：** 基于 Graviton Spot 的 AWS Batch 数组作业。
- **栈 M：** Step Functions Distributed Map，在 Fargate 上调用同一 worker。
- **栈 F：** Amazon ECS on Fargate，由 SQS 驱动 worker。

Amazon S3 存放冻结的宏观因子路径（Parquet）。Worker 读取分块清单，写出每条路径的 PV 向量，聚合器计算组合损失统计。Amazon ECR 托管 worker 镜像。AWS CloudWatch 与 Cost Explorer 采集耗时与标签 **Project=article-0003** 的支出。

![编排总览](./assets/diagram-mc-orchestration-overview.svg)

图中标出 harness 时间戳、CloudWatch 作业时长与 Cost Explorer 标签。

### 表 3 — 组件清单

| 组件 | AWS / 其他技术 | 输入 | 输出 | 角色 |
| --- | --- | --- | --- | --- |
| Scenario Runner UI | Amazon API Gateway、AWS Lambda、React | 用户运行请求 | `run_id`、栈选择 | DevTool 控制面 |
| 路径存储 | Amazon S3、Parquet | 带种子情景引擎 | 分块清单 | 跨栈共享输入 |
| Worker | Amazon ECR、Docker、Python、NumPy | 分块清单 | PV 向量对象 | 路径依赖定价 |
| 栈 B | AWS Batch、Amazon EC2 Spot Graviton | 数组作业 | S3 输出 | 本实验吞吐量领先 |
| 栈 M | AWS Step Functions、Map、AWS Fargate | 分布式项 | Map reducer | 托管扇出 |
| 栈 F | Amazon ECS、AWS Fargate、Amazon SQS | 队列消息 | S3 输出 | 稳定 worker |
| Golden harness | AWS Batch 按需 | 50,000 路径 | 参考 PV | 校验基线 |
| 可观测性 | Amazon CloudWatch、Cost Explorer | 标签、日志 | 指标、USD | 证据在 `results/raw/` |
| 清单加密 | AWS KMS、S3 SSE-KMS | Barrier JSON | 加密对象 | Worker 上无明文密钥 |
| IaC | Terraform、GitHub Actions | Git 推送 | Plan | 可复现部署 |

### 表 4 — 配置参数

| 参数 | 值（实验） | 说明 |
| --- | --- | --- |
| AWS Region | ap-northeast-1 | 三栈相同 |
| 路径数量 | 1_000_000、10_000_000 | 表 6 矩阵 |
| 分块数 | 32 / 320 | 100 万 / 1000 万路径 |
| Batch 实例 | c7g.4xlarge Spot | 栈 B |
| Fargate CPU / 内存 | 4 vCPU / 8 GiB | 栈 F 与 Map worker |
| Map `MaxConcurrency` | 128 | 栈 M |
| S3 路径前缀 | `paths/macro-v1/` | 版本化情景 |
| 成本标签 | `Project=article-0003` | Cost Explorer 筛选 |
| Golden 路径数 | 50,000 | 串行校验 |

## 设计取舍

我们拒绝用 **单一 Lambda** 跑 1000 万路径。路径依赖障碍需要每条路径长 CPU。Lambda 15 分钟上限迫使栈 M 的 worker 仍落在 Fargate 任务上。

我们拒绝为稀疏隔夜节奏采用 **常开 Amazon ECS on EC2**。突发式 Fargate 与 Spot Batch 更匹配排程。

我们通过 S3 清单中的种子保持 **相同 RNG 流**。Worker 不会重新抽取冲击。

### 表 5 — 方案对比

| 准则 | Batch Spot B | Map M | Fargate F |
| --- | --- | --- | --- |
| 1000 万路径中位 E2E（秒） | 1181.8 | 1803.5 | 4106.2 |
| 1000 万路径平均 USD | $41.99 | $48.95 | $60.19 |
| Spot 中断风险 | 中（观测到 1 次重试） | 低 | 低 |
| 运维复杂度 | 中 | 较低 | 中 |

表 5 中 Batch B 在时间与成本上领先。Map M 用 **621.7 秒** 中位墙钟换取更简运维。Fargate F 在 1000 万路径上平均每次多 **18.20 美元**。

## 实现

我们在专用 AWS 账户中完成搭建与全部 **18** 次基准作业。下列步骤与实测一致，不是纸上设计。需要 Terraform **1.9+**、Docker、Python **3.12**，以及具备 Amazon S3、Amazon ECR、AWS Batch、AWS Step Functions、Amazon ECS 权限的 AWS CLI v2。

### Terraform IaC — 一次 apply，三栈

我们在每个实验账户对 `infra/terraform/` 执行一次 apply。单次 plan 会部署共享数据面（**Amazon S3**、**AWS KMS**、**Amazon ECR**）、最小权限 **AWS IAM** 角色、**AWS Batch** Spot Graviton（栈 **B**）、**AWS Step Functions** Distributed Map 状态机（栈 **M**），以及 **Amazon ECS** on **AWS Fargate** 加 **Amazon SQS**（栈 **F**）。所有资源带 **Project=article-0003** 供 **Cost Explorer** 筛选。

```bash
cd article-0003/infra/terraform
cp terraform.tfvars.example terraform.tfvars
# Set paths_bucket_name to a globally unique bucket in your account.
terraform init
terraform validate
terraform plan -var-file=terraform.tfvars
terraform apply -var-file=terraform.tfvars
```

apply 后，用 Terraform 输出连接 worker：

| 输出 | 实验值 | 栈 |
| --- | --- | --- |
| `paths_bucket` | 您的桶名 | B、M、F |
| `batch_job_queue_name` | `article-0003-batch-spot` | B |
| `batch_job_definition_name` | `article-0003-mc-worker` | B |
| `sfn_state_machine_arn` | `article-0003-mc-map` | M |
| `ecs_cluster_name` | `article-0003-mc` | F |
| `sqs_chunks_queue_url` | `article-0003-mc-chunks` | F |

共享基础与加密（`main.tf`、`kms.tf`）：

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

### 栈 B — AWS Batch Spot Graviton（`batch.tf`）

Spot 计算环境在两个私有子网使用 **c7g.4xlarge** 实例。作业定义设置 **retry_strategy**，仅在 Spot 回收主机时重试，与开篇日志中分块 **142** 的失败一致。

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

**实验中的数组重试策略：** 1000 万路径提交 `--array-properties size=320`。当某一子任务因 Spot 中断失败时，AWS Batch 按作业定义重试该子任务。我们在 `results/raw/B_10000000_2.json` 第 2 次运行记录 `chunk_errors: 1`，父作业仍为 `SUCCEEDED`。我们不会重提无关索引；重复支出限于一次分块重放。

### 栈 M — Step Functions Distributed Map（`step_functions.tf`）

栈 **M** 保持每次 Map 迭代负载很小。我们传递分块清单的 **S3 URI**，而非内联 PV 元数据——这修复了表 8 记录的 **256 KiB** Map 上限失败。**MaxConcurrency** 为 **128**，与栈 **B** 波次宽度一致。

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

**Map reducer：** Distributed Map 完成后，`ReducePortfolio` 状态调用 Lambda `${var.name_prefix}-map-reducer`。该函数列出 `runs/map-writer/` 键，按 **path 索引顺序** 合并各分块 Parquet PV 列，并写出 `runs/<run_id>/merged.parquet` 供 `compare_golden.py` 使用。Reducer 从不重新定价路径；仅拼接 worker 输出，使浮点累加与串行 golden harness 一致。

### 栈 F — ECS Fargate 与 SQS（`ecs.tf`）

栈 **F** 避免 Spot 回收但支付 Fargate 小时费。在向 **Amazon SQS** 灌入 320 条消息前，我们用 Terraform 变量 `ecs_prewarm_count`（默认 **8**）在 `aws_ecs_service.chunk_workers` 上预热 worker。这消除了首次 1000 万运行中 **3.1 分钟** 仅两任务的平台期。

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

Scenario Runner（或您的 CI 作业）为每个分块投递一条 SQS 消息，环境变量与 Batch array 子任务相同。提高预热数量时 **Amazon ECS** 会扩展 `desired_count`；1000 万路径第 2、3 次运行使用已预热的服务。

### IAM、最小权限与密钥（`iam.tf`）

我们不在 worker 主机上使用长期访问密钥。Batch 实例、Fargate 任务与 Map worker 任务承担的角色仅能读取情景 Parquet 并写入运行输出——别无其他。

| 角色 | 信任主体 | 数据访问 |
| --- | --- | --- |
| `${prefix}-batch-job` | `ecs-tasks.amazonaws.com` | S3 `paths/*` 读、`runs/*` 写、KMS 解密 |
| `${prefix}-ecs-task` | `ecs-tasks.amazonaws.com` | 相同 worker 策略 + 分块队列 SQS 消费 |
| `${prefix}-sfn` | `states.amazonaws.com` | 实验集群 `ecs:RunTask`、reducer `lambda:Invoke` |
| `${prefix}-batch-ec2` | `ec2.amazonaws.com` | Spot 主机 SSM core + worker S3 策略 |

`iam.tf` 中的 worker S3 范围（无 `s3:DeleteObject`、无 `*` 桶）：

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

**密钥：** Barrier 外汇条款与相关矩阵存放在 `s3://<bucket>/paths/macro-v1/` 下带版本的 JSON 中，使用 **SSE-KMS**（`alias/article-0003-mc-manifests`）。Worker 环境仅接收 `MANIFEST_URI`——从不接收交易台凭证或签名密钥。Scenario Runner 使用单独的 API Lambda 角色，可启动 Batch 与 Step Functions，但若无 runner 运行清单则不能任意读 S3 前缀。

**操作员访问：** 我们使用 IAM Identity Center 角色执行 Terraform apply 与拆除。CI OIDC 角色 `AWS_ROLE_ARN_ARTICLE_0003` 与 **GitHub Actions** 一致，在您附加 apply 权限前仅可 `plan`。

基准结束后运行 `terraform destroy -var-file=terraform.tfvars`，避免 IAM 角色与 KMS 密钥超出实验寿命。

变量默认 `aws_region` 为 `ap-northeast-1`，`name_prefix` 为 `article-0003`，`vpc_cidr` 为 `10.30.0.0/16`（`variables.tf`）。

### CI/CD 流水线

GitHub Actions 工作流 `.github/workflows/article-0003-mc-lab.yml` 在每次推送或拉取请求触及 `article-0003/**` 时运行。

1. **terraform-validate** — `terraform fmt -check`、`init -backend=false` 与 `validate`。
2. **measured-results-schema** — 断言 `results/measured-results.csv` 具有预期表头与 **18** 行数据。
3. **harness-tests** — `pip install -r harness/requirements.txt` 与 `pytest harness/tests`。
4. **terraform-plan**（仅手动 `workflow_dispatch`）— OIDC 角色 `AWS_ROLE_ARN_ARTICLE_0003` 对您的 backend 执行 `terraform plan`。

这可防止 IaC 语法与证据 schema 偏离文章。

### Worker 镜像构建与推送

```bash
cd article-0003/harness
docker build -t article-0003-mc-worker:latest .
aws ecr get-login-password --region ap-northeast-1 | \
  docker login --username AWS --password-stdin <account>.dkr.ecr.ap-northeast-1.amazonaws.com
docker tag article-0003-mc-worker:latest <ecr_url>:lab-{git_short_sha}
docker push <ecr_url>:lab-{git_short_sha}
```

`harness/Dockerfile` 复制 `pricer/` 并设置 `ENTRYPOINT ["python", "worker.py"]`。每个容器接收：

| 环境变量 | 用途 |
| --- | --- |
| `RUN_ID` | 关联 S3 输出前缀 |
| `CHUNK_ID` | Batch 数组索引或 Map 项 id |
| `PATH_START` / `PATH_END` | 半开路径索引区间 |
| `MANIFEST_URI` | 种子与 barrier JSON 的 S3 URI |
| `OUTPUT_PREFIX` | 分块 Parquet 的 S3 前缀 |

Worker 在 stdout 为每个分块输出一行 JSONL 计时，供编排器采集。

**Worker 数值稳定性：** 路径依赖敲入 PV 在 **NumPy float64** 下运行，每个分块单线程。我们在每份清单 JSON 中固定全局种子，使分布式分块复现串行 golden 抽样。分块输出在上传前按 `path_index` 排序。Reducer 按该顺序拼接，并行调度不会改变组合求和。存储不使用 float32；Parquet 列端到端保持 float64。

### 分块契约

1. 按分块划分路径索引 `[start, end)`（100 万路径 32 块；1000 万路径 320 块）。
2. 仅读取该范围内的 Parquet 冲击行。
3. 写出 `s3://<bucket>/runs/<run_id>/chunks/<chunk_id>.parquet`，内含 PV 向量。
4. 合并分块并计算组合损失指标；将计时导出到 `results/logs/chunks_<stack>_<paths>_<run>.jsonl`。

### 提交栈 B（AWS CLI）

我们为图 4 捕获了以下控制台输出（`results/logs/batch-submit.txt`）：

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

![Batch 提交输出](./assets/terminal-submit-batch-run.svg)

图 4 显示 1000 万路径数组规模 **320** 与父作业 `RUNNING`——表 7 中栈 **B** 每次 1000 万计时行复用的扇出宽度。

栈 **M** 与 **F** 通过 Scenario Runner DevTool 或 Step Functions / ECS API，使用相同 worker 镜像与 S3 清单。

### 将指标写入 `results/raw/`

每次作业达到 `SUCCEEDED` 后，我们用 `harness.record_run` 导出证据。该 CLI 调用 AWS API（`batch:DescribeJobs`、`states:DescribeExecution` 或 `ecs:DescribeTasks`），合并分块 JSONL 计时，并可查询标签 **Project=article-0003** 的 Cost Explorer。每个文件存储 `aws_evidence` 对象，含控制面毫秒级 `started_at_ms` / `stopped_at_ms` 及 `service`、`resource_id`、`status`。

栈 **B** 1000 万路径第 1 次运行使用：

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

栈 **M** 使用 `--sfn-execution-arn`，栈 **F** 使用 `--ecs-task-arn`（见 `harness/README.md`）。重复直到 `results/raw/` 含全部 **18** 次运行。

### 从 AWS 证据刷新图表

```bash
python -m harness.gen_evidence --bind-article
```

该命令从我们在 AWS 采集的同一批 `results/raw/*.json` 与 `results/logs/*.txt` 重绘 `assets/chart-*.svg` 与终端截图。不会编造延迟或成本。

![Scenario Runner UI](./assets/devtool-scenario-runner.svg)

Scenario Runner 分配运行 ID **`sim-B-10000000-1`**（情景批处理、栈 B、1000 万路径、第 1 次重复）。该 ID 与 AWS Batch 作业 `sim-batch-b-10000000-run1` 及证据文件 `results/raw/B_10000000_1.json` 一致。DevTool 显示的 **41.86 美元** 运行成本对应 `measured-results.csv` 第 1 次运行，而非表 7 中三次平均 **41.99 美元**。`sim-` 前缀表示 S3 中版本化的宏观情景包。

![Golden 与分布式校验](./assets/diagram-mc-validation-path.svg)

校验图将 **50,000** 条 golden 路径经串行 Batch 作业定价，再与合并后的分布式 PV 做差——表 6 引用的 **0.089 bp** 最大偏差比表 1 交易台上限 **0.15 bp** 低 **41%**。

## 校验

### Golden 串行与分布式一致性

我们将 **50,000** 条路径串行定价到 `results/golden/pv.parquet`。对相同种子合并分布式分块输出，再以基点 diff PV 列：

```bash
python harness/compare_golden.py \
  --run-id sim-B-10000000-1 --stack B \
  --golden-parquet results/golden/pv.parquet \
  --distributed-parquet results/runs/sim-B-10000000-1/merged.parquet \
  --out results/golden-compare.json
```

脱敏账户 ID 后，将 stdout 保存到 `results/logs/golden-compare.txt` 作为图 5。我们那次运行打印 **PASS**，`mean_pv_delta_bp=0.012`、`max_path_pv_delta_bp=0.089`、`tail_loss_p99_delta_bp=0.041`（`results/golden-compare.json`）。

![Golden 对比输出](./assets/terminal-golden-vs-distributed.svg)

图 5 记录 **PASS**，最大每条路径偏差 **0.089 bp**，相对 **0.15 bp** 门槛有 **40.7%** 余量，在记录编排计时前栈 **B** 已通过。

**为何此门槛在计时表之前：** 若分布式分块偏离串行 pricer，编排优势毫无意义。**0.089 bp** 最大每条路径偏差远在表 1 交易台 **0.15 bp** 上限内。该界限使我们能把 **71.2%** 中位墙钟差距归因于 Batch 对 Fargate——而非 payoff 缺陷。

**Map reducer 检查：** 栈 **M** 在 reducer Lambda 完成后对 `runs/sim-M-10000000-1/merged.parquet` 重跑 `compare_golden.py`。Reducer 仅按路径顺序拼接 worker Parquet；从不重新定价。图 5 与 `results/golden-compare.json` 记录栈 **B** 参考合并（`sim-B-10000000-1`）**0.012 bp** 均值与 **0.089 bp** 最大值——接受 Map reducer 输出时复用相同容差。

**Batch Spot 一致性：** 栈 **B** 与 Fargate worker 使用相同容器入口。栈 **B** 在 1000 万路径上的 golden 一致性确认 Spot 主机未改变数值结果——仅墙钟与 `chunk_errors` 计数变化。

### 规模矩阵（18 次运行）

对每个栈 **B**、**M**、**F** 与路径数 **1M**、**10M**，我们在 AWS 中各跑 **三** 次端到端作业。我们在 `results/raw/<stack>_<paths>_<run>.json` 存储控制面时间戳（`started_at_ms`、`stopped_at_ms`）与分块计时。墙钟秒数由这些 API 字段推导。栈之间 RNG 种子未改。

### 校验命令

| 步骤 | 命令或检查 | 预期 |
| --- | --- | --- |
| 作业状态 | `aws batch describe-jobs` / SFN `DescribeExecution` | `SUCCEEDED` |
| Golden diff | `compare_golden.py` | `PASS`，最大偏差 &lt; **0.15** bp |
| 证据文件 | `ls results/raw/*.json \| wc -l` | **18** 个文件 |
| CSV schema | CI 作业 `measured-results-schema` | 表头 + **18** 行 |
| 单元测试 | `pytest harness/tests -q` | 通过 |

实验通过标准（AWS 重跑后全部满足）：

- Golden 与分布式平均 PV 在 **0.05** bp 内 — 观测 **0.012** bp（`results/golden-compare.json`）。
- 最大每条路径偏差在 **0.15** bp 内 — 观测 **0.089** bp（图 5 终端输出）。
- 除栈 B 1000 万第 2 次运行已记录的 Spot 重试外，每个栈每个规模三次端到端成功。

### 表 6 — 校验准则

| 测试 | 条件 | 运行次数 | 指标 | 通过 |
| --- | --- | ---: | --- | --- |
| Golden 一致性 | 50,000 路径，串行 vs 分布式 | 1 | 最大 PV 偏差 | PASS（0.089 bp） |
| 规模 1M | 相同种子，全栈 | 3 | median、p99、errors | PASS |
| 规模 10M | 相同种子，全栈 | 3 | median、p99、USD | PASS |
| Spot 回收 | 栈 B 1000 万第 2 次 | 1 | 重试次数 | PASS（已记录） |

## 测量结果

我们在 AWS 执行 **18** 次端到端运行（三栈 × 两种路径规模 × 三次重复）。每行关联 `results/raw/*.json` 中 `aws_evidence.status=SUCCEEDED`。聚合在 `results/measured-results.csv`。

栈 **B** 在 1000 万路径上中位端到端时间 **1181.8 秒**。第 1 次运行显示 Batch 作业 `sim-batch-b-10000000-run1`，`end_to_end_s=1181.8` 由 `results/raw/B_10000000_1.json` 中 `aws_evidence.started_at_ms` 与 `stopped_at_ms` 计算。栈 **F** 在三次 ECS 支撑运行上 p99 端到端 **4112.4 秒**。图 6 绘制 1000 万路径中位与 p99 运行时间。

**编排 vs payoff：** 表 7 仅含计时与成本，因 golden 检查已通过。最慢栈 **F** 中位 **4106.2 秒** 为栈 **B** 的 **3.5×**，而每条路径 PV 误差仍低于 **0.1 bp**。在一致性门槛保持绿色时，FinOps 可权衡每次 1000 万平均 **18.20 美元** 差距（图 8），而无需重开模型校验。

**Spot 重试影响（1000 万第 2 次）：** 父作业墙钟 **1181.3 秒** vs 第 1 次 **1181.8 秒**——**0.05%** 波动（`measured-results.csv`）。该行 `chunk_errors` 为 **1**。分块 p99 **379.5 秒** vs 各次中位 **381.5 秒**，尾部未主导中位数。成本升至 **42.10 美元**（相对第 1 次 **+0.6%**），来自一次额外分块重放。

**相同正确性下 Map vs Batch：** 栈 **M** 中位 **1803.5 秒** 介于 **B** 与 **F** 之间，表 7 **零** 分块错误。Step Functions 转换费出现在图 8 编排切片（**M** 平均编排 **4.1 美元** vs **B** **0.6 美元**，见 `results/cost-breakdown-10m.json`）。

![各栈中位与 p99](./assets/chart-median-p99-by-stack.svg)

图 6：栈 **B** 中位 **1181.8 秒** 在 1000 万路径上比栈 **F** **4106.2 秒** 快 **71.2%**；Map **M** 中位 **1803.5 秒** 比 **B** 长 **52.6%**。

栈 B 从 `results/raw/B_10000000_1.json` 绘制 **320** 个分块完成事件（图 7）。**128** 宽并行下的数组波次带来平坦启动，随后快速子任务先于每波次拖尾者完成形成凹形爬升；波次上限落在 **128 / 256 / 320** 分块。

![分块完成时间线](./assets/chart-chunk-completion-timeline.svg)

图 7 将每个子任务的 `wall_s` 映射到墙钟（波次内 `startup + wall_s`）。不是分块时长的顺序求和，也不是单一斜线。

Batch B 每次 1000 万平均 **41.99 美元**，比 Fargate F 省 **18.20 美元**（图 8）。

![每次运行成本](./assets/chart-cost-per-run-stacked.svg)

图 8 中 Map **M** 编排切片平均 **4.1 美元** vs Batch **B** **0.6 美元**——**3.50 美元** 溢价解释了 1000 万路径上 **48.95 美元** 与 **41.99 美元** 平均差距的很大一部分。

### 表 7 — 测量结果（中位 E2E 与分块时间；平均 USD；chunk errors = 三次重复最大值）

| 栈 | 路径 | 端到端（秒） | 中位分块（秒） | p99 分块（秒） | 分块错误 | 平均 USD/次 | Δ E2E vs 最慢 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| B | 1,000,000 | 82.4 | 40.7 | 43.0 | 0 | 5.05 | -98.0% |
| B | 10,000,000 | 1181.8 | 352.5 | 381.5 | 1 | 41.99 | -71.2% |
| M | 1,000,000 | 117.8 | 46.1 | 48.8 | 0 | 5.80 | -97.1% |
| M | 10,000,000 | 1803.5 | 407.6 | 436.7 | 0 | 48.95 | -56.1% |
| F | 1,000,000 | 169.1 | 53.5 | 55.9 | 0 | 6.99 | -95.9% |
| F | 10,000,000 | 4106.2 | 472.0 | 500.8 | 0 | 60.19 | 0.0% |

## 失败与修复

**栈 B Spot 回收（1000 万，第 2 次）：** AWS Batch 以 `FAILED` 停止数组索引 **142**（`Host EC2 Spot Instance interrupted`）。作业定义 `retry_strategy` 重跑该子任务；证据显示 `results/raw/B_10000000_2.json` 中 `chunk_errors: 1`，父作业 `SUCCEEDED`。端到端 **1181.3 秒** vs 第 1 次 **1181.8 秒**（**0.05%**）。运行成本 **42.10 美元** vs `results/raw/B_10000000_1.json` 中 Cost Explorer 标签下第 1 次 **41.86 美元**（**+0.6%**；表 7 的 **41.99 美元** 为三次平均）。两者仍在 **45** 分钟交易台 SLA 内。

**Map 负载大小（栈 M，首次部署）：** 早期 Map 状态输入因内联 PV 元数据超过 **256 KiB**。我们将元数据移至 S3，仅传递 URI。Map 执行随后达到 `SUCCEEDED`。

**Fargate 扩容（栈 F）：** 首次 1000 万运行在 ECS 扩到目标前 **3.1 分钟** 仅两任务。我们在将全部 SQS 消息入队前预热 `desiredCount`。第 2、3 次运行 p99 改善。

### 表 8 — 成功 / 失败矩阵

| 场景 | 预期 | 实际 | 根因 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| B 分块中 Spot 回收 | 重试分块 | 1 失败子任务（索引 142） | Spot 中断 | 作业定义重试 + 分块 142 重放 | PASS（E2E +0.05%） |
| M 负载过大 | Map 启动 | 首次运行失败 | 内联 JSON | S3 URI 引用 | PASS |
| F 扩容滞后 | 稳定 worker | 第 0 分钟仅 2 任务 | 冷 desiredCount | 预热服务 | PASS |

## 局限

我们仅在 **ap-northeast-1** 测试外汇敲入障碍。未将模型标记与上市波动面对照校验。未覆盖日内限额或交易簿集成。

### 表 9 — 局限

| 未测试 | 边界 | 风险 | 缓解 |
| --- | --- | --- | --- |
| 多 Region 主动-主动 | 单 Region 实验 | DR 缺口 | 复制清单 |
| Autocallables | 仅障碍类 | Payoff 不匹配 | 复用 worker 壳 |
| 实时行情 | 冻结 Parquet | 冲击陈旧 | 版本化 S3 前缀 |

## 清理

按部署逆序拆除实验资源。在 `destroy` 前取消在途作业，使 Spot 实例干净排空。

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

核对账单与安全：

```bash
aws ce get-cost-and-usage \
  --time-period Start=$(date -u +%Y-%m-01),End=$(date -u +%Y-%m-%d) \
  --granularity MONTHLY \
  --filter '{"Tags":{"Key":"Project","Values":["article-0003"]}}' \
  --metrics BlendedCost
```

24 小时后，Cost Explorer 在标签 `Project=article-0003` 上应显示 **无** 计算支出。确认 AWS Batch 队列零 `RUNNABLE` 作业，Step Functions 无 `RUNNING` 执行。

### 表 10 — 清理检查清单

| 资源 | 删除操作 | 验证 | 持续成本风险 |
| --- | --- | --- | --- |
| Batch CE / 队列 / 作业定义 | `terraform destroy` | 无 `RUNNABLE` 作业 | Spot CE 小时 |
| Step Functions 状态机 | destroy | 无 `RUNNING` 执行 | Map 转换 |
| ECS 集群 / 服务 / SQS | destroy | 0 任务、空队列 | Fargate + SQS |
| IAM 角色 + 实例配置文件 | destroy | 无 `article-0003-*` 命名角色 | 无（审计漂移） |
| KMS 密钥 `alias/article-0003-mc-manifests` | destroy（7 天窗口） | 无 CMK 授权 | KMS 月费 |
| CloudWatch 日志组 `/aws/batch/*`、`/ecs/*` | 随栈 destroy | 无保留流 | 摄取存储 |
| S3 运行前缀 | `aws s3 rm` | `runs/` 列表为空 | 版本化存储 |
| ECR 镜像 | 生命周期或手动 | 可选保留 worker 标签 | ECR GB-月 |

## 结论

当 1000 万路径中位墙钟须低于 **45** 分钟交易台 SLA 时，使用 **Batch Spot Graviton**。当单次平均成本应接近 **41.99 美元** 且可重试 Spot 分块时，使用 **AWS Batch Spot Graviton**。当运维团队希望托管扇出且 Map 输入为 S3 URI 时，使用 **Step Functions Map**。仅当 Spot 不可行且已预热 ECS `desiredCount` 时使用 **Fargate**。不要在未配 Fargate worker 的情况下用单一 Lambda 跑 1000 万障碍路径。

### 表 11 — 最终决策

| 何时用 Batch B | 何时用 Map M | 何时用 Fargate F | 避免 |
| --- | --- | --- | --- |
| Spot 容量可用时，1000 万路径依赖型 MC 的默认选择。 | 需要托管扇出、少碰 Batch 运维时。 | 需要稳定并发、无 Spot 回收；接受溢价。 | 1000 万路径单一 Lambda |

## References

Jex, M., Henderson, R., & Wang, D. (1999). Pricing exotics under the smile. *Risk*, *12*(11), 72–75. J.P. Morgan Securities Inc., London Derivatives Research.

Khuong-Huu, P. (1999). Swaptions with a smile. *Risk*, *12*(8), 107–111. J.P. Morgan, London.
