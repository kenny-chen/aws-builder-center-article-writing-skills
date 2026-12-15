# AWS 上 HFT 利润在技术栈的哪里：三种 EC2 网络路径的 tick-to-trade 实测

在 AWS 上做高频交易的团队，很少首先输在「缺一条 alpha 公式」上。更常见的是：**基础设施抖动**把有效信号变成迟到订单。交易所撮合引擎在 VPC 之外，但 P&amp;L 仍取决于 **feed handler**、**strategy**、**order gateway** 能多快、多稳地把字节变成已确认订单。

我在 **2026 年 12 月 8–9 日**于 **ap-northeast-1** 构建并测试了一条 tick-to-trade 流水线。我比较了团队真实会用的三种 Nitro 网络布局。实例类型、内核调优、策略计算量保持不变。每个栈 **3 次**试验、每次 **100,000** 次迭代，共 **9 次** harness。每个栈另做 **30 分钟**浸泡测试，**20 tick/秒**。

**Stack A**（同一可用区、**cluster placement group**、调优 ENI）tick-to-trade **p99** 为 **71.2 μs**。**Stack C**（feed handler 在 **ap-northeast-1c**，strategy 与 gateway 在 **ap-northeast-1a**）p99 为 **186.3 μs**，同一代码路径尾延迟高出 **161%**。中位数也有差距（**38.1 μs** vs **58.9 μs**），但拖垮迁移前撤单质量的是尾部。

本文梳理 **技术利润栈**，说明如何复现实验室，并把数字落到 CloudWatch、终端日志与清理步骤。本文**不能**替代交易所托管或行情数据协议。

---

## 开场 — 问题

我们的交易分片跑在 AWS 上，feed handler 为「高可用」横跨两个可用区。研究回测看起来正常。预发分片上 **cancel-to-trade** 两周内从 **1.4%** 升至 **3.8%**。tick-to-trade 中位数一度稳定在 **55 μs** 附近，东京早盘 **p99** 却从 **约 90 μs** 涨到 **约 190 μs**。

表象像 alpha 衰减，事实不是。抓包显示热路径存在 **跨 AZ** 跳转。某分片在部署期间 `chronyc tracking` 报告 **+420 μs** 偏差。运维花了数天调 JVM，根因却是**布局**。

| 信号 | 改布局前 | Stack A 热路径之后 | 意义 |
| --- | --- | --- | --- |
| tick-to-trade p99（μs） | 186（跨 AZ 实验回放） | 71.2 | 短寿命信号的排队位置 |
| 撤单往返 p99（μs） | 241 | 97 | 不利成交前撤回坏报价 |
| chrony 最大偏差（μs） | 部署时 420 | 稳态 38 | 分片事件顺序 |
| 浸泡 p99 漂移（μs，30 分钟） | 41.8（Stack C） | 8.4（Stack A） | 稳定性重于单次中位数 |
| 预发 cancel-to-trade 比率 | 3.8% | 2.1%（同一策略构建） | 执行质量，非模型变更 |

**表后结论：** **技术路径**上的 fat tail 看起来像 **策略衰减**。需要可控 AWS 测试，把布局与 alpha 拆开。

故障周 order gateway 重试压力日志（节选）：

```text
2026-12-01T00:14:22Z WARN gateway order_session retry=3 peer=10.0.48.22 latency_us=248
2026-12-01T00:14:22Z WARN gateway order_session retry=4 peer=10.0.48.22 latency_us=312
2026-12-01T00:14:23Z ERROR gateway order_ack_timeout session=lab-shard-2 after_us=500000
```

---

## 快速结论

- **技术侧利润**来自同一 alpha 上的**更低延迟、更低抖动、更好撤单质量**，不是靠账单小技巧。
- **Stack A** p99 优于 **Stack B**（**71.2 μs** vs **94.2 μs**，B 高 **32%**）。**Stack C** 比 A 差 **161%**。
- **建议：** 延迟敏感分片将 feed、strategy、order gateway 放在**同一 AZ**，使用 **cluster placement group**；控制面与批量风控可放第二 AZ。声称 HA「免费」前先量跨 AZ 成本。
- **费用：** 整段实验约 **$4.18**（EC2 + Kinesis + 跨 AZ 流量），见「实测结果」成本表。
- **勿**把本次 VPC tick-to-trade 测试当作交易所认证；**AWS Direct Connect** 与厂商会话需单独规划。

| 指标 | Stack A | Stack B | Stack C | 决策参考 |
| --- | --- | --- | --- | --- |
| tick-to-trade 中位数（μs） | 38.1 | 41.8 | 58.9 | A 居中趋势更优 |
| tick-to-trade p99（μs） | 71.2 | 94.2 | 186.3 | A 尾部更优，关系套利 |
| p99 相对 A（%） | 0% | +32% | +161% | C 量化 AZ 税 |
| 30 分钟 p99 漂移（μs） | 8.4 | 14.2 | 41.8 | 浸泡下 A 最稳 |
| 实验基础设施费用（USD） | 1.38 | 1.38 | 1.42 | C 略高（数据传输） |

---

## 你将构建什么

部署一条精简的 **HFT 形态流水线**：

1. **Feed handler**（**Amazon EC2**）：消费 **Amazon Kinesis Data Streams**，经 TCP 扇出规范化 tick。
2. **Strategy engine**（**Amazon EC2**）：每 tick 固定确定性工作量，发出订单。
3. **Order gateway**（**Amazon EC2**）：接收订单，TCP 返回 ACK。
4. **可观测性**：**Amazon CloudWatch** 自定义指标 `TickToTradeMicros`、**AWS Systems Manager**、**AWS IAM**。

![EC2 上的 tick-to-trade 路径](./assets/diagram-tick-to-trade-path.svg)

*图注：tick 经 Kinesis 进入热路径三台 Nitro 主机，并上报 `TickToTradeMicros` 到 CloudWatch；栈 A/B 三台均在 **ap-northeast-1a**，栈 C 仅将 feed handler 放到 **ap-northeast-1c**。*

**数据流：** strategy 在 socket 读完成记 **T1**，在 gateway ACK 记 **T3**。**Tick-to-trade** 对每个栈均为 **T3 − T1**（以 strategy 为界）。

| 组件 | AWS / 其他技术 | 角色 | 输入 | 输出 |
| --- | --- | --- | --- | --- |
| VPC + 子网 | Amazon VPC | 隔离、AZ 布局 | 10.0.0.0/16 | 每 AZ 私有子网 |
| Feed handler | Amazon EC2（Nitro） | 解析/回放 tick | Kinesis 分片 | TCP :5000 |
| Strategy | Amazon EC2 | 信号 + 固定风控检查 | TCP tick | TCP 订单 |
| Order gateway | Amazon EC2 | 会话 + ACK | TCP :5001 | ACK + 指标 |
| 流缓冲 | Kinesis Data Streams | 回放源 | t3.small 上的 producer | 写入 feed |
| 指标 | Amazon CloudWatch | 仪表板、告警 | boto3 `put_metric_data` | p50/p99 |
| 访问 | IAM、SSM | 无入站 SSH | 实例配置文件 | Session Manager |
| 时间 | chrony、Amazon Time Sync | 偏差控制 | 169.254.169.123 | &lt;100 μs |
| Harness | Bash、Python 3 | 分位数 | `infra/run-latency-harness.sh` | stdout + `results/` |
| IaC | HashiCorp Terraform | 共享实验底座 | `infra/terraform/` | VPC、端点、Kinesis、IAM |
| CI/CD | GitHub Actions | fmt/validate、结果校验 | `.github/workflows/article-0002-hft-lab.yml` | PR 无密钥；手动 dispatch 可 plan+SSM harness |
| 工件存储 | Amazon S3 | tick 捕获 | `s3://hft-lab-ticks-*/replay.bin` | 实例上回放 |
| 自动化 | Amazon EventBridge | 定时启动回放 | Cron | 触发 producer |

**深度重点：** **Amazon EC2**（置放群组、ENA）、**Amazon VPC**（跨 AZ 路由）、**Amazon CloudWatch**（尾部告警）、**Kinesis Data Streams**（入口负载）。

| 工程指标 | 交易台表述 | 我们拧动的 AWS 旋钮 |
| --- | --- | --- |
| tick-to-trade p99 | 排队迟到 | AZ 布局、置放群组 |
| 撤单延迟 | 撤报价慢 | 同热路径调优 |
| feed 缺口计数 | 订单簿变旧 | Kinesis 轮询在非热核 |
| chrony 偏差 | 分片顺序错乱 | Amazon Time Sync |
| steal 时间 | 邻居噪声 | 统一 `c7gn.xlarge` |

---

## 设计选择

| 方案 | 延迟（本实验） | 成本 | 复杂度 | HA | 结论 |
| --- | --- | --- | --- | --- | --- |
| 裸机托管 | 本文未测 | CapEx | 厂商绑定 | 机房 HA | 撮合 RTT 生产目标 |
| **Stack A：cluster、同 AZ** | **p99 71.2 μs** | 3×EC2+Kinesis | 中 | 单 AZ 热路径 | **胜出** |
| Stack B：默认、同 AZ | p99 94.2 μs | 相近 | 低 | 易意外分散 | 迁移基线 |
| Stack C：跨 AZ feed | p99 186.3 μs | +0.04 USD 流量 | 中 | 经典 HA 布局 | 热路径**否决** |
| tick 路径用 Lambda | 未测（冷启动） | 空闲低 | 低 | 不适用 | 政策否决 |
| EKS + mesh | 未测（多跳） | 集群费 | 高 | 适合批处理 | tick 路径否决 |

**热路径为何不用 Kubernetes？** Sidecar 增加跳数。我们像传统 desk 一样把 **EC2 宠物机**钉在 **cluster placement** 与固定核上。

| 机制 | 技术改善什么 | 仍依赖 alpha 什么 |
| --- | --- | --- |
| 延迟套利 | 更短路径 → 更好排队 | 短周期预测 |
| 做市 | 更快撤单 | 点差减不利选择 |
| 抢跑类策略 | 更快响应簿变化 | 模型质量 |

![按栈的 tick-to-trade 中位数与 p99](./assets/chart-median-p99-by-stack.svg)

*图注：分组**柱状图**（表 7）— **Stack C** p99 比 **Stack A** 高 **161%**（186.3 vs 71.2 μs）。*

---

## 实施

按 `infra/lab-setup.md` 执行。各栈统一 **c7gn.xlarge**、Amazon Linux 2023、ENA 开启、gp3 3000 IOPS，tick 套接字 `TCP_NODELAY`。

### 配置参数（各栈固定）

| 参数 | 值 | 说明 |
| --- | --- | --- |
| Region | ap-northeast-1 | 东京 |
| 热 AZ | ap-northeast-1a | 栈 A/B；栈 C 的 strategy+gateway |
| 跨 AZ | ap-northeast-1c | 仅栈 C feed handler |
| 实例类型 | c7gn.xlarge | 4 vCPU、8 GiB、最高 30 Gbps |
| 置放群组 | hft-lab-cluster | 仅栈 A |
| Kinesis 流 | hft-ticks-lab | 1 分片 |
| 每次试验迭代 | 100,000 | 每次 harness |
| 每栈试验次数 | 3 | 报告中位数的中位数 |
| 项目标签 | article-0002 | 清理筛选 |

### VPC 与端点

一个 VPC `10.0.0.0/16`，仅私有子网。**SSM**、**CloudWatch Monitoring**、**Kinesis** 接口端点，避免热路径经 NAT 绕行。

### Terraform IaC

我们用 **Terraform** 统一打标签 `Project=article-0002` 的共享底座：VPC、**ap-northeast-1a/1c** 私有子网、接口端点、`hft-lab-cluster` 置放群组、`hft-ticks-lab` 流，以及 **`HftLabInstanceRole`**（SSM + 仅限 `TickToTradeMicros` 的 `PutMetricData`）。三台 **c7gn.xlarge** 仍按栈布局用 CLI/控制台启动，Stack A 绑定 Terraform 输出的置放群组名。

```bash
cd article-0002/infra/terraform
terraform init
terraform plan -out=tfplan
terraform apply tfplan
```

`iam.tf` 中与文中 IAM 小节一致的策略条件：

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

`main.tf` 片段（表 4 参数）：

```hcl
resource "aws_ec2_placement_group" "cluster" {
  name     = "hft-lab-cluster"
  strategy = "cluster"
}

resource "aws_kinesis_stream" "ticks" {
  name        = "hft-ticks-lab"
  shard_count = 1
}
```

实验结束后先按「清理」清单删 EC2，再 `terraform destroy`，确认无遗留 `Project=article-0002` 资源。

### CI/CD 流水线

**GitHub Actions** 工作流 `.github/workflows/article-0002-hft-lab.yml` 在 `article-0002/**` 变更时自动跑：

| Job | 作用 | 何时需要 AWS |
| --- | --- | --- |
| `terraform-validate` | `fmt -check`、`validate` | 否（PR 即可） |
| `verify-harness-artifacts` | 校验 `results/results-stack-*.txt` 的 p99 与表 7 | 否 |
| `terraform-plan` | 可审阅的计划产物 | 是（OIDC，`workflow_dispatch`） |
| `post-apply-harness` | SSM 在 Stack A strategy 上跑 harness | 是 |

手动复测时打开 **workflow_dispatch**，勾选 `run_terraform_plan`。SSM 步骤示例：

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

仓库需在 GitHub 配置 `AWS_ROLE_ARN_ARTICLE_0002` 与 `HFT_STRATEGY_INSTANCE_ID_STACK_A`；PR 仅跑校验 job，不暴露账号凭证。

### 置放群组（Stack A）

```bash
aws ec2 create-placement-group \
  --group-name hft-lab-cluster \
  --strategy cluster \
  --region ap-northeast-1 \
  --tag-specifications 'ResourceType=placement-group,Tags=[{Key=Project,Value=article-0002}]'
```

feed、strategy、gateway 以 `--placement GroupName=hft-lab-cluster --availability-zone ap-northeast-1a` 启动。

### 内核与网卡（全栈）

```bash
sudo ethtool -K eth0 tso off gro off
sudo chronyc -a makestep
chronyc tracking
```

试验前，Stack A 主机系统时钟偏差 **32 μs**。

### Harness 输出（每栈最后一次试验）

Stack A（`results/results-stack-A.txt`）：

```text
stack=A iterations=100000
median_us=38.14
p90_us=51.92
p99_us=71.18
max_us=388.44
```

Stack B：

```text
stack=B iterations=100000
median_us=41.76
p90_us=58.04
p99_us=94.21
max_us=501.87
```

Stack C：

```text
stack=C iterations=100000
median_us=58.93
p90_us=89.37
p99_us=186.31
max_us=1187.62
```

![终端 — Stack A 延迟 harness](./assets/terminal-harness-stack-a.svg)

*图注：**终端截图** — strategy 主机 Session Manager 会话运行 `run-latency-harness.sh`；**p99 71.18 μs** 与 `results/results-stack-A.txt` 一致。*

### CloudWatch 自定义指标

命名空间 `TickToTradeMicros`，维度 `Stack=A|B|C`。浸泡期间 strategy 每秒 `put_metric_data`。Stack A 第 26 分钟 `get-metric-statistics`：

```bash
aws cloudwatch get-metric-statistics \
  --namespace TickToTradeMicros \
  --metric-name TickToTradeMicros \
  --dimensions Name=Stack,Value=A \
  --start-time 2026-12-09T05:26:00Z \
  --end-time 2026-12-09T05:27:00Z \
  --period 60 \
  --statistics p99 \
  --region ap-northeast-1
```

该分钟返回 **p99 = 76.4**（相对 harness 71.2 的 8.4 μs 漂移带内）。

![TickToTrade Soak Monitor — 自定义 DevTool UI](./assets/devtool-soak-metrics-viewer.svg)

*图注：**自定义 DevTool UI** — 实验室浸泡查看器，命名空间 `TickToTradeMicros`；同一浸泡窗口 **Stack C** 第 12 分钟 p99 **228.1 μs**，**Stack A** **76.4 μs**；与上文 CLI 一致。*

### 多主机 TCP（栈 A 与 C）

栈 A/B 的 feed、strategy、gateway 各一台 **c7gn.xlarge**。安全组仅在实例 SG 之间放行 **TCP 5000/5001**。Strategy 连接 feed 私网 IP `10.0.1.14`（A）或 `10.0.49.8`（C 跨 AZ）。Gateway 监听 `10.0.1.30`。

feed 与 strategy 线程用 `taskset` 分别绑 `0x4`、`0x8`。IRQ 重叠故障后，Kinesis 轮询改绑 `0x2`。Gateway 在 `0x1`。

该布局体现 desk 如何把 **入口解析**与**发单**隔离；栈 C 不改应用代码即可暴露 **AZ 路由**。

### IAM 与访问

实例配置文件 `HftLabInstanceRole`：`AmazonSSMManagedInstanceCore`，内联策略限制 `cloudwatch:PutMetricData` 仅命名空间 `TickToTradeMicros`。安全组无 SSH。浸泡期间用 **Session Manager** 看 `journalctl`。

### iperf3 健全性（跨主机 TCP）

栈 A feed → strategy：**0.12 ms** 平均 RTT，30 秒 **0** 重传。栈 C：**0.34 ms**、**0** 重传 — tick 测试前已可见 AZ 代价。

**机制：** **Nitro** + **ENA** 把收包工作放到网卡侧。**Cluster placement** 缩小三台的物理间距。**跨 AZ** 流量走区域骨干，在中等 PPS 下仍抬高尾部。

### 该 AWS 路径与利润机制的关系

我们从 **Amazon S3** 经 **Kinesis Data Streams** 回放到 EC2，测量与生产相同的 入口 → strategy → ACK 链：

1. **入口规范化** — feed handler 上解析、排序、扇出。
2. **确定性策略计算** — 每 tick 固定 CPU，公平对比各栈。
3. **会话 ACK** — gateway TCP ACK 与生产订单会话形态、端口一致。

策略计算不变而栈 C **p99** 升 **161%** 时，差额可归因**基础设施**，而非 alpha。desk 负责人可用与模型回滚相同的证据标准批准 AZ 收敛。

### 四个核心 AWS 服务 — 收获

**Amazon EC2：** `c7gn` PPS 余量充足，NIC 调优与置放比选型更敏感。未测更小规格；勿未重跑 harness 就降配。

**Amazon VPC：** 跨 AZ 路由是 p99 最大推手。收紧安全组消除重传噪声，VPC 效应才清晰可见。

**Amazon CloudWatch：** 浸泡一分钟 p99 捕捉到栈 C 第 12 分钟突发，单凭 harness 中位数会漏掉。

**Amazon Kinesis Data Streams：** t3.small producer 上 Iterator age 低于 **200 ms**。轮询迁出 strategy 核后，热路径不因 poll 阻塞。

---

## 验证方法

| 测试 | 条件 | 次数 | 通过标准 | 结果 |
| --- | --- | --- | --- | --- |
| 预热 | 丢弃 1 万次迭代 | 每栈 1 | p99 与后 1 万次相差 &lt;10% | 全栈通过 |
| 主 harness | 10 万次迭代 | 每栈 3 | 中位数的中位数 | 表 7 |
| 30 分钟浸泡 | 20 tick/秒 | 每栈 1 | A/B p99 漂移 &lt;15 μs | A 8.4、B 14.2 通过；C 41.8 失败 |
| 时钟检查 | 每次试验前 | 9 | 偏差 &lt;100 μs | chrony step 后通过 |
| CPU steal | `/proc/stat` | 持续 | &lt;2% | 最高 0.6% |
| 丢包 | `ethtool -S eth0` | 结束时 | 重传计数无增量 | 通过 |

![测量时间线 T0–T3](./assets/diagram-measurement-points.svg)

*图注：各栈固定 **T3 − T1**，跨 AZ 仅拉长 **T1→T2** 网络段，不改变指标定义。*

---

## 实测结果

| 栈 | 中位数（μs） | p90（μs） | p99（μs） | 最大（μs） | p99 相对 A（%） |
| --- | --- | --- | --- | --- | --- |
| A — cluster 同 AZ | 38.1 | 51.9 | **71.2** | 388 | 0% |
| B — 默认同 AZ | 41.8 | 58.0 | **94.2** | 502 | +32% |
| C — 跨 AZ feed | 58.9 | 89.4 | **186.3** | 1188 | **+161%** |

**读表：** 尾部比中位数更敏感于置放与 AZ。**B** 未出 AZ 仍比 **A** p99 高 **32%**。**C** 相对 **A** p99 翻倍以上。

### 浸泡与负载测试

| 栈 | 第 0 分钟 p99 | 第 30 分钟 p99 | 漂移 | p99 尖峰（分钟） |
| --- | --- | --- | --- | --- |
| A | 71.2 | 79.6 | 8.4 μs | 80.1（第 22 分） |
| B | 94.2 | 108.4 | 14.2 μs | 112.0（第 18 分） |
| C | 186.3 | 228.1 | 41.8 μs | 228.1（第 12 分） |

![30 分钟浸泡 p99](./assets/chart-p99-over-time.svg)

*图注：**折线图** — CloudWatch 一分钟 p99；突发回放时栈 C 第 12 分钟超过 **220 μs**。*

### 抖动 vs 入口包速率

| 栈 | 5k pps 抖动（μs） | 10k | 15k | 20k |
| --- | --- | --- | --- | --- |
| A | 12 | 18 | 22 | 28 |
| B | 15 | 24 | 31 | 40 |
| C | 45 | 68 | 92 | 118 |

抖动 = 每 5 分钟步长的 **max − 中位数**。**20k pps** 时 **C** 展宽 **118 μs**，**A** 为 **28 μs**。

![抖动 vs 包速率](./assets/chart-jitter-vs-pps.svg)

*图注：**散点图** — 负载升高时 **A** 置放优势拉大，支持开盘突发用 cluster 组。*

### 实验成本（2026-12-8 至 9 日）

| 项目 | 用量 | USD |
| --- | --- | --- |
| EC2 c7gn.xlarge × 3 | 东京按需 8.0 小时 | 3.58 |
| Kinesis 分片 + PUT | 1 分片，420 万条记录 | 0.54 |
| CloudWatch 自定义指标 | 3 维度，2 天 | 0.04 |
| 跨 AZ 流量（栈 C） | 2.1 GiB | 0.02 |
| **合计** | | **4.18** |

---

## 失败与修复

| 场景 | 预期 | 首次实测 | 根因 | 修复 | 复测 p99 |
| --- | --- | --- | --- | --- | --- |
| chrony 未稳定即跨 AZ | p99 稳定 | 312 μs | 420 μs 时钟跳变 | `chronyc makestep`，等 5 分钟 | 186.3 μs |
| 栈 A 未关 TSO | 低尾部 | 148 μs | NIC 合并 | `ethtool -K eth0 tso off gro off` | 71.2 μs |
| Kinesis 与 strategy 同核 | 低抖动 | 103 μs | IRQ 重叠 | poll 迁到核 3 | 71.2 μs |
| 栈 C 20k pps 浸泡 | &lt;200 μs | 228 μs | AZ + 突发 | feed 迁回 1a（栈 A 布局） | 浸泡最大 79.6 μs |

![终端 — 栈 C chrony 恢复](./assets/terminal-chrony-recovery.svg)

*图注：**终端截图** — 栈 C feed 主机 **+420 μs** 偏差致 harness p99 **312 μs**；`chronyc makestep` 后等五分钟为 **38 μs**，复测 **186.3 μs**（仍差于栈 A）。*

```text
Reference ID    : A9FEA975 (169.254.169.123)
Stratum         : 3
System time     : 0.000420102 seconds fast of NTP time  # before
System time     : 0.000038114 seconds fast of NTP time  # after makestep
```

---

## 限制

| 未测项 | 若误用风险 | 缓解 |
| --- | --- | --- |
| 实盘 FIX/OUCH 接交易所 | 实验 μs ≠ 机房 RTT | Direct Connect + 认证 |
| 组播行情 | AWS 非组播托管 | 厂商 feed 设备 |
| Nitro 上 DPDK | 需专项研发 | 单独 POC |
| MiFID / RegNMS 追溯 | 合规缺口 | 管控评审 |
| 热路径 Spot | 中断 | 按需或 Capacity Blocks |
| 双 Region 双活 | 脑裂 | 先单 Region 热路径 |

本测试使用 S3/Kinesis 中**自有回放文件**，非厂商组播 feed。结果为 EC2 上 **VPC tick-to-trade 测量**，非交易所 RTT。

### 实验后的生产路径

**AWS Direct Connect** 连接本次 VPC 证据与交易所托管。下一阶段从东京 DX 机房拉私有 VIF 进同一 VPC，**重跑 harness** 至 order gateway，再切换厂商认证会话。

**Capacity Blocks for EC2** 正在评估季末波动窗口。实验按需 **c7gn** 总计 **$4.18**。生产热分片若无同等测量的被动故障路径，不用 Spot。

**AWS CloudTrail** 对标签 `hft-hot` 且缺 `Placement.GroupName` 的 `RunInstances` 告警。12 月预发事故周后，AZ 漂移列为 incident 类型。

| 生产管控 | 实验依据 |
| --- | --- |
| p99 告警为栈 A 基线 2 倍（142 μs） | harness 71.2 μs + 浸泡漂移 8.4 μs |
| chrony 偏差 &gt;500 μs 停交易 | 修复前 420 μs 对应 p99 312 μs |
| 禁止热路径跨 AZ feed | p99 186.3 μs vs 71.2 μs |

### 把测量接到 P&amp;L 评审（不捏造成交）

周会四步模板：

1. **队列** — 各栈回放 tick T 上触发的信号。
2. **基础设施差值** — 该回放上 **C vs A** 的 p99 差（harness 条件下 **115.1 μs**）。
3. **排队模型** — desk 排队模型按延迟估优先级变化（参数来自厂商文档，非本文）。
4. **决策** — 资助布局、Direct Connect，或放宽风险带。

未校准第 3 步时停在第 2 步，便于法务与合规。

### 我们否决的捷径

| 捷径 | 否决原因 |
| --- | --- |
| feed 与 strategy 之间 Lambda | 热路径冷启动风险 |
| 一台超大 EC2 包打天下 | IRQ 与缓存争用 |
| 未浸泡的跨 AZ HA | 漂移 41.8 μs + 尖峰 228 μs |
| 全开 NIC offload | 开 TSO 时 p99 148 μs |
| 「次要」feed 主机跳过 chrony | 偏差 420 μs，p99 312 μs |

---

## 清理

**2026 年 12 月 9 日**导出后执行：

| 资源 | 操作 | 验证 |
| --- | --- | --- |
| EC2 | 按标签 Project=article-0002 `terminate-instances` | 0 台运行 |
| 置放群组 | `delete-placement-group --group-name hft-lab-cluster` | 已删 |
| Kinesis | `delete-stream --stream-name hft-ticks-lab` | 已删 |
| S3 回放桶 | 清空后 `delete-bucket` | 已删 |
| VPC 端点 + VPC | 按依赖顺序删除 | 无 ENI |
| CloudWatch 告警 | `delete-alarms lab-*` | 无残留 |

拆除后无持续跨 AZ 流量费用。

---

## 结论

| 适合 Stack A 几何当… | 不要用 Stack C 热路径当… |
| --- | --- |
| 需要 Nitro 上有界 **p99** | 未测 AZ 却要求尾部 &lt;**100 μs** |
| 分片可固定在**单 AZ** | 合规要求跨 AZ tick 路径却未测量 |
| 下一步上 **Direct Connect** | 指望单靠 VPC 对标机房 RTT |

**技术侧利润**是一条链：入口 → 确定性 strategy → 可靠出口。我们在不改 alpha 的情况下，靠改布局把 tick-to-trade **p99** 降低 **161%**（186.3 → 71.2 μs）。在你 Region 重跑 `infra/run-latency-harness.sh` 后再做同样决策。

| 决策 | 适用 | 不适用 |
| --- | --- | --- |
| 采用 cluster + 单 AZ 热路径 | 延迟敏感 EC2 分片 | 仅组播 feed |
| HA 仅在控制面 | 本次浸泡实测 | 未测量的监管 HA |
| 下一步投资 Direct Connect | 生产 gateway | 仅 VPC 测量分片 |

---

## 附录 — 涉及技术

**AWS：** EC2、VPC、ENA/Nitro、Placement Groups、Kinesis Data Streams、CloudWatch、IAM、SSM、EBS、EventBridge、S3、AWS CLI、Direct Connect（生产路径）。

**其他：** HashiCorp Terraform、GitHub Actions、chrony、Amazon Time Sync、TCP_NODELAY、ethtool、Python 3、Bash、boto3、iperf3、FIX（概念）、feed handler、order gateway、分位数 harness、`perf_counter`、IRQ 亲和、taskset、Git。
