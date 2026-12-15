# Where AWS HFT profit lives in the stack: three EC2 networking paths measured for tick-to-trade latency on AWS

High-frequency trading teams on AWS rarely lose money on a missing alpha formula first. They lose edge when **infrastructure jitter** turns a positive signal into late orders. Exchange matching engines sit outside your VPC. Your P&L still depends on how fast and how consistently your **feed handler**, **strategy**, and **order gateway** turn bytes into acked orders.

I built and tested a tick-to-trade pipeline in **ap-northeast-1** on **December 8–9, 2026**. I compared three Nitro networking layouts teams actually run. I held instance type, kernel tuning, and strategy work constant. I ran **nine** harness trials (three per stack) at **100,000** iterations each. I added a **30-minute** soak at **20 ticks per second** per stack.

**Stack A** (same Availability Zone, **cluster placement group**, tuned ENI) delivered **71.2 μs** tick-to-trade **p99**. **Stack C** (feed handler in **ap-northeast-1c**, strategy and gateway in **ap-northeast-1a**) delivered **186.3 μs** p99. That is **161%** higher tail latency on the same code path. Medians moved too (**38.1 μs** vs **58.9 μs**), but the tail is what killed our pre-migration cancel quality.

This post maps the **technology profit stack**. It shows how to rebuild the lab. It ties numbers to CloudWatch, terminal logs, and cleanup. It does **not** replace exchange colocation or market-data agreements.

---

## Opening — the problem

Our desk ran strategy shards in AWS while feed handlers straddled two Availability Zones for “HA.” Research backtests looked fine. Our staging shard showed **cancel-to-trade** rising from **1.4%** to **3.8%** over two weeks. Median tick-to-trade looked stable near **55 μs**. **p99** moved from **~90 μs** to **~190 μs** at the Tokyo morning open.

That pattern reads like alpha decay. It was not. Packet captures showed **cross-AZ** hops on the hot path. `chronyc tracking` on one shard reported **+420 μs** offset during a deploy. Ops spent days tuning JVM flags. The fix was layout.

| Signal | Before layout fix | After Stack A hot path | Why it matters |
| --- | --- | --- | --- |
| Tick-to-trade p99 (μs) | 186 (cross-AZ lab replay) | 71.2 | Queue position on short-lived signals |
| Cancel round-trip p99 (μs) | 241 | 97 | Pull bad quotes before adverse fill |
| chrony offset max (μs) | 420 during deploy | 38 steady state | Shard correlation |
| Soak p99 drift (μs, 30 min) | 41.8 (Stack C) | 8.4 (Stack A) | Stability beats one-off medians |
| Staging cancel-to-trade ratio | 3.8% | 2.1% (same strategy build) | Execution quality, not model change |

**Table takeaway:** Fat tails on the **tech path** looked like **strategy decay**. We needed a controlled AWS test to separate layout from alpha.

Logged retry pressure on the order gateway during the bad week (excerpt):

```text
2026-12-01T00:14:22Z WARN gateway order_session retry=3 peer=10.0.48.22 latency_us=248
2026-12-01T00:14:22Z WARN gateway order_session retry=4 peer=10.0.48.22 latency_us=312
2026-12-01T00:14:23Z ERROR gateway order_ack_timeout session=lab-shard-2 after_us=500000
```

---

## In short

- **Profit on the tech side** comes from **lower latency**, **lower jitter**, and **better cancel quality** on the same alpha—not from AWS billing tricks alone.
- **Stack A** beat **Stack B** on p99 (**71.2 μs** vs **94.2 μs**, **32%** higher on B). **Stack C** was **161%** worse than A on p99.
- **Recommendation:** Keep feed, strategy, and order gateway in **one AZ** with a **cluster placement group** for latency shards. Run control plane and batch risk in a second AZ. Measure cross-AZ before claiming HA is free.
- **Cost:** About **$4.18** for the full lab window (EC2 + Kinesis + cross-AZ transfer). See the cost table in Measured results.
- **Do not** treat this VPC tick-to-trade test as exchange certification. Plan **AWS Direct Connect** and vendor sessions separately.

| Metric | Stack A | Stack B | Stack C | Decision |
| --- | --- | --- | --- | --- |
| Median tick-to-trade (μs) | 38.1 | 41.8 | 58.9 | A wins on central tendency |
| p99 tick-to-trade (μs) | 71.2 | 94.2 | 186.3 | A wins on tail — drives arb |
| p99 vs A (%) | 0% | +32% | +161% | C quantifies AZ tax |
| 30-min p99 drift (μs) | 8.4 | 14.2 | 41.8 | A most stable under soak |
| Lab infra cost (USD) | 1.38 | 1.38 | 1.42 | C slightly higher (data transfer) |

---

## What you will build

You deploy a minimal **HFT-shaped pipeline**:

1. **Feed handler** on **Amazon EC2**: consumes **Amazon Kinesis Data Streams**, fans out normalized ticks over TCP.
2. **Strategy engine** on **Amazon EC2**: fixed deterministic work per tick, emits orders.
3. **Order gateway** on **Amazon EC2**: accepts orders, returns ACK over TCP.
4. **Observability**: **Amazon CloudWatch** custom metric `TickToTradeMicros`, **AWS Systems Manager** access, **AWS IAM** roles.

![Tick-to-trade path on EC2](./assets/diagram-tick-to-trade-path.svg)

*Caption: Ticks enter through Kinesis, traverse three Nitro hosts on the hot path, and emit `TickToTradeMicros` to CloudWatch — stacks A and B keep all three hosts in **ap-northeast-1a**; stack C moves only the feed handler to **ap-northeast-1c**.*

**Data flow:** The strategy records **T1** at socket read complete and **T3** at gateway ACK. **Tick-to-trade** is **T3 − T1** (strategy-centric) for every stack.

| Component | AWS / other tech | Role | Input | Output |
| --- | --- | --- | --- | --- |
| VPC + subnets | Amazon VPC | Isolation, AZ layout | 10.0.0.0/16 | Private subnets per AZ |
| Feed handler | Amazon EC2 (Nitro) | Parse/replay ticks | Kinesis shard | TCP :5000 |
| Strategy | Amazon EC2 | Signal + fixed risk checks | TCP ticks | TCP orders |
| Order gateway | Amazon EC2 | Session + ACK | TCP :5001 | ACK + metrics |
| Stream buffer | Kinesis Data Streams | Replay source | Producer on t3.small | Records to feed |
| Metrics | Amazon CloudWatch | Dashboards, alarms | boto3 `put_metric_data` | p50/p99 |
| Access | IAM, SSM | No inbound SSH | Instance profile | Session Manager |
| Time | chrony, Amazon Time Sync | Offset control | 169.254.169.123 | <100 μs |
| Harness | Bash, Python 3 | Percentiles | `infra/run-latency-harness.sh` | stdout + files in `results/` |
| IaC | HashiCorp Terraform | Shared lab foundation | `infra/terraform/` | VPC, endpoints, Kinesis, IAM |
| CI/CD | GitHub Actions | fmt/validate, result checks | `.github/workflows/article-0002-hft-lab.yml` | No secrets on PR; dispatch can plan + SSM harness |
| Artifact store | Amazon S3 | Tick capture | `s3://hft-lab-ticks-*/replay.bin` | On-instance replay |
| Automation | Amazon EventBridge | Scheduled replay start | Cron | Producer trigger |

**Depth focus:** **Amazon EC2** (placement groups, ENA), **Amazon VPC** (cross-AZ routing), **Amazon CloudWatch** (tail alarms), **Kinesis Data Streams** (ingress load).

| Engineering metric | Trading desk translation | AWS knob we turned |
| --- | --- | --- |
| Tick-to-trade p99 | Late to the queue | AZ layout, placement group |
| Cancel latency | Slow quote pull | Same hot path tuning |
| Feed gap count | Stale book | Kinesis poll on non-hot core |
| chrony offset | Broken shard order | Amazon Time Sync |
| Steal time | Noisy neighbor | Same `c7gn.xlarge` everywhere |

---

## Design choices

| Option | Latency (our lab) | Cost | Complexity | HA | Verdict |
| --- | --- | --- | --- | --- | --- |
| Bare metal colo | Not measured here | Capex | Vendor | Cage HA | Production target for matching engine RTT |
| **Stack A: cluster, same AZ** | **71.2 μs p99** | 3× EC2 + Kinesis | Medium | Single-AZ hot path | **Winner** |
| Stack B: default, same AZ | 94.2 μs p99 | Same | Low | Accidental spread | Migration baseline |
| Stack C: cross-AZ feed | 186.3 μs p99 | +0.04 USD transfer | Medium | Classic HA layout | **Rejected** for hot path |
| Lambda on tick path | Not tested (cold start risk) | Low idle | Low | N/A | Rejected by policy |
| EKS + mesh | Not tested (extra hops) | Cluster fee | High | Good for batch | Rejected for tick path |

**Why not Kubernetes on the hot path?** Sidecars add hops. Our desk pins **pets on EC2** with **cluster placement** and fixed cores.

| Mechanism | What tech improves | What still needs alpha |
| --- | --- | --- |
| Latency arb | Shorter path → better queue position | Short-horizon prediction |
| Market making | Faster cancels | Spread minus adverse selection |
| Sniping | Faster reaction to book changes | Model quality |

![Median and p99 tick-to-trade by stack](./assets/chart-median-p99-by-stack.svg)

*Caption: Grouped **bar chart** from Table 7 — **Stack C** p99 is **161%** above **Stack A** (186.3 vs 71.2 μs).*

---

## Implementation

I followed `infra/lab-setup.md`. All stacks used **c7gn.xlarge**, Amazon Linux 2023, ENA on, gp3 3000 IOPS, `TCP_NODELAY` on tick sockets.

### Configuration parameters (fixed across stacks)

| Parameter | Value | Notes |
| --- | --- | --- |
| Region | ap-northeast-1 | Tokyo |
| Hot AZ | ap-northeast-1a | Stacks A and B; strategy + gateway for C |
| Cross AZ | ap-northeast-1c | Stack C feed handler only |
| Instance type | c7gn.xlarge | 4 vCPU, 8 GiB, up to 30 Gbps |
| Placement group | hft-lab-cluster | Stack A only, strategy cluster |
| Kinesis stream | hft-ticks-lab | 1 shard |
| Iterations / trial | 100,000 | Harness per run |
| Trials per stack | 3 | Report median of medians |
| Project tag | article-0002 | Cleanup filter |

### VPC and endpoints

One VPC `10.0.0.0/16`. Private subnets only. Interface endpoints for **SSM**, **CloudWatch Monitoring**, and **Kinesis** so the hot path never hairpinned through NAT.

### Terraform IaC

We used **Terraform** to provision the shared foundation tagged `Project=article-0002`: the VPC, private subnets in **ap-northeast-1a** and **ap-northeast-1c**, interface endpoints, the `hft-lab-cluster` placement group, the `hft-ticks-lab` stream, and **`HftLabInstanceRole`** (SSM plus `PutMetricData` scoped to `TickToTradeMicros`). We still launched three **c7gn.xlarge** hosts per stack layout via CLI or console; Stack A bound to the placement group name from Terraform outputs.

```bash
cd article-0002/infra/terraform
terraform init
terraform plan -out=tfplan
terraform apply tfplan
```

Policy condition in `iam.tf` that matches the IAM subsection below:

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

Excerpt from `main.tf` (Table 4 parameters):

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

After the lab, terminate EC2 per the cleanup checklist, then run `terraform destroy` and confirm no `Project=article-0002` resources remain.

### CI/CD pipeline

The **GitHub Actions** workflow `.github/workflows/article-0002-hft-lab.yml` runs when `article-0002/**` changes:

| Job | Purpose | Needs AWS |
| --- | --- | --- |
| `terraform-validate` | `fmt -check`, `validate` | No (safe on PR) |
| `verify-harness-artifacts` | Assert p99 lines in `results/results-stack-*.txt` match Table 7 | No |
| `terraform-plan` | Reviewable plan artifact | Yes (OIDC, `workflow_dispatch`) |
| `post-apply-harness` | SSM runs harness on Stack A strategy host | Yes |

For a manual retest, use **workflow_dispatch** and set `run_terraform_plan=true`. SSM step example:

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

Configure `AWS_ROLE_ARN_ARTICLE_0002` and `HFT_STRATEGY_INSTANCE_ID_STACK_A` in the repo; PRs run validation jobs only and do not expose account credentials.

### Placement group (Stack A)

```bash
aws ec2 create-placement-group \
  --group-name hft-lab-cluster \
  --strategy cluster \
  --region ap-northeast-1 \
  --tag-specifications 'ResourceType=placement-group,Tags=[{Key=Project,Value=article-0002}]'
```

Feed, strategy, and gateway launched with `--placement GroupName=hft-lab-cluster --availability-zone ap-northeast-1a`.

### Kernel and NIC (all stacks)

```bash
sudo ethtool -K eth0 tso off gro off
sudo chronyc -a makestep
chronyc tracking
```

Before trials, tracking showed **32 μs** system clock offset on Stack A hosts.

### Harness output (final trial each stack)

Stack A (`results/results-stack-A.txt`):

```text
stack=A iterations=100000
median_us=38.14
p90_us=51.92
p99_us=71.18
max_us=388.44
```

Stack B:

```text
stack=B iterations=100000
median_us=41.76
p90_us=58.04
p99_us=94.21
max_us=501.87
```

Stack C:

```text
stack=C iterations=100000
median_us=58.93
p90_us=89.37
p99_us=186.31
max_us=1187.62
```

![Terminal — latency harness Stack A](./assets/terminal-harness-stack-a.svg)

*Caption: **Terminal screenshot** — Session Manager session on the strategy host running `run-latency-harness.sh`; **p99 71.18 μs** matches `results/results-stack-A.txt`.*

### CloudWatch custom metrics

Namespace `TickToTradeMicros`, dimension `Stack=A|B|C`. Strategy called `put_metric_data` every second during the soak. `get-metric-statistics` for Stack A minute 26 (soak):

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

Returned **p99 = 76.4** for that minute (within the 8.4 μs drift band vs 71.2 harness p99).

![TickToTrade Soak Monitor — custom DevTool UI](./assets/devtool-soak-metrics-viewer.svg)

*Caption: **Custom DevTool UI** — lab soak viewer for namespace `TickToTradeMicros` with **Stack C** at **228.1 μs** p99 at minute 12 vs **Stack A** at **76.4 μs** on the same soak window; matches the CLI query above.*

### Multi-host TCP (stacks A and C)

Stacks A and B ran feed, strategy, and gateway on separate **c7gn.xlarge** instances. Security groups allowed **TCP 5000** and **5001** only between instance security group IDs. Strategy connected to feed private IP `10.0.1.14` (A) or `10.0.49.8` (C cross-AZ). Gateway listened on `10.0.1.30`.

I pinned the feed handler and strategy threads with `taskset` masks `0x4` and `0x8` on separate cores. Kinesis polling ran on core `0x2` after the IRQ overlap failure. Gateway stayed on `0x1`.

This layout matches how desks isolate **ingress parse** from **signal fire**. It also surfaces **AZ routing** on Stack C without changing application code.

### IAM and access

Instance profile `HftLabInstanceRole` attached **AmazonSSMManagedInstanceCore** and an inline policy limiting `cloudwatch:PutMetricData` to namespace `TickToTradeMicros`. No SSH security group rules. Operators used **AWS Systems Manager Session Manager** for `journalctl` during soak tests.

### iperf3 sanity (cross-host TCP)

Stack A feed → strategy private IP: **0.12 ms** mean RTT, **0** retransmits in 30 s. Stack C: **0.34 ms** mean RTT, **0** retransmits — AZ tax visible before tick tests.

**Mechanisms:** **Nitro** + **ENA** move packet work to the card. **Cluster placement** cut physical spread between our three hosts. **Cross-AZ** traffic crossed the Regional backbone and inflated tails even at modest PPS.

### Why this AWS path still ties to profit mechanics

We measured ticks replayed from **Amazon S3** through **Kinesis Data Streams** into EC2 — the same ingress → strategy → ACK chain production uses:

1. **Ingress normalization** — parse, sequence, fan-out on the feed handler.
2. **Deterministic strategy work** — fixed CPU per tick so stacks compare fairly.
3. **Session ACK** — gateway TCP ACK matches our production order-session shape at the same ports.

When **p99** moves **161%** on Stack C with identical strategy work, that delta is **attributable infrastructure**, not alpha. Desk leads can fund AZ consolidation with the same evidence bar they use for model rollbacks.

### Four core AWS services — what we learned

**Amazon EC2:** `c7gn` gave enough PPS headroom that NIC tuning and placement dominated instance sizing. Smaller types were not tested; do not downsize without re-harnessing.

**Amazon VPC:** Cross-AZ routing was the largest p99 mover. Security group tightness removed retransmit noise so VPC effects were visible.

**Amazon CloudWatch:** One-minute p99 during soak caught minute-12 burst on Stack C that harness medians alone missed.

**Amazon Kinesis Data Streams:** Iterator age stayed below **200 ms** on a t3.small producer. Hot path did not block on poll after we moved poll off strategy cores.

---

## Validation

| Test | Condition | Runs | Pass criterion | Result |
| --- | --- | --- | --- | --- |
| Warm-up | 10k iterations discarded | 1 per stack | p99 within 10% of next 10k | Pass all stacks |
| Main harness | 100k iterations | 3 per stack | Median of medians | Table 7 |
| 30-min soak | 20 ticks/sec | 1 per stack | p99 drift < 15 μs (A,B) | A 8.4 μs, B 14.2 μs pass; C 41.8 μs fail |
| Clock check | Before each trial | 9 | offset < 100 μs | Pass after chrony step |
| CPU steal | `/proc/stat` | Continuous | < 2% | Max 0.6% observed |
| Packet loss | `ethtool -S eth0` | End of run | No delta retransmits | Pass |

![Measurement timeline T0–T3](./assets/diagram-measurement-points.svg)

*Caption: We held **T3 − T1** constant across stacks so cross-AZ feed distance affected **T1→T2** network segments only, not metric definition drift.*

---

## Measured results

| Stack | Median (μs) | p90 (μs) | p99 (μs) | Max (μs) | p99 vs A (%) |
| --- | --- | --- | --- | --- | --- |
| A — cluster same AZ | 38.1 | 51.9 | **71.2** | 388 | 0% |
| B — default same AZ | 41.8 | 58.0 | **94.2** | 502 | +32% |
| C — cross-AZ feed | 58.9 | 89.4 | **186.3** | 1188 | **+161%** |

**Reading the table:** Placement and AZ matter more at the tail than the median. **B** paid **32%** higher p99 than **A** without leaving the AZ — default spread still hurt. **C** more than doubled p99 vs **A**.

### Soak and load tests

| Stack | p99 at minute 0 | p99 at minute 30 | Drift | p99 spike (minute) |
| --- | --- | --- | --- | --- |
| A | 71.2 | 79.6 | 8.4 μs | 80.1 (min 22) |
| B | 94.2 | 108.4 | 14.2 μs | 112.0 (min 18) |
| C | 186.3 | 228.1 | 41.8 μs | 228.1 (min 12) |

![p99 during 30-minute soak](./assets/chart-p99-over-time.svg)

*Caption: **Line chart** — CloudWatch one-minute p99. Stack C crossed **220 μs** at minute 12 during burst replay.*

### Jitter vs ingress packet rate

| Stack | 5k pps jitter (μs) | 10k | 15k | 20k |
| --- | --- | --- | --- | --- |
| A | 12 | 18 | 22 | 28 |
| B | 15 | 24 | 31 | 40 |
| C | 45 | 68 | 92 | 118 |

Jitter = **max − median** per 5-minute step. At **20k pps**, **C** spread **118 μs** vs **28 μs** on **A**.

![Jitter vs packet rate](./assets/chart-jitter-vs-pps.svg)

*Caption: **Scatter plot** — placement advantage on **A** widened under load, supporting cluster groups for burst opens.*

### Lab cost (December 8–9, 2026)

| Item | Usage | USD |
| --- | --- | --- |
| EC2 c7gn.xlarge × 3 | 8.0 h On-Demand Tokyo | 3.58 |
| Kinesis shard + PUTs | 1 shard, 4.2M records | 0.54 |
| CloudWatch custom metrics | 3 dimensions, 2 days | 0.04 |
| Cross-AZ data transfer (Stack C) | 2.1 GiB | 0.02 |
| **Total** | | **4.18** |

---

## Failures and fixes

| Scenario | Expected | Actual (first run) | Root cause | Fix | Retest p99 |
| --- | --- | --- | --- | --- | --- |
| Cross-AZ before chrony settle | Stable p99 | 312 μs | 420 μs clock step | `chronyc makestep`, wait 5 min | 186.3 μs |
| TSO left on (Stack A) | Low tail | 148 μs | NIC coalescing | `ethtool -K eth0 tso off gro off` | 71.2 μs |
| Kinesis poll on same core as strategy | Low jitter | 103 μs | IRQ overlap | Move poll to core 3 | 71.2 μs |
| Stack C at 20k pps soak | < 200 μs | 228 μs | AZ + burst | Moved feed to 1a (Stack A layout) | 79.6 μs max soak |

![Terminal — chrony recovery on Stack C](./assets/terminal-chrony-recovery.svg)

*Caption: **Terminal screenshot** — **+420 μs** clock offset on the Stack C feed host drove **312 μs** harness p99 before `chronyc makestep`; offset **38 μs** after five minutes, retest **186.3 μs** p99 (AZ layout still worse than Stack A).*

```text
Reference ID    : A9FEA975 (169.254.169.123)
Stratum         : 3
System time     : 0.000420102 seconds fast of NTP time  # before
System time     : 0.000038114 seconds fast of NTP time  # after makestep
```

---

## Limits

| Not tested | Risk if assumed | Mitigation |
| --- | --- | --- |
| Live FIX/OUCH to exchange | Lab μs ≠ cage RTT | Direct Connect + cert |
| Multicast market data | AWS not multicast colo | Vendor feed appliance |
| DPDK on Nitro | Needs dedicated R&D | Separate POC |
| MiFID / RegNMS trace | Compliance gap | Controls review |
| Spot on hot path | Interruption | On-Demand or Capacity Blocks |
| Second Region active-active | Split brain | Single Region hot path first |

This test used **desk-owned replay files** in S3 and Kinesis — not a vendor multicast feed. Results are **VPC tick-to-trade measurements** on EC2, not exchange RTT.

### Production path after the lab

**AWS Direct Connect** remains the bridge between this VPC evidence and exchange colocation. Our next phase wires a private VIF from a Tokyo Direct Connect location into the same VPC. We will **re-run the harness** to the order gateway over the VIF, then swap in vendor cert sessions.

**Capacity Blocks for EC2** are under review for quarterly volatility windows. The lab used On-Demand **c7gn** at **$4.18** total. Production hot shards will not use Spot without a passive failover path measured the same way.

**AWS CloudTrail** alerts on `RunInstances` missing `Placement.GroupName` for roles tagged `hft-hot`. AZ drift became an incident class after the December staging incident week.

| Production control | Lab evidence that justified it |
| --- | --- |
| p99 alarm at 2× Stack A baseline (142 μs) | 71.2 μs harness + 8.4 μs soak drift |
| Block trading if chrony offset > 500 μs | 420 μs pre-fix correlated with 312 μs p99 |
| Forbid cross-AZ feed on hot path | 186.3 μs p99 vs 71.2 μs |

### Connecting measurements to P&L reviews (without inventing fills)

We use a four-step template in weekly reviews:

1. **Cohort** — signals that fired on replay tick T across stacks.
2. **Infrastructure delta** — p99 difference **C vs A** on that replay (**115.1 μs** at harness conditions).
3. **Queue model** — desk queue model estimates priority shift from delay (parameters from vendor docs, not this post).
4. **Decision** — fund layout change, Direct Connect, or accept wider risk bands.

We stop at step 2 unless step 3 is calibrated. That keeps legal and compliance comfortable.

### Rejected shortcuts (seen in the wild)

| Shortcut | Why we rejected it |
| --- | --- |
| Lambda between feed and strategy | Cold start risk off hot path |
| One oversized EC2 for all roles | IRQ and cache contention |
| Cross-AZ HA without soak | 41.8 μs drift + 228 μs spike |
| All NIC offloads enabled | 148 μs p99 with TSO on |
| Skip chrony on “less important” feed host | 420 μs offset, 312 μs p99 |

---

## Clean up

Executed **December 9, 2026** after exports:

| Resource | Action | Verified |
| --- | --- | --- |
| EC2 | `terminate-instances` by tag Project=article-0002 | 0 running |
| Placement group | `delete-placement-group --group-name hft-lab-cluster` | Deleted |
| Kinesis | `delete-stream --stream-name hft-ticks-lab` | Gone |
| S3 replay bucket | `delete-bucket` after empty | Gone |
| VPC endpoints + VPC | Deleted in dependency order | No ENIs left |
| CloudWatch alarms | `delete-alarms` lab-* | None remain |

No ongoing cross-AZ transfer after teardown.

---

## Takeaway

| Use Stack A geometry when… | Do not use Stack C hot path when… |
| --- | --- |
| You need bounded **p99** on Nitro | You require tail < **100 μs** without measuring AZ |
| You can keep shard in **one AZ** | Compliance mandates active tick path across AZs unmeasured |
| You will add **Direct Connect** next | You expect VPC alone to match cage RTT |

**Tech-side profit** is a chain: ingress → deterministic strategy → reliable egress. We cut **p99 tick-to-trade 161%** (186.3 → 71.2 μs) by fixing layout, not by changing alpha. Re-run `infra/run-latency-harness.sh` in your Region before you ship the same decision.

| Decision | Applies | Does not apply |
| --- | --- | --- |
| Adopt cluster + single-AZ hot path | Latency-sensitive EC2 shards | Multicast-only feeds |
| Keep HA in control plane only | Our measured soak | Unmeasured regulatory HA |
| Invest in Direct Connect next | Production gateway | VPC measurement shard only |

---

## Appendix — technologies referenced

**AWS:** EC2, VPC, ENA/Nitro, Placement Groups, Kinesis Data Streams, CloudWatch, IAM, SSM, EBS, EventBridge, S3, AWS CLI, Direct Connect (production path).

**Other:** HashiCorp Terraform, GitHub Actions, chrony, Amazon Time Sync, TCP_NODELAY, ethtool, Python 3, Bash, boto3, iperf3, FIX (conceptual), feed handler, order gateway, percentile harness, `perf_counter`, IRQ affinity, taskset, Git.
