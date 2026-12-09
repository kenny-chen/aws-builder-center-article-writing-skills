![封面 16x9](figures/cover-16x9.jpg)

# 为什么 500 条记录的 AWS Kinesis 批次在没有最终 flush 时会丢失 499 条记录

## 开篇

count 500 且 flush 关闭时，我丢失了 499 个 tick。账本里有 4999 个 tick。8 个 worker 都停在 seq 4499。

![count 500 在 4999 条里丢掉 499 条。count 400 在 4800 条里丢掉 0 条。](figures/01-opening.svg)

同样的 count 在 5000 条账本上丢失 0 个 tick。那次运行的最后 seq 是 4999。count 500 能整除 5000，不能整除 4999。

count 400 在 4800 条账本上，4800 条里丢失 0 条。这个 count 低于上限，而且 4800 能被 400 整除。count 400 在 5000 tick 的账本上，5000 条里丢失 200 条。低于上限的 count，只有在它能整除账本时才安全。

flush 把尾部补了回来。4999 的复测保留了 4999 条，最后 seq 是 4998。count 400 在 5000 上的复测保留了 5000 条，并返回 OK。

丢失量等于尾部。我在 8 个 worker 的 batch 路径上跑了这条规则。PutRecords 文档写明 500 的上限。文档没有写这个尾部。

3 次 pass 里，pass 2 是拿来引用的那一次。这次 pass 的 TCP p99 是 229200 ns。HTTP p99 是 449800 ns，flush batch 的 p99 是 24066100 ns。

每个 count 我都会 flush。我不会仅仅因为 500 是上限就上线 count 500。我不会在 flush 仍关闭时上线 count 400。

这个进程花费 0 USD，并且发出 0 次 AWS API 调用。模板在 us-east-1 空闲一小时的标价是 0.226548 USD。这个标价不是实测账单。

TCP、HTTP 和已 flush 的 batch 各自送达了 5000 个 tick。网格测的是丢失。flush 关闭时，count 1、100 和 500 在 5000 tick 的账本上也丢失了 0。

我在 Windows 上用 Python 3.14.2 跑了这个实验。这台主机不是 Amazon EC2 实例。对已保存样本做 replay，会锁住这些 ns。matrix 命令锁住缺失条数。

count 扫描之前我跑了三次 pass。我引用的是 pass 2 那一行。账本网格在这次扫描之后运行，主机相同。

| 账本 | Count | Flush | 缺失 | 范围 |
| --- | ---: | --- | ---: | --- |
| 4999 | 500 | 关闭 | **499** | 达到上限，且不能整除 |
| 5000 | 500 | 关闭 | 0 | 上限能整除这个账本 |
| 4800 | 400 | 关闭 | **0** | 低于上限，且能整除 |
| 5000 | 400 | 关闭 | 200 | 低于上限，余数 200 |
| 4999 | 500 | 开启 | 0 | flush 复测，告警 OK |

count 500 在 flush 关闭时，4999 条里丢失 499 条，5000 条里丢失 0 条。count 400 在 4800 条里丢失 0 条，在 5000 条里丢失 200 条。4999 的 flush 复测丢失 0，TCP 的 p99 仍然更短，pass 2 上是 229200 ns。

## 快速结论

要么 flush 一个 count，要么选一个能整除账本的 count。count 500 在 flush 关闭时，4999 条里丢失 499 条。count 400 在 4800 条里丢失 0 条。上限不是安全规则。

当一个 tick 必须尽快到达 8 个本地 worker 时，选用 TCP。pass 2 上它的 p99 是 229200 ns，丢失 0 个 tick。生产读取器保留了全部 5000 条，告警保持 OK。

HTTP 路径也送达了 5000 个 tick，拒绝为 0。它在 pass 2 的 p99 是 449800 ns。这比 TCP 的 p99 高 96.2%。

不要把 batch 的排空读成 Kinesis 分片速率。pass 2 的 flush 排空是每秒 186939.6 个 tick。这是公开上限每秒 1000 条记录的 186.9 倍。

空闲一小时的标价是 0.226548 USD。一本 5000 次密钥读取的账本，标价是 0.025000 USD。这本账本的 PUT 单元标价是 0.000070 USD。

| 路径 | 中位数（纳秒） | p99（纳秒） | 缺失 | p99 相对 TCP |
| --- | ---: | ---: | ---: | --- |
| TCP | **153400** | **229200** | 0 | 0% |
| HTTP HMAC | 390500 | 449800 | 0 | 96.2% |
| Batch flush | 23329100 | 24066100 | 0 | 10400.0% |

在这台主机上，TCP 的驻留最短，依据是 pass 2 的 p99 229200 ns。丢失结果在开篇那张表里。flush 补上了两个缺口，batch 的 p99 仍然比 TCP 高 10400.0%。

## 你将构建的内容

你可以从这个文件夹复现这次锁定的运行。三条 Python 路径共用一本 5000 tick 的账本。replay 读取已存样本，并核对这篇文章。

![AWS 架构风格的账户模板。栈并未创建。](figures/suggested-what-you-will-build.svg)

Amazon VPC 使用 `10.30.0.0/16`。这个 VPC 里有两个私有子网。两个子网都不映射公网地址。

标价里的主机是 Amazon EC2，类型 c7i.xlarge，我没有启动它。Elastic Load Balancing 是监听 TCP 9000 的内部网络负载均衡器。我把这个均衡器叫做 NLB，我没有创建它。

Amazon Kinesis Data Streams 是一个分片。计时路径用的是本地队列和 PutRecords 的条数上限。AWS Lambda 是 HTTP 这一路的形态，处理函数在每次调用时读取 AWS Secrets Manager。

Amazon API Gateway 用 `POST /ticks` 和 AWS_IAM 挡在这个函数前面。AWS IAM 有两个角色。两个角色都不允许 kinesis:PutRecords。

Amazon S3 是采集桶，网关端点的标价是 0 USD。AWS PrivateLink 是一个可用区里的日志接口端点。Amazon CloudWatch 放告警，AWS CloudFormation 是我没有部署的模板。

生产读取器只在 tick 到达时才保留它。缺口达到 1 或更多就触发 ALARM。flush 是回滚手段。

T1 是账本 4999、count 500、flush 关闭。T2 是账本 4800、count 400、flush 关闭。T3 是三次计时 pass。T4 是账本网格。T5 是 16 tick 探测。T6 是 1 个 worker 对 8 个 worker。T7 是 8 次错误调用。T8 是标价小时。

![实测账本与模板并排，测试点为 T1 到 T8](figures/02-architecture.svg)

| 组件 | 服务 | 输入 | 输出 | 实验配置 |
| --- | --- | --- | --- | --- |
| TCP 路径 | Amazon EC2、Elastic Load Balancing | 20 字节记录 | 读取时间戳 | 8 个 localhost 套接字，未启动 |
| Batch 路径 | Amazon Kinesis Data Streams | JSON count | 解析时间戳 | 本地队列，上限检查为 500 |
| HTTP 路径 | Amazon API Gateway、AWS Lambda | POST /ticks | HTTP 204 或 401 | HMAC 开启，测得 8 次拒绝 |
| 密钥 | AWS Secrets Manager | 生成的密钥 | GetSecretValue | 在处理函数里读取，本次未调用 |
| 网络 | Amazon VPC、AWS PrivateLink | CIDR 10.30.0.0/16 | 私有子网，一个日志端点 | 无公网地址 |
| 访问 | AWS IAM | 两个角色信任 | s3、日志、密钥读取 | 无 kinesis:PutRecords |
| 存储 | Amazon S3 | 键前缀 results/* | 对象 | 未执行 PUT，AES256 |
| 告警 | Amazon CloudWatch | 缺失的 tick | ALARM 或 OK | 阈值 1，在这里评估 |
| 部署 | AWS CloudFormation | 模板文件 | 栈 | 29 个资源，栈未创建 |

驻留要紧时，我会按 TCP 那一行来建。它以 pass 2 的 p99 229200 ns 胜过 449800 和 24066100。这个名次是本地的，在一台 Windows 主机上，replay 可以重算它。

## 设计选择

我在一本 5000 tick 的账本上比较了 TCP、HTTP 和四个 count。然后我用 8 个 worker 跑了账本网格。第一本账本上的 count 是 1、100、400 和 500。每个 count 都跑了 flush 开启和 flush 关闭。

![账本为 4999 时，500 上限丢失 499 条](figures/03-comparison.svg)

我否定了把「count 500 且 flush 关闭」当作通用规则。在 4999 条账本上，它送达 4500 条，停在 seq 4499。缺失的 499 个 tick 从 seq 4500 开始。读取器触发了 ALARM。

我否定了「停在 500 上限之下就更安全」。count 400 在 4800 条账本上送达 4800 条，4800 条里丢失 0 条。count 400 在 5000 个 tick 上，5000 条里丢失 200 条。保住 tick 的是整除，不是上限。

即使丢失为 0，我也否定了把 count 1 当作热路径。flush 开启时 p99 是 135070400 ns。后来那次 flush 关闭的调用，p99 是 145927700 ns。每个 tick 一次转储会落后。

我否定了把 flush batch 当作驻留的热路径。pass 2 的中位数是 23329100 ns。同一次 pass 上 TCP 的中位数是 153400 ns。

batch 的排空仍然比 TCP 快。pass 2 的 batch 排空是每秒 186939.6 个 tick。TCP 排空是 6209.6。只有读取器能等的时候才用 batch。

出于同样的驻留原因，我否定了把 HTTP 当作热路径。pass 2 的 p99 是 449800 ns，比 229200 高 96.2%。健康 pass 上的 HMAC 拒绝保持为 0。

我把 HTTP 留作带签名的对照。8 个错误签名各自得到状态 401。正确 tick 的字节保持完整。

我否定了关于 NLB 延迟的说法。NLB 只存在于模板里，所以它的一跳时间是 MISSING。TCP 的数字来自 8 个 localhost 套接字。

我否定了「每秒 186939.6 个 tick 是分片速率」这个说法。一个分片允许每秒 1000 条记录，或每秒 1 MB。这次排空是记录上限的 186.9 倍，是字节上限的 5.6 倍。

那个 flush 窗口是 26746600 ns。一个分片在这个窗口里只能收 26 条记录。其余 4974 条会被拒绝。这个窗口的字节槽位是 891，所以先碰到的是记录速率上限。

然后我按每秒 1000 条发送 5000 个 tick。等待时间的中位数是 2499071300 ns。p99 是 4949483300 ns。那次快速 flush 的速率，一个分片不会接受。

我否定了把 8 台 Amazon EC2 实例当作实测宽度。这 8 个 worker 是线程。后来一次只有 1 个 worker 的调用，把 TCP p99 放在 54500 ns。

我否定了接入真实交易场所。出站只有 VPC 内部的 TCP 443。没有任何订单套接字离开这个进程。

宽度是一个真实的选择。1 个 TCP worker 比 8 个快得多。当必须有 8 个读取器看到 tick 时，我仍然上线 8 个，并给出这个宽度的代价。

扫描表里的比率以 pass 2 的 TCP p99 为基准。扫描是后来跑的，主机相同，账本相同。我写明这一点，是为了说明这张表不是第二次实验。

| 路径 | p99（纳秒） | 相对 TCP | 成本（USD） | 复杂度 | 实验中的安全 | 规模 | 限制 |
| --- | ---: | --- | ---: | --- | --- | --- | --- |
| TCP | **229200** | 0% | 0 | 8 个套接字 | 模板中的私有 VPC 规则 | 1 台主机，8 个线程 | 一台机器 |
| HTTP HMAC | 449800 | 96.2% | 0 | 签名加 HTTP | 本地 HMAC、AWS_IAM、8 次 401 | 8 个 keep-alive POST | 不是一次 Lambda 调用 |
| count 100 关闭 | 24437600 | 10562.1% | 0 | count 为 100 | batch 上没有签名 | 8 个队列 | 缺失 0 |
| count 400 关闭 | 23416700 | 10116.7% | 0 | count 为 400 | 同样的缺口 | 同样 8 个 worker | **在 5000 条账本上丢失 200** |
| count 500 关闭 | 24620000 | 10641.7% | 0 | 记录上限 | 同样的缺口 | 同样 8 个 worker | 5000 条账本上为 0，4999 条上为 499 |
| count 1 开启 | 135070400 | 58831.2% | 0 | 每个 tick 一次转储 | 同样的缺口 | 同样 8 个 worker | 慢，且不丢 |

若要短等待，选 TCP，依据是 pass 2 上 229200 ns 的 p99。在 5000 条的账本上，flush 关闭时 count 500 和 count 100 保留每一个 tick，count 400 不会。在 4999 条的账本上，除非 flush，否则 count 500 在 4999 条里丢失 499 条。

## 实现

账本是确定的。tick 的 seq 对应价格 seq、数量 1。每条路径和生产读取器看到的都是这一对。

```python
def record(seq: int) -> dict:
    return {"px": seq, "qty": 1, "seq": seq}
```

只有行匹配时，读取器才保留这个 tick。价格被破坏就抛出异常。缺失的 seq 不会被保留。

```python
row = record(seq)
if row["px"] != seq or row["qty"] != 1:
    raise RuntimeError(f"strategy rejected a broken book row at seq {seq}")
return "keep"
```

TCP 记录是一个小端布局的结构体。Q 是无符号 64 位 seq。q 是有符号 64 位价格。I 是无符号 32 位数量。

```python
STRUCT = struct.Struct("<QqI")
```

这个布局是 8 加 8 加 4 字节。每个 tick 在线路上是 20 字节。读取器每次读取都用这个长度。一次短读不能当成完整 tick。

我在路径开始工作之前记下出生时间。TCP 在这个时间戳之后打包结构体。HTTP 在这个时间戳之后签名正文。样本是完成时间减去出生时间。

完成是指最后一个 worker 拿到了这个 tick。TCP 为每个 worker 存一个时间戳，然后取最大值。HTTP 用最后一个响应返回之后的时间戳。

负样本会抛出异常。每个 tick 我用 perf_counter_ns。单个 tick 不用墙钟。墙钟时间只用于 pass 的循环。

TCP 在 127.0.0.1 上监听端口 0。内核选择端口。客户端在计时循环之前连接。连接时间留在样本之外。

每一个发表所用的 5000 tick 套接字都设置了 TCP_NODELAY。Nagle 会握住一次小写入，等待更多数据。20 字节的 tick 很小，所以这次长跑关掉这种握住。

```python
client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
```

我还跑了一次 16 tick、Nagle 保持开启的探测。这次探测不是 5000 tick 的标题结果。p99 在 NODELAY 下是 279800 ns，Nagle 开启时是 281500 ns。

worker 来自 threading 模块。每个 TCP worker 读取 20 字节，然后解包。我在解包时给 tick 打时间戳。

batch 路径在追加 tick 时记下出生时间。tick 随后停在 pending 列表里。达到 count 时，deliver 把 JSON 转储一次，每个队列收到相同的字节。

```python
if len(pending) == batch:
    deliver()
if flush:
    deliver()
```

尾部公式是账本减去已经凑满的那些 count。5000 和 400 的尾部是 200。5000 和 500 的尾部是 0。5000 和 100 的尾部是 0。

```python
return ticks - (ticks // batch) * batch
```

flush 关闭时，非零尾部永远不会进入 deliver。worker 随后读到 None 并退出。丢失是缺失，重复保持为 0。

flush 开启时，循环结束后 deliver 再运行一次。尾部变成一个短 batch。我在 worker join 之后读取循环时间。

PutRecords API 允许一个请求里有 500 条记录。每条记录最多 10 MiB，整个请求最多 10 MiB，含分区键。新建流的默认值仍然是每条记录 1 MiB。这个模板没有提高该上限。

seq 4999 的规范 JSON 是 30 字节。实验用的分区键是 4 字节。500 条这样的记录是 17000 字节。这个大小低于 10 MiB 的请求上限，所以先碰到的是记录条数。

30000 字节的记录改为受请求字节数约束。这个大小下 API 允许的条数是 349。我没有给这种宽记录计时。单元测试锁住了这个分支。

一个分片允许每秒 1000 条记录，或每秒 1 MB。我用实测排空除以这些上限。pass 2 的 flush 排空是每秒 186939.6 个 tick，等于记录上限的 186.9 倍。按每条 30 字节，字节速率是每秒 1 MB 的 5.6 倍。

分片计算用 30 字节的数据体，不用 4 字节的键。我把排空乘以 30，再除以 1000000，也就是 API 文本里的 1 MB 上限。记录上限是 1000，对这种小 tick 它先被碰到。

17000 字节低于 10 MiB 的请求上限。对这种 tick，先碰到的是 500 这条记录数。默认的 1 MiB 记录大小也用不上，因为每个 tick 是 30 字节。

30000 字节的数据体加上 4 字节的键是 30004 字节。500 条是 15002000 字节，超过 10 MiB 的请求上限。这个上限能放下 349 条记录。合法条数是 349、flush 关闭时，batch 路径在 400 条里丢失 51 条。随后 flush 开启保留了 400 条。

缺口检查是严格的。完整账本必须停在它的最后一个 seq。缺失的 tick 必须构成一个后缀。中间出现空洞会抛出异常。

在 5000 tick 的账本、count 400 上，丢弃后缀从 seq 4800 开始。在 4999 tick 的账本、count 500 上，从 seq 4500 开始。读取器不会替这些 seq 编造一次保留。它只计数已经到达的 tick。

我固定 pass 的顺序。每种形态先用 400 个 tick 预热。然后跑 TCP、flush batch 和 HTTP。这样做三遍。丢弃运行在这些 pass 之后，扫描运行在丢弃之后。

每一次健康的 pass 必须送达 5000 个 tick。存行之前我检查重复和 HTTP 拒绝。坏行会中止写入。失败的 pass 不会留下写了一半的 runs 文件。

replay 打开 samples 文件和 runs 文件。它把每个列表再排序一次。它检查中位数、p90、p99、最小值和最大值。然后它检查这篇文章是否仍写着锁定的 p99 文本。

为了这次检查，我把样本放在文章旁边。删掉它们，replay 就会失败。一次新的计时运行会写出新样本，在引用数字改掉之前，它不会和这段文字一致。

单 worker 的 TCP 调用用同一个结构体和同一个 NODELAY 标志。它发给一个套接字，不是八个。所以它的速率更高，p99 更低。

在一次已 flush 的 batch 里，第一个 tick 和最后一个 tick 共用一个完成时间戳。pass 2 上它们的中位数差距是 130200 ns。共用的那次转储主导了这个差距。

HMAC 密钥是实验字节 lab-hmac-key。它在协议模块里。模板里没有它。不要在真实路由上复用这个密钥。

规范 JSON 会排序键并去掉空格。正文是 ASCII。seq 3 的正文由单元测试锁住。

```python
return json.dumps(record(seq), separators=(",", ":"), sort_keys=True).encode("ascii")
```

带空格的 JSON 用默认 dumps，所以签名对不上。校验对 SHA-256 使用 compare_digest。不匹配就返回 false，服务器回答 401。

```python
return hmac.new(HMAC_KEY, body, hashlib.sha256).hexdigest()
```

HTTP 请求是 HTTP/1.1 POST `/ticks`。签名头是 X-Lab-Sig。8 条连接在整个 pass 期间保持打开。健康 pass 上，不是 204 的状态会失败。

错误签名探测把 seq 0 的签名放在 seq 1 的正文上。8 个 worker 各自必须回答 401。这次探测返回了 8 次拒绝。

模板里的 Lambda 是 Python 3.12，256 MB，超时 3 秒。它在每次调用时调用 GetSecretValue。冷启动和调用时长是 MISSING。实测检查是本地服务器加上 401 探测。

Amazon API Gateway 使用负载格式 2.0 和 AWS_IAM。匿名调用是关闭的。这次实验没有部署，所以密钥不是从 AWS 取的。

EC2 角色可以向 results 前缀放入对象，并写两种日志动作。Lambda 角色可以写这两种日志动作，并读取自己的密钥。两个角色都不能调用 kinesis:PutRecords。

桶阻止公开访问，并使用 AES256。我没有上传 runs 文件。S3 网关端点没有小时费用。PrivateLink 日志端点在一个可用区的标价是每小时 0.010000 USD。

分位数用最近秩。秩是百分数除以 100、再乘以样本数之后取 ceil。下标是秩减 1。5000 个样本时，p99 的秩是 4950，所以值在下标 4949。

```python
rank = math.ceil(pct / 100 * len(ordered))
index = min(len(ordered), max(1, rank)) - 1
return ordered[index]
```

每个被引用的样本列表我都存在 samples 文件里。replay 重算最小值、中位数、p90、p99 和最大值。一次新的计时运行会变动。对这个文件做 replay 则不会。

预热在 pass 1 之前，对每种健康形态发送 400 个 tick。这些 tick 不进入报告。在这个文件夹里用一条命令运行实验。

```text
python -m wide_fanout.experiment
```

然后用网格和 replay 锁住已发表的数字。

```text
python -m wide_fanout.matrix
python -m wide_fanout.replay
```

matrix 命令写出 results/matrix.json。那个文件里的缺失条数和这段文字一致。第二台机器应当得到相同的缺失条数。模板有 29 个资源、24 种资源类型。检查清单覆盖其中 21 种。

![本地构建记录：29 个资源，pass 2 的 p99，20 个测试](figures/04-build.svg)

进程会写出 runs 文件、samples 文件、CSV 和费用文件。实测花费是 0 USD。空闲一小时的标价是 0.226548 USD。

用 unittest discover 运行单元测试。

```text
python -m unittest discover -s wide_fanout -p test_*.py
```

这台主机上 20 个测试通过。它们锁住 499 的丢失、200 的尾部、上限尾部 0、4974 条分片拒绝、宽记录尾部 51、告警回滚、401，以及权限收紧的模板。

| 设置 | 值 |
| --- | --- |
| Tick | 5000 |
| Worker | 8 |
| 扫描的 count | 1、100、400、500 |
| 400 且 flush 关闭时的尾部 | 200 |
| 500 且 flush 关闭时的尾部 | 0 |
| 预热 tick | 400 |
| Pass | 3 |
| 标题 pass | 2 |
| 记录 | `<QqI`，20 字节 |
| HMAC | SHA-256，实验密钥不在模板里 |
| HTTP | POST /ticks |
| Nagle 探测 | 16 tick |
| Python | 3.14.2 |
| 平台 | Windows-10-10.0.19044-SP0 |
| 标价区域 | us-east-1 |
| 已启动的实例 | 无 |
| EC2 权限 | results 上的 s3:PutObject，外加两种日志动作 |
| Lambda 权限 | 两种日志动作，外加 GetSecretValue |
| 拒绝 | kinesis:PutRecords 和 kinesis:PutRecord |
| 模板 | YAML，29 个资源，24 种资源类型 |
| 路由认证 | AWS_IAM |
| 告警 | 缺失 >= 1，在这本账本上评估 |
| Replay | python -m wide_fanout.replay |

想要这个锁定结果时，用这些设置。replay 会与引用的 ns 一致。在另一台主机上重新计时会让 ns 变动，200 的尾部不会变。

## 验证方法

主机系统是 Windows。平台字符串是 Windows-10-10.0.19044-SP0。Python 是 3.14.2。我跑了一个进程，没有绑定 CPU。

每条健康路径看到的是同一本账本。账本里有 5000 个 tick。扇出用了 8 个 worker。tick 之间没有 sleep。重复必须保持为 0。

count 扫描用的是同一本账本和同样的 8 个 worker。它在三次 pass 之后运行。count 是 1、100、400 和 500。每个 count 各跑一次 flush 开启，一次 flush 关闭。

健康路径的通过规则是严格的。送达 tick 必须等于 5000，缺失必须等于 0。重复必须等于 0。HTTP 拒绝必须等于 0。任何一次缺失都会抛出异常。

count 400 且 flush 关闭的通过规则是故意反过来的。送达必须等于 4800，缺失必须等于 200。如果尾部还在，这次运行就抛出异常。

count 500、count 100 和 count 1 在 flush 关闭时，通过规则是：在 5000 tick 的账本上缺失等于 0。预期尾部是账本对 count 取模。余数不为 0 时，flush 关闭就会丢 tick，这也包括 4999 条账本上的 count 500。

分位数方法是最近秩。我报告最小值、中位数、p90、p99 和最大值。我不丢掉最大值。replay 从已存样本重算这五个字段。

我用送达 tick 数除以循环时间，再乘以 1e9。速率四舍五入到 1 位小数。拿来引用的是 pass 2。我仍然发表 pass 1 和 pass 3。

![验证门禁：3 次 pass、4 个 count、8 次拒绝，以及 16 tick 的 Nagle 探测](figures/05-validation.svg)

pass 1 的 TCP p99 是 240800 ns。pass 2 是 229200 ns。pass 3 是 210100 ns。三次都低于同一次 pass 的 HTTP p99。

pass 1 的 HTTP p99 是 529600 ns。pass 2 是 449800 ns。pass 3 是 513000 ns。三次都低于同一次 pass 的 batch p99。

pass 1 的 batch p99 是 24075600 ns。pass 2 是 24066100 ns。pass 3 是 28535700 ns。名次没有变，pass 3 的 batch 变慢了。

生产读取器也是一条通过规则。在 TCP 上它必须保留 5000 并保持 OK。在丢弃路径上，它必须保留 4800，跳过 seq 4800，并触发 ALARM。flush 回滚必须保留 5000 并返回 OK。

错误签名规则是 8 次尝试、8 个状态 401。这次探测上出现 204，运行就失败。Nagle 探测是 16 tick，不是 5000，所以我不会把它的 p99 混进标题结果。

单 worker 调用是后来在同一本账本上的测量。它们不在三次 pass 里面。我用它们看宽度，并标成另一次调用。

我在一个进程里跑这些形态。我不会并行再开第二本账本。第二本账本会把时钟混在一起，名次就更难读。

丢弃路径允许缺失 200。这次调用上任何其他缺失数都会抛出异常。这个锁防止批次大小被悄悄改掉。

replay 是最后一道门禁。如果某句引用偏离了样本，replay 会以错误退出。我在这段文字上跑过这道门禁。

单元测试不锁 ns。它们锁送达、上限尾部、读取器告警、HMAC 和模板文本。replay 锁已发表的 ns。

| 检查 | 条件 | 运行次数 | 指标 | 通过规则 |
| --- | --- | ---: | --- | --- |
| 健康送达 | 5000 tick，8 个 worker | 3 | 缺失 | 0 |
| 账本 4999，count 500，flush 关闭 | 8 个 worker | 1 | 缺失 | 499 |
| 账本 4800，count 400，flush 关闭 | 8 个 worker | 1 | 缺失 | 0 |
| 账本 4999，count 500，flush 开启 | 复测 | 1 | 缺失 | 0 |
| count 400，flush 关闭 | 账本 5000，batch 400 | 1 | 缺失 | 200 |
| count 500，flush 关闭 | 账本 5000，记录上限 | 1 | 缺失 | 0 |
| count 100 和 count 1 | flush 关闭 | 各 1 次 | 缺失 | 0 |
| 名次 | 同一主机，无 sleep | 3 | p99 顺序 | TCP，然后 HTTP，然后 batch |
| 读取器 | 先丢弃，再 flush | 1 对 | 决策和告警 | 4800 ALARM，然后 5000 OK |
| 错误签名 | 8 个 worker，各自一个错误正文 | 1 | 状态 | 401 |
| Replay | 已存样本 | 1 | p99 字段 | 与 runs 文件一致 |
| 花费 | 这个进程 | 1 | USD | 0 |

健康那一行是公平的驻留比较，3 次运行，缺失 tick 为 0。账本网格用同样的 8 个 worker，并且在这些 pass 之后运行。replay 检查引用的 ns 和锁定的缺失条数，包括 4999 条里的 499，以及 4800 条里的 0。

## 实测结果

pass 2 是标题行。TCP 中位数是 153400 ns，TCP p90 是 188100 ns。TCP p99 是 229200 ns。TCP 最小值是 119600 ns，TCP 最大值是 480500 ns。

TCP 缺失是 0，TCP 重复是 0。TCP 速率是每秒 6209.6 个 tick。这个速率来自 5000 个 tick，循环时间是 805211300 ns。

HTTP 中位数是 390500 ns，HTTP p90 是 415800 ns。HTTP p99 是 449800 ns，HTTP 最大值是 952500 ns。HTTP 缺失是 0，HTTP 拒绝是 0。速率是每秒 2540.2 个 tick。

HTTP 相对 TCP p99 的变化是 96.2%。flush batch 的中位数是 23329100 ns，p90 是 23899100 ns。batch p99 是 24066100 ns，batch 最大值是 24080600 ns。

flush 缺失是 0，flush 重复是 0。batch 速率是每秒 186939.6 个 tick。相对 TCP p99 的变化是 10400.0%。

![各 count 在 flush 开启时的 p99，短柱是 pass 2 的 TCP](figures/06-counts.svg)

每条本地路径的成本都是 0 USD。我把空闲一小时标价为 0.226548 USD。空闲一小时加上一本账本是 0.251618 USD。这两个数字是标价。实测账单仍然是 0 USD。

三条健康路径上的错误是 0。我把重复、拒绝和缺失 tick 算作错误。丢弃路径不在这张健康表里，因为它的缺失数就是那次失败。

| 路径 | 中位数（纳秒） | p90（纳秒） | p99（纳秒） | 每秒 tick | 错误 | 成本（USD） | p99 变化 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| TCP | **153400** | 188100 | **229200** | 6209.6 | 0 | 0 | 0% |
| HTTP HMAC | 390500 | 415800 | 449800 | 2540.2 | 0 | 0 | 96.2% |
| Batch flush | 23329100 | 23899100 | 24066100 | 186939.6 | 0 | 0 | 10400.0% |

pass 2 上 TCP 的驻留胜出，p99 是 229200 ns。HTTP 高 96.2%，丢失 0 个 tick。batch 的 p99 高 10400.0%，它的排空速率是三者里更大的那个。

要把排空和中位数一起看，否则 batch 看起来比体感更快。batch 排空是每秒 186939.6 个 tick，TCP 排空是 6209.6。batch 等待时间的中位数是 23329100 ns，TCP 中位数是 153400 ns。

这次排空也超过了分片上限。每秒 186939.6 条记录是 1000 的 186.9 倍。30 字节的数据体产生每秒 5608188.0 字节，是每秒 1 MB 的 5.6 倍。我没有调用分片，所以这是上限核对，不是一次限流追踪。

三次 pass 没有换掉胜出者。TCP p99 依次是 240800、229200、210100 ns。HTTP p99 依次是 529600、449800、513000 ns。batch p99 依次是 24075600、24066100、28535700 ns。

我不会把这三次 pass 平均成新的标题行。pass 2 仍是被引用的那一行。pass 3 表明 batch 可以变高，名次仍然落后。

count 1 是慢而不丢的路径。flush 开启时 p99 是 135070400 ns，比 count 100 在 flush 开启时的 p99 24951700 ns 高 441.3%。flush 关闭的 count 1 那次落在 145927700 ns，所以我不会把某一个 count 1 的 p99 当成稳定值。

count 100、count 400 和 count 500 在 flush 开启时分别落在 24951700、24213800 和 24427300 ns。它们聚在一起。丢失的差别是余数，不是这一段 p99。

![TCP 与 flush batch 上，1 个 worker 对比 8 个 worker](figures/07-workers.svg)

1 个 TCP worker 的 p99 是 54500 ns，速率是每秒 54771.0 个 tick。pass 2 上 8 个 worker 的 p99 是 229200 ns。这高了 320.6%。宽度占了 TCP 驻留里真实的一份。

1 个 batch worker 的 p99 是 4389200 纳秒。pass 2 上 8 个 worker 的 p99 是 24066100 纳秒。这高了 448.3%。多出来的解析花掉了驻留时间，它们不是 200 个缺失 tick 的原因。

生产读取器保留了 5000 个 TCP 决策，并保持 OK。它在丢弃路径上保留 4800，跳过 200，并触发 ALARM。回滚保留了 5000 并返回 OK。500 上限在 flush 关闭时也保留了 5000，并保持 OK。

在 pass 2 的 flush batch 内部，第一个 tick 的中位数减去最后一个 tick 的中位数是 130200 纳秒。200 的尾部 p99 是 22567700 纳秒。位置解释不了丢失的 tick。缺失的 seq 根本没有样本。

pass 2 上 TCP 的循环时间是 805211300 纳秒。HTTP 的循环时间是 1968326000 纳秒。batch 的循环时间是 26746600 纳秒。batch 最先写完账本，但单个 tick 仍然要等。

代码始终引用 pass 2。它不去挑最快的那一次 pass。pass 3 的 TCP 可以更快，它仍然不会变成标题行。

按分片上限速率跑的那次用的是另一套时钟。它的 p99 是 4949483300 ns，不是 flush 的 p99 24066100 ns。两个我都保留，因为一个是本地转储，另一个是上限。

## 失败与修复

失败路径是 count 400 且 flush 保持关闭。每个 worker 得到 4800 个 tick。最后 seq 是 4799，缺失是 200。读取器保留 4800，首先跳过 seq 4800，并触发 ALARM。

![count 400 flush 关闭、count 400 flush 开启，以及 count 500 flush 关闭](figures/08-failure.svg)

原因是 deliver 外面的 flush 判断。pending 达到 count 时 deliver 才运行。seq 4999 之后还剩 200 条记录。flush 为 false 时跳过 deliver，然后发送 None。

worker 读到 None 就退出。它们从不解析尾部，所以丢失是安静的。重复保持为 0。这个缺陷是缺失，不是重复 tick。

修复是循环结束后多调用一次。如果 flush 为 true，就调用 deliver，然后再发送 None。pass 2 的 flush 复测送达 5000，缺失是 0，最后 seq 是 4999。读取器随后返回 OK。

count 500 在 flush 关闭时，于 5000 tick 的账本上不需要那次额外调用。它送达了 5000，读取器保持 OK。在 4999 条账本上，同样的 count 在 4999 条里丢失 499 条。flush 复测保留了 4999，最后 seq 是 4998。

第二个故障是带空格的 JSON。签名方用的是紧凑正文。默认 dumps 会加空格。校验返回 false。现在两边都用规范正文，健康的 HTTP pass 有 0 次拒绝。

错误签名探测是我要的那次安全失败。8 个 worker 发送了不匹配的签名。8 个全都得到状态 401。健康路径上正确的 tick 仍然得到 204。

Nagle 探测没有出现我预期的握住。在 16 个 tick 上，NODELAY 的 p99 是 279800 纳秒，Nagle 开启的 p99 是 281500 纳秒。差距是 0.6%。中位数分别是 161000 和 151100 纳秒。我不会凭这次探测加上 Nagle 惩罚。

扫描在后来的一次 count 400 调用上看到同样的 200 个缺失 tick。它的 p99 和已存的丢弃样本不是同一个值。读取器我引用已存的丢弃，count 表里我引用扫描。

| 案例 | 预期 | 实际 | 原因 | 修复之后 |
| --- | --- | --- | --- | --- |
| count 400，flush 关闭 | 保留 5000 | 保留 4800，ALARM，最后 seq 4799 | 没有最后一次 deliver | flush 保留 5000，告警 OK |
| count 500，账本 5000，flush 关闭 | 在上限处丢失 | 保留 5000，告警 OK | 5000 能被 500 整除 | 这本账本上不需要 flush |
| count 500，账本 4999，flush 关闭 | 保留 4999 | 保留 4500，ALARM，最后 seq 4499 | 4999 不能被 500 整除 | flush 保留 4999，告警 OK |
| 带空格的 HMAC | 拒绝 | verify 返回 false | JSON 里有空格 | 规范正文可以通过校验 |
| 错误签名 | 401 | 8 个里 8 个得到 401 | 签的是错误正文 | 健康 pass 仍然得到 204 |
| Nagle 开启，16 tick | 长时间握住 | p99 281500 纳秒，中位数 151100 纳秒 | 回环没有握住 | 标题路径保持 NODELAY |
| Nagle 开启，5000 tick | 长时间握住 | p99 242600 ns，比 TCP 高 5.8%，缺失 0 | 回环仍然没有握住 | 标题路径保持 NODELAY |
| 单分片突发 | 接受 5000 | 接受 26，拒绝 4974 | 记录速率，不是字节 | 放慢速率，或为 187 个分片付费 |
| 30000 字节宽记录 | count 500 放得下 | 15002000 字节，超过 10 MiB | 字节上限只能放 349 条 | flush 关闭时在 400 条里丢掉 51 条 |
| pass 3 的 batch | 稳定的 p99 | 28535700 纳秒 | 这台主机发生了变动 | 名次仍是 TCP、HTTP、batch |

要紧的失败是上限那一案：8 个 worker 全部在 4999 条里丢失 499 条。count 400 在 5000 条里丢失 200 条，是同一条余数规则。5000 tick 上开启 Nagle 并没有加上我预期的握住，p99 是 242600 ns。

## 边界

我发出了 0 次 AWS API 调用。区域往返时间是 MISSING。不要把这些本地纳秒数加到猜出来的 NLB 一跳上。那个和会是编出来的。

我没有创建 NLB，所以它的时间是 MISSING。TCP 的数字是 127.0.0.1 上的套接字。它不是负载均衡器延迟，也不是跨可用区延迟。

我没有调用 PutRecords，所以服务时间是 MISSING。batch 的数字是本地转储、本地队列和解析。分片比率用的是公开上限和实测排空。它们不是一次被限流的调用。

我没有调用 Lambda，所以调用时长是 MISSING。API Gateway 的时间也因此是 MISSING。密钥读取费用是 5000 次 GetSecretValue 的标价，不是账单。

全部 5000 个 tick 开启 Nagle 时，p99 是 242600 ns。这比 pass 2 的 TCP p99 高 5.8%，丢失 0 个 tick。单 worker 运行仍然是后来的一次调用，不是标题循环里的一次 pass。

模板的根磁盘是 8 GB gp3。它的标价是每小时 0.000877 USD。一次新的计时运行会让纳秒数变动。replay 不会。

没有任何套接字连到交易场所，所以市场影响是 MISSING。实测花费是 0 USD。每小时 0.226548 USD 是 us-east-1 的标价，对应我没有启动的那些资源。

| 未测项 | 边界 | 如果忽略 | 应当怎么做 |
| --- | --- | --- | --- |
| AWS API 延迟 | 0 次调用 | 你会引用一个虚假的区域 p99 | 把本地数字标成本地 |
| NLB 一跳 | 仅模板 | 你会藏起均衡器时间 | 加上 NLB 之前先给它计时 |
| PutRecords 往返 | 0 次调用 | 你会把按速率发送的时钟当成服务时间 | 把 4949483300 ns 标成本地 |
| Lambda 时长 | 桩未被调用 | 你会把 449800 纳秒当成 Lambda | 调用时长保持 MISSING |
| 187 个分片 | 只有在你保留这次快速排空时 | 你会藏起每小时 2.805000 USD | 在一个分片上放慢速率，或为 187 个分片付费 |
| 交易场所 | 没有订单套接字 | 你可能会编造一笔成交 | 不发送订单 |
| 重新计时 | samples 文件才是锁 | 你会和文章对不上 | 运行 replay，不要用新时钟 |

在这次锁定运行里，本地 TCP 是对的选择，p99 是 229200 纳秒。拿它去引用区域、NLB 或 Lambda 调用是错的。这三段时间保持 MISSING，直到一次已部署的测试把它们记下来。

## 清理

这个进程没有创建栈。实测花费是 0 USD。费用文件记下了这 0 USD，以及下面这些 us-east-1 标价。

我没有执行栈删除，因为没有栈 id。部署了模板的读者必须删除自己命名的那个栈。按这些标价，空闲一小时是 0.226548 USD。

```text
aws cloudformation delete-stack --stack-name wide-fanout-lab
```

运行这条命令之前，把 wide-fanout-lab 换成真实的栈名。EC2 角色允许在 results 前缀上执行 s3:PutObject，以及两种日志动作。Lambda 角色只额外加上 secretsmanager:GetSecretValue。

两个角色都不允许 kinesis:PutRecords。风险是分片空转一小时却没有写入方，以及以后每个 tick 都读一次密钥。用 flush 回滚 count 缺口，然后删除你创建的栈。

| 资源 | 删除步骤 | 我如何检查 | 放着一小时的费用 |
| --- | --- | --- | --- |
| CloudFormation 栈 | 用真实名称 delete-stack | 0 次 API 调用，没有栈 id | 0.226548 USD，不含 gp3 那一行 |
| Amazon EC2 c7i.xlarge | 随栈一起删除 | 没有实例 id | **0.178500 USD** |
| 根盘 gp3，8 GB | 随实例一起删除 | 容量写在模板里 | 0.000877 USD |
| 为快速排空准备的 187 个分片 | 不要为了复制本地速率而启动它们 | 排空是每秒 186939.6 | 2.805000 USD |
| Elastic Load Balancing | 随栈一起删除 | NLB 未创建 | 0.022500 USD，LCU 为 0 |
| Amazon Kinesis Data Streams | 随栈一起删除 | 未授予 PutRecords | 每个分片 0.015000 USD |
| AWS PrivateLink | 随栈一起删除 | 没有发送数据包 | 一个可用区 0.010000 USD |
| AWS Secrets Manager | 随栈一起删除 | 密钥未被读取 | 月费 0.40 中的 0.000548 USD |
| 一本账本，如果被调用 | 不要让路由一直开着 | 这里是 0 次调用 | 密钥 0.025000 加上 PUT 0.000070 |
| Amazon S3 网关 | 随栈一起删除 | 未执行 PUT | 0 USD |
| 本地样本 | 保留 samples 文件 | replay 必须找到它 | 0 USD |

读者自己的栈仍然需要 delete-stack，否则实例、NLB 和分片会按上面的小时费用计费。我检查这个进程时是 0 次 API 调用，也没有栈 id。samples 文件留着，因为 replay 是那把锁。

## 结论

当一个 tick 必须尽快到达 8 个本地 worker 时，用 TCP。pass 2 的 p99 是 229200 纳秒，读取器保留了 5000，告警保持 OK。replay 会从 samples 文件复现这个 p99。

每一个会留下余数的 count 都要 flush。没有那次调用时，count 400 在 5000 条里丢掉 200 条，读取器触发 ALARM。有那次调用时，读取器返回 OK。

只有在这个 count 能整除账本、而且你可能会忘记 flush 时，才用 count 500 或 count 100。在 5000 个 tick 上，两者在 flush 关闭时都丢失 0。在 4999 个 tick 上，count 500 在 4999 条里丢失 499 条。

不要把每秒 186939.6 个 tick 说成分片速率。它是记录上限的 186.9 倍。不要把 449800 纳秒说成 Lambda。这里的花费是 0 USD。

| 选择 | 何时使用 | 何时不用 | 收益 | 成本 | 主要风险 |
| --- | --- | --- | --- | --- | --- |
| **TCP 扇出** | 你需要一台主机上的短驻留 | 你需要区域或 NLB 的数字 | p99 229200 纳秒，保留 5000，告警 OK | 这里 0 USD | 把本地纳秒数说成 AWS |
| count 500 或 100 | 这个 count 能整除账本 | 账本留下余数 | 能整除时丢失 0 个 tick | 这里 0 USD | **如果跳过 flush，4999 条里丢失 499 条** |
| count 400 | 你已经在退出时 flush | flush 可能会被跳过 | 如果 flush，排空很快 | 这里 0 USD | **200 个 tick 和 ALARM** |
| HTTP HMAC | 你需要带签名的检查 | 你需要最快的 p99 | 0 次拒绝，8 次错误调用得到 401 | 这里 0 USD | 密钥读取并未调用 |

这次实验选 TCP，因为 p99 是 229200 纳秒，而且读取器保留了 5000。不能整除账本的 count 要 flush。先对样本做 replay，再去引用另一套新时钟上的任何纳秒数。
