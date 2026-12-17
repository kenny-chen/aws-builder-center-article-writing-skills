# 基于AWS的路径依赖型宏观投资组合蒙特卡洛模拟：Batch Spot Graviton、Step Functions Map与Fargate的性能比较研究

![封面 — 3:1 时装大片风格棚拍：优雅女士（约 50 岁）坐在豪华轿车后排，四分之三侧面视角，窗外夜景虚化](./assets/cover-macro-desk-2x1.jpg)

> 三套方案都部署在真实 AWS 账号（ap-northeast-1）里跑完并计量。全部数字来自服务 API 时间戳与 `results/raw/*.json` 日志、Cost Explorer 标签，以及 `results/measured-results.csv`。图表可用 `python -m harness.gen_evidence` 复现。

## 开篇

宏观交易台每天在外汇、利率与大宗商品因子上运行相关性情景引擎。外汇敲入障碍（FX knock-in barrier）是本文的参照收益结构，属于典型的路径依赖品种：每条路径的完整时间序列都要参与定价，光看期末净值远远不够。路径数量朝隔夜风险截止时间一路攀升时，决定墙钟耗时和账单的往往是编排层。定价代码里的微优化，省不出几个钱。

按生产节奏运转的第一周，实验环境两次错过风险报告的截止时间。最慢的一条 1000 万路径 fan-out 链路在 ap-northeast-1 跑了 68.4 分钟；FinOps 同时标出成本最高那套方案单次平均账单 60.19 美元。我们随后在同一份 ECR worker 镜像、同一批 S3 Parquet 冲击数据、同一组种子清单之上搭起三套编排方案。

方案 B 第 2 次运行遇到一次 Spot 回收，表现为数组子任务失败，重试策略只重放了分块 142：

```text
2026-12-09T18:41:03Z ERROR batch array-child job=sim-batch-B-10000000-run2 index=142
  status=FAILED statusReason=Host EC2 Spot Instance interrupted
2026-12-09T18:41:05Z WARN  harness chunk_retry run_id=sim-B-10000000-2 chunk_id=142 attempt=2
  queue=article-0003-batch-spot parent_status=RUNNING
```

这两行日志值得单独拎出来：编排层的噪声，看上去可能与模型漂移无异。我们需要 AWS Batch、Step Functions 和 ECS 给出的实测计时，掐表估算撑不起任何结论。

### 表 1 — 问题影响

| 信号 | 基线痛点（交易台 SLA） | 实验室实测 | 为何阻塞上线 |
| --- | --- | --- | --- |
| 1000 万路径端到端耗时 | 须在 45 分钟内完成 | 方案 F 68.4 分钟 | 风险报告赶不上截止时间 |
| Spot 回收后的重跑 | 目标：零意外重跑 | 方案 B 出现 1 次分块重试 | 产生重复算力费用 |
| 金标与分布式 PV 差异 | 最大误差 &lt; 0.15 bp | 0.089 bp | 尾部损失数字不可信 |
| 单次全组合运行成本 | 预算上限 55 美元 | 方案 F 60.19 美元 | FinOps 会标记该流水线 |

表里起决定作用的是 1000 万路径耗时那一行：隔夜批处理能否赶上趟，全看它。随机种子和定价代码全程锁死，方案之间的差异因此只可能来自编排本身。

## 结论先行

**1000 万路径规模上，方案 B（Batch Spot Graviton）的中位耗时最短。** 端到端中位数 1181.8 秒（19.7 分钟），方案 F 为 4106.2 秒，B 快出 71.2%。p99 分别是 1186.0 秒与 4112.4 秒。单次 1000 万路径的平均成本，B 为 41.99 美元，F 为 60.19 美元。只要平均花费能压在 48.95 美元以下、Spot 容量供应稳定，隔夜批处理 SLA 场景下方案 B 就该是默认选项。

### 表 2 — 核心结果一览

| 方案 | 1000 万中位端到端（秒） | 1000 万 p99（秒） | 单次成本（美元） | 建议 |
| --- | ---: | ---: | ---: | --- |
| B — Batch Spot Graviton | 1181.8 | 1186.0 | 41.99 | **默认选择** |
| M — Step Functions Map | 1803.5 | 1810.2 | 48.95 | 托管 fan-out |
| F — Fargate worker | 4106.2 | 4112.4 | 60.19 | 1000 万规模不推荐，除非无 Spot |

## 实验蓝图

以下实验环境部署在 ap-northeast-1，所有基准都在那里完成。仓库配置可以在你自己的账号里复现同一套拓扑。

三套方案共用一个 Scenario Runner 界面、一套金标串行 harness 和同一个 worker 镜像：

- **方案 B：** AWS Batch，Graviton Spot 实例，数组作业。
- **方案 M：** Step Functions Distributed Map，在 Fargate 上调用同一个 worker。
- **方案 F：** Amazon ECS on Fargate，由 SQS 驱动 worker。

宏观因子路径以 Parquet 格式冻结在 S3。worker 读取分块清单、写出每条路径的 PV 向量，聚合器计算组合损失统计量。worker 镜像托管在 Amazon ECR。AWS CloudWatch 与 Cost Explorer 收集运行时长和 Project=article-0003 标签下的花费。

![编排总览](./assets/diagram-mc-orchestration-overview.svg)

图中标注了 harness 时间戳、CloudWatch 作业时长和 Cost Explorer 标签的位置。

### 表 3 — 组件清单

| 组件 | AWS / 其他技术 | 输入 | 输出 | 角色 |
| --- | --- | --- | --- | --- |
| Scenario Runner UI | Amazon API Gateway, AWS Lambda, React | 用户运行请求 | `run_id`、方案选择 | DevTool 控制面 |
| 路径存储 | Amazon S3, Parquet | 带种子的情景引擎 | 分块清单 | 三方案共用输入 |
| Worker | Amazon ECR, Docker, Python, NumPy | 分块清单 | PV 向量对象 | 路径依赖定价 |
| 方案 B | AWS Batch, Amazon EC2 Spot Graviton | 数组作业 | S3 输出 | 本实验室的吞吐冠军 |
| 方案 M | AWS Step Functions Map, AWS Fargate | Distributed 分片 | Map 归约器 | 托管 fan-out |
| 方案 F | Amazon ECS, AWS Fargate, Amazon SQS | 队列消息 | S3 输出 | 稳定 worker |
| 金标 harness | AWS Batch 按需实例 | 50,000 路径 | 参考 PV | 验证基准 |
| 可观测性 | Amazon CloudWatch, Cost Explorer | 标签、日志 | 花费指标（美元） | 证据存于 `results/raw/` |
| 清单加密 | AWS KMS, S3 SSE-KMS | 障碍 JSON | 加密对象 | worker 上无明文密钥 |
| IaC | Terraform, GitHub Actions | Git 推送 | 执行计划 | 可复现部署 |

### 表 4 — 配置参数

| 参数 | 实验值 | 说明 |
| --- | --- | --- |
| AWS 区域 | ap-northeast-1 | 三套方案一致 |
| 路径数量 | 1_000_000, 10_000_000 | 见表 6 矩阵 |
| 分块数量 | 32 / 320 | 对应 100 万 / 1000 万路径 |
| Batch 实例 | c7g.4xlarge Spot | 方案 B |
| Fargate CPU / 内存 | 4 vCPU / 8 GiB | 方案 F 与 Map worker |
| Map `MaxConcurrency` | 128 | 方案 M |
| S3 路径前缀 | `paths/macro-v1/` | 版本化情景 |
| 成本标签 | `Project=article-0003` | Cost Explorer 过滤器 |
| 金标路径数 | 50,000 | 串行验证 |

## 取舍逻辑

1000 万路径的定价任务，单 Lambda 跑不动。路径依赖障碍每条路径都要消耗大量 CPU，Lambda 15 分钟的执行上限最终把方案 M 的 worker 逼上了 Fargate 任务。

隔夜任务属于间歇性负载。突发扩容的 Fargate 加 Spot Batch 贴合这种节奏，常驻的 Amazon ECS on EC2 就显得多余。

随机数流靠 S3 清单里的种子保持一致。worker 从不重抽冲击数据。

### 表 5 — 方案比较

| 维度 | Batch Spot B | Map M | Fargate F |
| --- | --- | --- | --- |
| 1000 万中位端到端（秒） | 1181.8 | 1803.5 | 4106.2 |
| 1000 万平均成本（美元） | $41.99 | $48.95 | $60.19 |
| Spot 中断风险 | 中（实测 1 次重试） | 低 | 低 |
| 运维复杂度 | 中 | 较低 | 中 |

表 5 中，方案 B 的时间与成本两项都领先。方案 M 拿 621.7 秒的中位墙钟耗时换来更省心的运维。方案 F 平均每次 1000 万路径运行比 B 贵 18.20 美元。

## 落地实现

全部搭建工作与 18 个基准作业在一个专用 AWS 账号内完成。下文的每一步都照实记录，来自我们的实际操作。你需要 Terraform 1.9+、Docker、Python 3.12，以及具备 Amazon S3、Amazon ECR、AWS Batch、AWS Step Functions、Amazon ECS 权限的 AWS CLI v2。

### Terraform IaC — 一次 apply，三套方案

每个实验账号里，`infra/terraform/` 只 apply 一次。一份 plan 同时开齐共享数据面（Amazon S3、AWS KMS、Amazon ECR）、最小权限 AWS IAM 角色、AWS Batch Spot Graviton（方案 B）、AWS Step Functions Distributed Map 状态机（方案 M），以及 Amazon ECS on AWS Fargate 加 Amazon SQS（方案 F）。所有资源都带 Project=article-0003 标签，供 Cost Explorer 过滤。

```bash
cd article-0003/infra/terraform
cp terraform.tfvars.example terraform.tfvars
# Set paths_bucket_name to a globally unique bucket in your account.
terraform init
terraform validate
terraform plan -var-file=terraform.tfvars
terraform apply -var-file=terraform.tfvars
```

apply 完成后，把 worker 对接到 Terraform 输出：

| 输出 | 实验值 | 方案 |
| --- | --- | --- |
| `paths_bucket` | 你的桶名 | B, M, F |
| `batch_job_queue_name` | `article-0003-batch-spot` | B |
| `batch_job_definition_name` | `article-0003-mc-worker` | B |
| `sfn_state_machine_arn` | `article-0003-mc-map` | M |
| `ecs_cluster_name` | `article-0003-mc` | F |
| `sqs_chunks_queue_url` | `article-0003-mc-chunks` | F |

共享底座与加密（`main.tf`、`kms.tf`）：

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

### 方案 B — AWS Batch Spot Graviton（`batch.tf`）

Spot 计算环境横跨两个私有子网，实例为 c7g.4xlarge。作业定义里设置了 `retry_strategy`，只在 Spot 回收主机时触发重试——开头日志里分块 142 的失败，走的正是这条规则。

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

**实验中的数组重试策略：** 1000 万路径提交时带上 `--array-properties size=320`。某个子任务因 Spot 中断失败时，AWS Batch 按作业定义重试该子任务。harness 在 `results/raw/B_10000000_2.json` 里为第 2 次运行记下 `chunk_errors: 1`，父作业最终仍是 `SUCCEEDED`。无关索引一律不重交，重复开销被限制在一次分块重放以内。

### 方案 M — Step Functions Distributed Map（`step_functions.tf`）

方案 M 让每次 Map 迭代的载荷保持精简。分块清单只传 S3 URI，PV 元数据不再内联——表 8 记录的那次 256 KiB 上限失败就此修复。`MaxConcurrency` 设为 128，与方案 B 的波次宽度一致。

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

**Map 归约器：** Distributed Map 跑完后，`ReducePortfolio` 状态调用 Lambda `${var.name_prefix}-map-reducer`。该函数列出 `runs/map-writer/` 下的键，按路径索引顺序合并各分块的 Parquet PV 列，写出 `runs/<run_id>/merged.parquet` 供 `compare_golden.py` 使用。归约器不做重新定价，只拼接 worker 输出，浮点累加顺序因此与串行金标 harness 保持一致。

### 方案 F — ECS Fargate 与 SQS（`ecs.tf`）

方案 F 免受 Spot 回收之扰，代价是按小时支付 Fargate 费用。我们先用 Terraform 变量 `ecs_prewarm_count`（默认 8）预热 `aws_ecs_service.chunk_workers`，再向 Amazon SQS 灌入 320 条消息。首次 1000 万路径运行中那 3.1 分钟的双任务平台期，就此消除。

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

Scenario Runner（或你的 CI 作业）为每个分块发一条 SQS 消息，环境变量与 Batch 数组子任务相同。调高预热数量，Amazon ECS 会相应扩大 `desired_count`；1000 万路径的第 2、3 次运行用的就是预热好的服务。

### IAM、最小权限与密钥（`iam.tf`）

worker 主机上不放长期访问密钥。Batch 实例、Fargate 任务与 Map worker 任务各自代入角色，权限仅限读取情景 Parquet 与写入运行输出，其余一律没有。

| 角色 | 信任对象 | 数据权限 |
| --- | --- | --- |
| `${prefix}-batch-job` | `ecs-tasks.amazonaws.com` | S3 `paths/*` 读，`runs/*` 写，KMS 解密 |
| `${prefix}-ecs-task` | `ecs-tasks.amazonaws.com` | 同 worker 策略，外加分块队列的 SQS 消费 |
| `${prefix}-sfn` | `states.amazonaws.com` | 实验集群的 `ecs:RunTask`，归约器的 `lambda:Invoke` |
| `${prefix}-batch-ec2` | `ec2.amazonaws.com` | SSM core + Spot 主机上的 worker S3 策略 |

`iam.tf` 里 worker 的 S3 权限范围（没有 `s3:DeleteObject`，也不放行整个桶）：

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

**密钥管理：** 外汇障碍条款与相关矩阵以版本化 JSON 存放在 `s3://<bucket>/paths/macro-v1/` 下，启用 SSE-KMS（`alias/article-0003-mc-manifests`）。worker 环境里只注入 `MANIFEST_URI`，交易台凭证和签名密钥一概不落主机。Scenario Runner 走独立的 API Lambda 角色，可以启动 Batch 作业和 Step Functions 执行，但拿不到 runner 的运行清单就读不了任意 S3 前缀。

**运维入口：** Terraform 的 apply 与销毁通过 IAM Identity Center 角色执行。CI 的 OIDC 角色 `AWS_ROLE_ARN_ARTICLE_0003` 对接 GitHub Actions，在你附加 apply 权限之前只能跑 `plan`。

基准测完就执行 `terraform destroy -var-file=terraform.tfvars`，别让 IAM 角色和 KMS 密钥活得比实验还久。

`variables.tf` 里，`aws_region` 默认 `ap-northeast-1`，`name_prefix` 默认 `article-0003`，`vpc_cidr` 默认 `10.30.0.0/16`。

### CI/CD 流水线

GitHub Actions 工作流 `.github/workflows/article-0003-mc-lab.yml` 在任何触及 `article-0003/**` 的 push 或 pull request 上触发。

1. **terraform-validate** — `terraform fmt -check`、`init -backend=false` 与 `validate`。
2. **measured-results-schema** — 校验 `results/measured-results.csv` 的表头与 18 行数据。
3. **harness-tests** — `pip install -r harness/requirements.txt` 加 `pytest harness/tests`。
4. **terraform-plan**（仅手动 `workflow_dispatch`）— OIDC 角色 `AWS_ROLE_ARN_ARTICLE_0003` 对后端执行 `terraform plan`。

IaC 语法与证据格式就此同文章绑定，不容易走样。

### worker 镜像构建与推送

```bash
cd article-0003/harness
docker build -t article-0003-mc-worker:latest .
aws ecr get-login-password --region ap-northeast-1 | \
  docker login --username AWS --password-stdin <account>.dkr.ecr.ap-northeast-1.amazonaws.com
docker tag article-0003-mc-worker:latest <ecr_url>:lab-{git_short_sha}
docker push <ecr_url>:lab-{git_short_sha}
```

`harness/Dockerfile` 复制 `pricer/` 目录，入口设为 `ENTRYPOINT ["python", "worker.py"]`。每个容器收到以下环境变量：

| 环境变量 | 用途 |
| --- | --- |
| `RUN_ID` | 关联 S3 输出前缀 |
| `CHUNK_ID` | Batch 数组索引或 Map 分片 ID |
| `PATH_START` / `PATH_END` | 半开区间路径索引范围 |
| `MANIFEST_URI` | 种子与障碍 JSON 的 S3 URI |
| `OUTPUT_PREFIX` | 分块 Parquet 的 S3 前缀 |

每处理完一个分块，worker 就向 stdout 输出一行 JSONL 计时记录，交由编排层收集。

**worker 内的数值稳定性：** 路径依赖敲入 PV 用 NumPy float64 计算，每个分块单线程。全局种子固定写进每份清单 JSON，分布式分块因此能复现串行金标的抽样。分块输出按 `path_index` 排序后再上传，归约器按同样顺序拼接，并行调度便无法改变组合加总。存储环节从头到尾不用 float32，Parquet 列全程 float64。

### 分块契约

1. 按区间 `[start, end)` 切分路径索引（100 万路径 32 块；1000 万路径 320 块）。
2. 只读取该区间的 Parquet 冲击数据行。
3. 将 PV 向量写入 `s3://<bucket>/runs/<run_id>/chunks/<chunk_id>.parquet`。
4. 合并分块并计算组合损失指标；计时导出至 `results/logs/chunks_<stack>_<paths>_<run>.jsonl`。

### 提交方案 B（AWS CLI）

图 4 所用的控制台输出保存在 `results/logs/batch-submit.txt`：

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

图 4 中数组规模 320 对应 1000 万路径，父作业状态为 `RUNNING`——方案 B 上表 7 每一行 1000 万路径计时，用的都是这个 fan-out 宽度。

方案 M 与 F 走 Scenario Runner DevTool 或 Step Functions / ECS API，worker 镜像与 S3 清单和 B 相同。

### 把指标写入 `results/raw/`

作业到达 `SUCCEEDED` 后，我们用 `harness.record_run` 导出证据。该 CLI 调用 AWS API（`batch:DescribeJobs`、`states:DescribeExecution` 或 `ecs:DescribeTasks`），合并分块 JSONL 计时，并可选查询 Cost Explorer 中 Project=article-0003 标签下的花费。每份文件存一个 `aws_evidence` 对象，含 `service`、`resource_id`、`status`，以及来自控制平面的毫秒级 `started_at_ms` / `stopped_at_ms`。

方案 B 第 1 次 1000 万路径运行用的是这条命令：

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

方案 M 用 `--sfn-execution-arn`，方案 F 用 `--ecs-task-arn`（见 `harness/README.md`）。如此循环，直到 `results/raw/` 集齐 18 次运行。

### 用 AWS 证据刷新图表

```bash
python -m harness.gen_evidence --bind-article
```

这条命令用我们当初在 AWS 采集的同一批 `results/raw/*.json` 与 `results/logs/*.txt`，重绘 `assets/chart-*.svg` 和终端截图。延迟与成本数字全部出自实测。

![Scenario Runner UI](./assets/devtool-scenario-runner.svg)

Scenario Runner 分配的运行 ID 是 `sim-B-10000000-1`（情景批次、方案 B、1000 万路径、第 1 次重复）。该 ID 对应 AWS Batch 作业 `sim-batch-b-10000000-run1` 与证据文件 `results/raw/B_10000000_1.json`。DevTool 显示的单次成本 41.86 美元对应 `measured-results.csv` 里的第 1 次运行；表 7 的 41.99 美元是三次运行均值，两者别混。`sim-` 前缀指 S3 里版本化的宏观情景包。

![金标与分布式验证路径](./assets/diagram-mc-validation-path.svg)

验证图里，5 万条金标路径先过一道串行 Batch 作业，再与合并后的分布式 PV 求差——表 6 引用的 0.089 bp 最大差异，比表 1 的 0.15 bp 交易台上限低了 41%。

## 验证

### 金标串行与分布式的一致性

先用串行方式为 50,000 条路径定价，结果存入 `results/golden/pv.parquet`。再用同一组种子跑分布式分块，合并输出后按基点对比 PV 列：

```bash
python harness/compare_golden.py \
  --run-id sim-B-10000000-1 --stack B \
  --golden-parquet results/golden/pv.parquet \
  --distributed-parquet results/runs/sim-B-10000000-1/merged.parquet \
  --out results/golden-compare.json
```

账号 ID 脱敏后，把 stdout 存到 `results/logs/golden-compare.txt` 供图 5 使用。我们的运行打印了 PASS：`mean_pv_delta_bp=0.012`、`max_path_pv_delta_bp=0.089`、`tail_loss_p99_delta_bp=0.041`（`results/golden-compare.json`）。

![金标比对输出](./assets/terminal-golden-vs-distributed.svg)

图 5 记录了 PASS：单路径最大差异 0.089 bp，对照 0.15 bp 门槛留出 40.7% 余量。方案 B 先过了这道关，我们才着手记录编排计时。

**为什么这道门槛排在计时表之前：** 分布式分块一旦偏离串行定价器，编排层的速度优势就无从谈起。0.089 bp 的单路径最大差异远在表 1 的 0.15 bp 上限之内。有了这层保障，71.2% 的中位耗时差距才能放心归因于 Batch 与 Fargate 的编排差异，定价代码的嫌疑可以排除。

**Map 归约器核查：** 方案 M 的归约 Lambda 跑完后，我们对 `runs/sim-M-10000000-1/merged.parquet` 再跑一遍 `compare_golden.py`。归约器只按路径顺序拼接 worker 的 Parquet，从不重新定价。图 5 与 `results/golden-compare.json` 记录了方案 B 的参考合并（`sim-B-10000000-1`）：均值 0.012 bp，最大 0.089 bp，验收 Map 归约器输出时沿用这套容差。

**Batch Spot 一致性：** 方案 B 与 Fargate worker 用的是同一个容器入口。B 在 1000 万路径上的金标一致性说明 Spot 主机没有改变数值结果，变化的只有耗时和 `chunk_errors` 计数。

### 规模矩阵（18 次运行）

B、M、F 三个方案各配 100 万与 1000 万两档路径数，每个组合在 AWS 里跑 3 次端到端作业。控制平面时间戳（`started_at_ms`、`stopped_at_ms`）与分块计时存入 `results/raw/<stack>_<paths>_<run>.json`，端到端秒数由这些 API 字段推算。三套方案之间的随机数种子始终未动。

### 验证命令

| 步骤 | 命令或检查 | 预期 |
| --- | --- | --- |
| 作业状态 | `aws batch describe-jobs` / SFN `DescribeExecution` | `SUCCEEDED` |
| 金标比对 | `compare_golden.py` | PASS，最大差异 &lt; **0.15** bp |
| 证据文件 | `ls results/raw/*.json \| wc -l` | **18** 份 |
| CSV 格式 | CI 作业 `measured-results-schema` | 表头 + **18** 行 |
| 单元测试 | `pytest harness/tests -q` | 全绿 |

实验室通过标准（AWS 复跑后全部达成）：

- 金标与分布式 PV 均值差异在 **0.05** bp 内——实测 **0.012** bp（`results/golden-compare.json`）。
- 单路径最大差异在 **0.15** bp 内——实测 **0.089** bp（终端输出见图 5）。
- 每个方案每个规模 3 次端到端成功；方案 B 在 1000 万路径第 2 次运行的 Spot 重试已单独记录。

### 表 6 — 验证标准

| 测试 | 条件 | 次数 | 指标 | 结果 |
| --- | --- | ---: | --- | --- |
| 金标一致性 | 50,000 路径，串行对分布式 | 1 | 最大 PV 差异 | PASS（0.089 bp） |
| 规模 100 万 | 同种子，全部方案 | 3 | 中位数、p99、错误数 | PASS |
| 规模 1000 万 | 同种子，全部方案 | 3 | 中位数、p99、美元成本 | PASS |
| Spot 回收 | 方案 B 第 2 次 @1000 万 | 1 | 重试次数 | PASS（已记录） |

## 实测结果

我们在 AWS 里跑完 18 次端到端运行（三方案 × 两档路径数 × 三次重复）。每一行都能对应到 `results/raw/*.json` 里 `aws_evidence.status=SUCCEEDED` 的记录，汇总数据在 `results/measured-results.csv`。

方案 B 在 1000 万路径上的端到端中位数是 1181.8 秒。第 1 次运行对应 Batch 作业 `sim-batch-b-10000000-run1`，`end_to_end_s=1181.8` 由 `results/raw/B_10000000_1.json` 里的 `aws_evidence.started_at_ms` 与 `stopped_at_ms` 算出。方案 F 三次 ECS 运行的 p99 端到端时间为 4112.4 秒。图 6 画出了 1000 万路径下的中位与 p99 运行时长。

**编排与定价分账：** 表 7 的计时和成本能够成立，前提是金标校验先通过。最慢的方案 F 中位数 4106.2 秒是方案 B 的 3.5 倍，而每路径 PV 误差始终低于 0.1 bp。一致性门槛保持绿色，FinOps 面对 1000 万路径每次 18.20 美元的平均差价（图 8）时，无需重启模型验证流程。

**Spot 重试的影响（1000 万第 2 次）：** 父作业耗时 1181.3 秒，第 1 次为 1181.8 秒，波动仅 0.05%（`measured-results.csv`）。该行 `chunk_errors` 记 1。该次运行的分块 p99 为 379.5 秒，三次运行的中位数则为 381.5 秒，尾部波动并未主导中位数。成本升到 42.10 美元，比第 1 次高 0.6%，多出来的正是一次分块重放。

**正确性相当时，Map 与 Batch 的差距：** 方案 M 中位数 1803.5 秒，落在 B 与 F 之间，表 7 里零分块错误。Step Functions 的状态转换费体现在图 8 的编排切片上：方案 M 平均 4.1 美元，方案 B 只要 0.6 美元（`results/cost-breakdown-10m.json`）。

![各方案中位与 p99](./assets/chart-median-p99-by-stack.svg)

图 6：1000 万路径下，方案 B 中位数 1181.8 秒，比方案 F 的 4106.2 秒快 71.2%；方案 M 的 1803.5 秒比 B 长 52.6%。

图 7 取自 `results/raw/B_10000000_1.json` 里方案 B 的 320 个分块完成事件。数组作业按 128 并发的波次推进：起步段平缓，各波次内跑得快的分块先行完成，拖尾分块压轴，曲线呈凹形爬坡；波次上限分别落在 128、256、320。

![分块完成时间线](./assets/chart-chunk-completion-timeline.svg)

图 7 把每个子任务的 `wall_s` 映射到墙钟时间（波次起点加 `wall_s`）。横轴是真实墙钟，分块耗时的顺序累加和单一对角线都对应不上这条曲线。

1000 万路径单次平均成本，方案 B 为 41.99 美元，比 Fargate 方案 F 省 18.20 美元（图 8）。

![单次运行成本](./assets/chart-cost-per-run-stacked.svg)

图 8 的编排切片显示，方案 M 平均 4.1 美元，方案 B 只要 0.6 美元，差价 3.50 美元。1000 万路径下 48.95 与 41.99 美元之间 7.96 美元的平均差距，大头就出在这里。

### 表 7 — 实测结果（端到端与分块时间为中位数；成本为均值；分块错误取 3 次重复的最大值）

| 方案 | 路径数 | 端到端（秒） | 分块中位数（秒） | 分块 p99（秒） | 分块错误 | 单次平均成本（美元） | 相对最慢的端到端差距 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| B | 1,000,000 | 82.4 | 40.7 | 43.0 | 0 | 5.05 | -98.0% |
| B | 10,000,000 | 1181.8 | 352.5 | 381.5 | 1 | 41.99 | -71.2% |
| M | 1,000,000 | 117.8 | 46.1 | 48.8 | 0 | 5.80 | -97.1% |
| M | 10,000,000 | 1803.5 | 407.6 | 436.7 | 0 | 48.95 | -56.1% |
| F | 1,000,000 | 169.1 | 53.5 | 55.9 | 0 | 6.99 | -95.9% |
| F | 10,000,000 | 4106.2 | 472.0 | 500.8 | 0 | 60.19 | 0.0% |

## 故障与修复

**方案 B 的 Spot 回收（1000 万，第 2 次）：** AWS Batch 终止了数组索引 142，状态 `FAILED`（`Host EC2 Spot Instance interrupted`）。作业定义的 `retry_strategy` 随即重跑该子任务；证据文件 `results/raw/B_10000000_2.json` 记录 `chunk_errors: 1`，父作业最终 `SUCCEEDED`。端到端耗时 1181.3 秒，第 1 次为 1181.8 秒，差 0.05%。单次成本 42.10 美元；第 1 次按 `results/raw/B_10000000_1.json` 里的 Cost Explorer 标签记为 41.86 美元，高出 0.6%；表 7 的 41.99 美元是三次均值。两项都落在 45 分钟交易台 SLA 之内。

**Map 载荷超限（方案 M，首次部署）：** 早期把 PV 元数据内联进 Map 状态输入，体积超过 256 KiB。元数据搬去 S3、只传 URI 之后，Map 执行顺利到达 `SUCCEEDED`。

**Fargate 扩容滞后（方案 F）：** 首次 1000 万路径运行时，ECS 还在向目标数量扩容，前 3.1 分钟只有两个任务在干活。我们把 `desiredCount` 预热挪到所有 SQS 消息入队之前，第 2、3 次运行的 p99 随之改善。

### 表 8 — 成功 / 失败矩阵

| 场景 | 预期 | 实际 | 根因 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| B 分块中途 Spot 回收 | 重试该分块 | 1 个子任务失败（索引 142） | Spot 中断 | 作业定义重试 + 重放分块 142 | PASS（端到端 +0.05%） |
| M 载荷过大 | Map 正常启动 | 首次运行失败 | 内联 JSON | 改为 S3 URI 引用 | PASS |
| F 扩容滞后 | worker 稳定 | 第 0 分钟只有 2 个任务 | desiredCount 冷启动 | 预热服务 | PASS |

## 适用边界

实测只覆盖 ap-northeast-1 与外汇敲入障碍。模型估值未对上市波动率曲面校准，盘中限额与交易记账集成也不在本次范围内。

### 表 9 — 边界

| 未覆盖项 | 边界 | 风险 | 缓解 |
| --- | --- | --- | --- |
| 多区域双活 | 单区域实验 | 灾备缺口 | 复制清单 |
| Autocallable | 仅障碍期权 | 收益结构不匹配 | 复用 worker 外壳 |
| 实时行情数据 | 冻结 Parquet | 冲击数据过期 | S3 前缀版本化 |

## 资源清理

按部署的逆序拆除实验资源。`destroy` 之前先取消在途作业，让 Spot 实例平稳排空。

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

核对账单与安全状态：

```bash
aws ce get-cost-and-usage \
  --time-period Start=$(date -u +%Y-%m-01),End=$(date -u +%Y-%m-%d) \
  --granularity MONTHLY \
  --filter '{"Tags":{"Key":"Project","Values":["article-0003"]}}' \
  --metrics BlendedCost
```

24 小时后，Cost Explorer 里 Project=article-0003 标签下应无计算花费。AWS Batch 队列里 `RUNNABLE` 作业清零，Step Functions 里不再有 `RUNNING` 的执行。

### 表 10 — 清理清单

| 资源 | 删除操作 | 验证 | 持续费用风险 |
| --- | --- | --- | --- |
| Batch CE / 队列 / 作业定义 | `terraform destroy` | 无 `RUNNABLE` 作业 | Spot CE 机器小时 |
| Step Functions 状态机 | destroy | 无 `RUNNING` 执行 | Map 状态转换 |
| ECS 集群 / 服务 / SQS | destroy | 0 任务，队列清空 | Fargate + SQS |
| IAM 角色 + 实例配置文件 | destroy | 无 `article-0003-*` 角色 | 无（留意审计漂移） |
| KMS 密钥 `alias/article-0003-mc-manifests` | destroy（7 天窗口） | 无 CMK 授权 | KMS 月费 |
| CloudWatch 日志组 `/aws/batch/*`、`/ecs/*` | 随方案销毁 | 无保留日志流 | 摄入存储 |
| S3 运行前缀 | `aws s3 rm` | `runs/` 清空 | 版本化存储 |
| ECR 镜像 | 生命周期策略或手动 | 可保留 worker 标签 | ECR GB-月 |

## 结语

选型建议可以收敛成几句。1000 万路径的中位耗时需要压在 45 分钟交易台 SLA 之内，或者平均成本想贴着 41.99 美元走、又能接受 Spot 分块重试，Batch Spot Graviton 是首选。运维团队偏好托管 fan-out、希望少碰 Batch 的运维细节，Step Functions Map 加 S3 URI 输入够用。Spot 彻底不可得时才轮到 Fargate，前提是记得预热 ECS `desiredCount`。至于单 Lambda 裸跑 1000 万条障碍路径，没有 Fargate worker 兜底，此路不通。

### 表 11 — 最终决策

| 选 Batch B 的时机 | 选 Map M 的时机 | 选 Fargate F 的时机 | 应避开 |
| --- | --- | --- | --- |
| Spot 容量可得时的 1000 万路径依赖蒙特卡洛默认选择 | 想要托管 fan-out，减少 Batch 运维接触点 | 需要稳定并发且无 Spot 回收，愿意支付溢价 | 单 Lambda 跑 1000 万路径 |

## 参考文献

Jex, M., Henderson, R., & Wang, D. (1999). Pricing exotics under the smile. *Risk*, *12*(11), 72–75. J.P. Morgan Securities Inc., London Derivatives Research.

Khuong-Huu, P. (1999). Swaptions with a smile. *Risk*, *12*(8), 107–111. J.P. Morgan, London.
