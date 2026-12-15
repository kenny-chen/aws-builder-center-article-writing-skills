# AWS Community Builder 高分技术文章写作技能

![AWS Community Builders](assets/banner.svg)

## 核心结论

1. 评分标准： 优先做好「*原创贡献、实测证据、可复现性*」，再补足技术深度、生产价值、失败取舍及成本安全。

2. 写作结构： 按「*问题、构建、验证、结果、失败、限制、清理、结论*」组织完整证据链。

3. 选题角度： 聚焦一个「*窄而真实的技术难题*」，通过方案对比、边界测试或异常实验产出新发现。

4. 字数与文风： 每篇正文约 *5,000 个英文单词*，达到 Flesch-Kincaid Grade 8；平均每句不超过 10 个单词，每段约 30 个单词，主动语态达到 95 %以上。

5. 图片： 每篇准备 *8 张高信息量技术图片*，包括 2 张 AWS 架构或技术图、1 张自研 DevTool UI 截图、2 张终端或代码输出截图，以及 3 张结果图表。

6. 技术深度：每篇使用 *12 种AWS服务*和 *15 种其他技术*，集中讲透 4 个核心服务。

7. 表格：每篇使用 *11 张高信息量表格*。优先展示方案差异、测试条件、实测结果、失败原因、限制和最终决策。

[AWS Community Builders Speed Run 2 Winners](https://builder.aws.com/content/3Mc0aUdLmACiQSYCYfRCBaxkm4Y/aws-community-builders-speed-run-2-winners)

---

## 一、原创贡献、实测证据和可复现性决定文章得分

> 建议：优先投入**原创贡献、实测证据和可复现性**，这三项合计占54%；再补充技术原理、生产价值、失败取舍、清晰结构及成本安全证据。

| 评分标准 | 权重 | 判断重点 |
| --- | --- | --- |
| ① 原创技术贡献 | 20% | 解决少见问题；是否提出新架构、方法或发现 |
| ② 实验与数据证据 | 18% | 有实测、基准、延迟数据、多轮实验或攻击测试 |
| ③ 可复现程度 | 16% | 提供代码、Terraform IaC、CI/CD、命令、配置、验证及清理步骤 |
| ④ 技术深度与准确度 | 14% | 解释底层机制、边界条件及原因，而非只写操作步骤 |
| ⑤ 生产环境实用性 | 12% | 用于真实系统；是否考虑扩展、安全、可靠性与运维 |
| ⑥ 失败与取舍透明度 | 8% | 记录失败、限制、替代方案和“为什么不用其他方案” |
| ⑦ 文章结构与表达 | 7% | 问题、架构、实施、验证及结论是否清楚连贯 |
| ⑧ 成本、安全与清理完整度 | 5% | 说明费用、安全风险、权限、资源清理和生产检查表 |

评分公式：每项按 0–10分。总分 = Σ（单项分 ÷ 10 × 权重）

---

## 二、高质量技术文章从难题出发，用实测证据得出明确结论

> 建议：假设方案已在真实 AWS 环境中完成构建和测试，并取得 AWS 服务返回数据、运行日志和测试结果。文章不得使用模拟数据，也不得将未经执行的代码描述为实测结果。

> 建议：按**问题、构建、验证、结果、失败、限制、清理、结论**的证据链组织文章。将 55% 的篇幅用于实施、验证和实测结果。确保每个核心结论都有代码、日志、表格或实测数据支持。

| # | 结构 | 建议字数（占比） | 写作重点 | 建议图片 | 图片要证明什么 | 建议表格 | 表格要证明什么 |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| 1 | 标题 | 12 字（不计入正文） | 具体技术 + 实际挑战 + 可量化证据 |  |  |  |  |
| 2 | 开场 | 350 字（7%） | 真实问题、影响、现有方法不足 | Terminal / code output screenshot：错误日志、失败请求、异常延迟或安全测试输出 | 证明问题真实存在，并以原始错误或测试输出显示实际影响 | 问题影响表：错误率、延迟、失败次数或风险等级 | 量化问题规模，说明为什么值得解决 |
| 3 | 快速结论 | 200 字（4%） | 先给出核心发现、关键数字和建议 |  |  | 核心结果摘要表：基准值、优化值、差异和最终建议 | 让读者快速看到主要发现和决定性数字 |
| 4 | What You Will Build | 300 字（6%） | 最终架构、组件、数据流和预期成果 | AWS architecture / technical diagram：AWS 服务、网络边界、请求路径、数据流和测试点 | 证明系统如何工作、组件如何连接，以及实验在哪里进行 | 组件清单：服务、角色、输入、输出和配置 | 说明每个组件为何存在，以及它在架构中的职责 |
| 5 | 设计选择 | 500 字（10%） | 比较替代方案，说明为什么选择当前方案 | Result chart：使用 Bar chart 或 scatter plot 比较延迟、成本、复杂度、安全或限制 | 量化不同方案的差异，证明选择当前方案的原因和实际取舍 | 方案对比表：延迟、成本、复杂度、安全、扩展性和限制 | 用统一标准证明当前方案优于替代方案 |
| 6 | 实施步骤 | 1,400 字（28%） | 命令、代码、Terraform IaC、CI/CD 流水线、配置和关键技术原理 | Custom DevTool UI screenshot：资源配置、部署状态、服务状态或查询结果 | 证明自研 DevTool 的功能、配置和实际运行状态与文章描述一致 | 配置参数表：资源、区域、实例类型、版本、权限和关键参数 | 固定复现条件，避免读者遗漏关键配置 |
| 7 | 验证方法 | 600 字（12%） | 测试环境、测试条件、指标和验证命令 | AWS architecture / technical diagram：测试路径、并发数、请求频率、测量点和指标来源 | 证明测试流程、测量位置和条件一致，使实验公平、可重复且可信 | 验证标准表：测试项目、测试条件、运行次数、指标和通过条件 | 证明实验使用统一条件，并定义如何判断成功 |
| 8 | 测量结果 | 750 字（15%） | 实测数据、基准对比、图表和结果解释 | Result chart：明确使用 Bar chart、line chart、stacked bar chart、timeline chart、area chart 或 scatter plot | 量化延迟、吞吐量、错误率、成本、覆盖率或方案差异，直接支持核心结论 | 实测结果表：Median、p90、p99、吞吐量、错误数、成本和变化率 | 用精确数据比较方案，并量化性能、可靠性或成本差异 |
| 9 | 失败与修正 | 350 字（7%） | 失败方法、错误证据、根因和修改结果 | Terminal / code output screenshot：错误输出、修复命令和重新测试结果 | 证明实验真实执行，失败原因已找到，并通过原始输出和重新测试确认修复 | 成功／失败矩阵：场景、预期结果、实际结果、根因和修正结果 | 证明失败不是被隐藏，而是经过定位、修正和重新验证 |
| 10 | 限制 | 250 字（5%） | 未测试范围、适用边界和生产风险 | Result chart：使用 Bar chart、timeline chart 或 scatter plot 显示适用边界、未测试范围或风险变化 | 量化结论的适用边界，并显示风险在不同条件下如何变化 | 限制表：未测试场景、边界条件、潜在影响和缓解方法 | 清楚说明结论适用于什么条件，以及不能覆盖什么 |
| 11 | Clean Up | 150 字（3%） | 删除资源、检查残留和避免继续收费 |  |  | 清理检查表：资源名称、删除命令、验证方法和潜在费用 | 证明所有资源已经删除，不会留下持续费用或安全风险 |
| 12 | Takeaway | 150 字（3%） | 明确说明何时使用、何时不要使用 |  |  | 最终决策表：适用场景、不适用场景、收益、成本和主要风险 | 帮助读者根据实际条件快速决定是否采用该方案 |
|  | **正文合计** | **5,000 字（100%）** | **最高排名文章的建议目标** | **约 8 张高信息量技术图片：AWS architecture / technical diagram、Custom DevTool UI screenshot、Terminal / code output screenshot、Result chart** | **形成“架构、实施、验证、结果”的视觉证据链** | **约 11 张高信息量表格** | **压缩证据并支持快速比较** |

---

## 三、难题角度切入，用多种实验角度产出独特发现

> 建议： 从**同题多方案比较、安全边界实测、新功能深度落地、非传统用途创新、真实业务问题驱动**中选择一个窄题目，通过对照实验和失败测试得出可复现的技术结论。

| # | 文章标题 | 选题角度 | 选题独特之处 |
| --- | --- | --- | --- |
| 1 | How to connect ECS services across VPCs so traffic moves to new tasks: nine paths measured during scaling and deployments | 架构方案横向评测 | 比较 9 条连接路径，并测试扩缩容、滚动部署和 HTTP keep-alive 对流量切换的影响 |
| 2 | Run an iperf2 server on a Lambda MicroVM, with Proxylity UDP Gateway | 非常规技术实验 | 把“按需休眠的 MicroVM”变成网络测速服务器，重点研究状态、时间口径和测量正确性 |
| 3 | Put Your MCP Servers Behind CloudFront and WAF Before Someone Else Finds Them | AI 基础设施安全攻防 | 不只部署，还实际运行 4 类攻击，说明边缘防护能拦什么、不能拦什么 |
| 4 | Spark 4.3 on Amazon EMR: Custom Data Source and Auto CDC | 新功能端到端落地 | 使用 Formula 1 数据构建四层数据管道，重点是零 staging、REST API ingestion 和 CDK 部署 |
| 5 | 4D Geospatial Search with DynamoDB Vectors | 旧能力的新用法 | 不把向量搜索用于文本，而用于包含时间维度的飞行轨迹和空间查询 |
| 6 | Streaming Amazon Bedrock tokens from a Kotlin Lambda as Server-Sent Events | 语言和运行时集成难题 | 聚焦 Kotlin、Lambda、Server-Sent Events 与生成式 AI 流式响应的组合 |
| 7 | Building AWS Nitro Sandboxes with Terraform: Hardware-Isolated Containers on Amazon EKS Auto Mode | 强隔离与机密计算 | 使用 Terraform 部署，在 MicroVM 内运行容器，并验证加密镜像只在通过 attestation 的环境中解密 |
| 8 | What's Around This House? Querying OpenStreetMap with SQL on AWS | 把复杂数据变成分析师可用 SQL | 将约 1 GB 地图数据转换为 Parquet，让分析师直接回答“这间房附近有什么” |
| 9 | When a flood alert is issued, serve one small emergency page on every URL: CloudFront KeyValueStore, a template, and an AI agent kept off the critical path | 灾难场景与韧性设计 | 以公共安全为故事背景，测量页面切换时间；AI Agent 被刻意移出关键路径 |
| 10 | Lambda MicroVM Sandbox Test: Credentials, Fork Bombs, and Snapshot State | 红队式边界验证 | 以 root 执行凭证访问、fork bomb 和 snapshot-state 测试，直接验证安全边界 |

---

## 四、高质量技术文章多为四千至五千字，重点是实证深度

> 建议：每篇正文约 5,000 个英文单词。Flesch-Kincaid 保持 Grade 8。平均每句不超过 10 个单词，可用逻辑连接词来表达思维链。每段 30 个单词，通常包含 3 句。主动语态达到 95%。每个核心结论都有数字、图表、日志和原始证据支持。

![平均句长（左，上限 10 词）与平均段长（右，目标 30 词）](assets/sentence-paragraph-length.svg)

| # | 文章标题 | 约字数 | 结构类型 | Flesch-Kincaid Grade | 平均句长 | 平均段长 | 主动语态 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | How to connect ECS services across VPCs so traffic moves to new tasks: nine paths measured during scaling and deployments | 4,406 | 对比实验型 | 7.9 | 17.3 词 | 50.0 词 | 85.6% |
| 2 | Run an iperf2 server on a Lambda MicroVM, with Proxylity UDP Gateway | 5,490 | 完整教程型 | 7.3 | 14.3 词 | 28.4 词 | 85.0% |
| 3 | Put Your MCP Servers Behind CloudFront and WAF Before Someone Else Finds Them | 4,901 | 安全实战型 | 6.5 | 12.3 词 | 26.0 词 | 96.1% |
| 4 | Spark 4.3 on Amazon EMR: Custom Data Source and Auto CDC | 5,274 | 分阶段技术教程 | 6.6 | 14.7 词 | 32.0 词 | 88.6% |
| 5 | 4D Geospatial Search with DynamoDB Vectors | 2,120 | 技术原型／概念验证 | 7.5 | 13.2 词 | 28.2 词 | 87.3% |
| 6 | Streaming Amazon Bedrock tokens from a Kotlin Lambda as Server-Sent Events | 2,696 | 问题解决／技术探索 | 10.0 | 17.0 词 | 36.2 词 | 86.3% |
| 7 | Building AWS Nitro Sandboxes with Terraform: Hardware-Isolated Containers on Amazon EKS Auto Mode | 4,901 | 基础设施实战型 | 9.6 | 13.5 词 | 23.8 词 | 86.1% |
| 8 | What's Around This House? Querying OpenStreetMap with SQL on AWS | 4,404 | 业务场景教程 | 11.0 | 18.3 词 | 30.1 词 | 90.5% |
| 9 | When a flood alert is issued, serve one small emergency page on every URL: CloudFront KeyValueStore, a template, and an AI agent kept off the critical path | 3,975 | 事件驱动解决方案 | 7.7 | 14.9 词 | 27.1 词 | 85.2% |
| 10 | Lambda MicroVM Sandbox Test: Credentials, Fork Bombs, and Snapshot State | 2,228 | 安全测试／验证报告 | 10.6 | 16.0 词 | 40.1 词 | 88.1% |
| 平均 | 前十名文章 | | | 8.5 | 15.2 词 | 32.2 词 | 87.9% |

---

## 五、只用四类技术图片建立完整证据链

> 建议：每篇准备 **8 张高信息量技术图片**；所有技术图片（包括架构图、DevTool UI 截图、终端截图和结果图表）必须以 SVG 格式交付；真实截图须保留原始内容，不得伪造或修改证据。只使用四类图片：2 张 AWS 架构或技术图、1 张自研 DevTool UI 截图、2 张终端或代码输出截图，以及 3 张结果图表。Result chart 必须明确指明为 **Bar chart、line chart、stacked bar chart、timeline chart、area chart 或 scatter plot**。

| 图片类型 | 建议数量 | 主要内容 | 要证明什么 |
|---|---:|---|---|
| AWS architecture / technical diagram | 2 | AWS 服务、网络边界、请求路径、数据流、组件关系或测试点 | 系统如何工作，以及实验在哪里进行 |
| Custom DevTool UI screenshot | 1 | 自研 DevTool UI 的配置、运行状态、查询结果、监控界面或应用输出 | 自研 DevTool 功能正常，界面与实际运行结果一致 |
| Terminal / code output screenshot | 2 | AWS CLI、测试命令、日志、错误信息、验证结果或清理结果 | 实验真实执行，成功、失败和修正结果均有原始证据 |
| Result chart | 3 | Bar chart、line chart、stacked bar chart、timeline chart、area chart 或 scatter plot | 量化延迟、吞吐量、错误率、成本、覆盖率及方案差异 |
| **合计** | **8** | | **形成“架构、实施、验证、结果”的视觉证据链** |

四类图片应遵守以下原则：

- **架构图解释系统**：使用 SVG 格式；标明 AWS 服务、数据流、网络边界和测试位置，不要只排列服务图标。
- **UI 截图证明状态**：以 SVG 格式交付；使用自研 DevTool UI，保留工具名称、关键配置和实际结果，裁掉浏览器标签、账户编号及无关空白。
- **终端截图保留原始证据**：以 SVG 格式交付；显示执行命令、关键输出、错误信息和时间；隐藏访问密钥、账户编号及其他敏感信息。
- **结果图表支持结论**：使用 SVG 格式；必须明确指明为 Bar chart、line chart、stacked bar chart、timeline chart、area chart 或 scatter plot，所有 Result chart 必须有清晰标注的 X 轴和 Y 轴，写明轴名称、刻度与单位，并注明标题、样本量和统计口径。
- **每张图只回答一个问题**：图片之后立即说明观察结果、数字差异及最终结论。
- **不要使用装饰图片**：作者头像、普通文章封面和无数据支持的概念插图不计入技术图片。

---

## 六、高质量技术文章以云服务与技术术语体现专业深度

> 建议：每篇使用 12 种AWS服务和 15 种其他技术，集中讲透 4 个核心服务；所有技术名词都必须参与架构、实验或结果验证，避免无关术语堆砌。

![AWS 服务次数（左，平均 108.5）与种类（右，平均 10.2）](assets/aws-service-count-kind.svg)

| # | AWS 服务：次数 / 种类 | 其他技术：次数 / 种类 | 所有 AWS 服务 | 所有其他技术 |
|---|---:|---:|---|---|
| 1 | 183 / 13 | 42 / 5 | Elastic Load Balancing 36；Amazon VPC 33；Amazon ECS 30；ECS Service Connect 24；AWS Cloud Map 20；Amazon VPC Lattice 17；AWS PrivateLink 13；Amazon Route 53 3；Amazon EC2 2；AWS App Mesh 2；Amazon EKS 1；AWS Fargate 1；AWS Network Firewall 1 | HTTP 23；DNS 12；TCP 4；GitHub 2；TLS 1 |
| 2 | 37 / 7 | 175 / 12 | AWS Lambda 28；AWS CloudFormation 3；Amazon VPC 2；Amazon EC2 1；AWS IAM 1；Amazon CloudWatch 1；AWS CLI 1 | MicroVM 62；iperf2 45；UDP 24；Proxylity 14；HTTP 11；Linux 5；JSON 5；Bash 4；TCP 2；Python 1；GitHub 1；curl 1 |
| 3 | 175 / 11 | 163 / 17 | Amazon CloudFront 46；AWS WAF 45；AWS AgentCore 39；AWS CDK 14；Elastic Load Balancing 9；Amazon Bedrock 8；Amazon S3 5；Amazon VPC 3；AWS Lambda 2；AWS IAM 2；Amazon CloudWatch 2 | MCP 67；HTTP 30；JSON 23；Python 11；OAuth 6；SQL 5；curl 4；JWT 3；TLS 3；DNS 2；OpenAPI 2；GitHub 1；YAML 1；Docker 1；REST API 1；Bash 1；Git 1 |
| 4 | 112 / 11 | 196 / 15 | Amazon EMR 41；Amazon S3 18；AWS Glue 17；Amazon VPC 9；Amazon Athena 6；AWS IAM 6；Amazon ECR 5；AWS CDK 5；Amazon CloudWatch 2；AWS Lambda 2；Amazon EC2 1 | Apache Spark 119；Python 18；CDC 16；Apache Iceberg 16；SQL 6；JSON 4；Parquet 3；Docker 3；GitHub 2；Jupyter 2；PyArrow 2；Delta Lake 1；YAML 1；Git 1；HTTP 1 |
| 5 | 44 / 7 | 13 / 7 | Amazon DynamoDB 27；AWS CDK 9；AWS Lambda 4；Amazon API Gateway 1；AWS IAM 1；Amazon CloudWatch 1；Amazon S3 1 | HTTP 3；GitHub 2；Vector Search 2；curl 2；Git 2；PostgreSQL 1；React 1 |
| 6 | 73 / 5 | 66 / 7 | AWS Lambda 46；Amazon API Gateway 13；Amazon Bedrock 11；Amazon S3 2；AWS IAM 1 | Server-Sent Events 21；Java 18；HTTP 13；Kotlin 7；GitHub 3；curl 3；JSON 1 |
| 7 | 166 / 13 | 113 / 14 | Amazon EKS 58；AWS KMS 52；AWS IAM 26；Amazon VPC 9；Amazon ECR 7；Amazon S3 4；Amazon CloudWatch 3；Amazon EC2 2；AWS Lambda 1；AWS CloudFormation 1；AWS CLI 1；AWS Systems Manager 1；AWS Secrets Manager 1 | Terraform 57；YAML 18；Kubernetes 16；HTTP 6；MicroVM 3；GitHub 3；Docker 2；JSON 2；Linux 1；Python 1；Bash 1；TLS 1；Git 1；curl 1 |
| 8 | 146 / 15 | 145 / 12 | Amazon S3 34；Amazon Athena 28；AWS Fargate 24；Amazon ECR 18；Amazon VPC 9；Amazon EC2 7；Amazon EventBridge 7；AWS Glue 6；AWS Lambda 3；Amazon CloudWatch 3；AWS IAM 2；AWS Step Functions 1；Amazon SNS 1；Amazon SQS 1；Amazon Route 53 1 | OpenStreetMap 48；Parquet 28；SQL 23；JSON 20；Terraform 9；Docker 4；Python 3；GeoParquet 3；GeoJSON 2；HTTP 2；GitHub 2；curl 1 |
| 9 | 118 / 14 | 29 / 7 | Amazon CloudFront 22；AWS AgentCore 20；CloudFront KeyValueStore 18；AWS Lambda 17；Amazon Bedrock 11；Amazon S3 9；Amazon EventBridge 7；AWS CDK 6；Amazon API Gateway 2；Amazon CloudWatch 2；AWS IAM 1；Amazon Route 53 1；AWS WAF 1；Amazon SNS 1 | Python 16；JSON 6；HTTP 2；Git 2；GitHub 1；curl 1；REST API 1 |
| 10 | 31 / 6 | 44 / 4 | AWS Lambda 13；Amazon S3 7；AWS IAM 5；Amazon EC2 4；Amazon ECS 1；Amazon CloudWatch 1 | MicroVM 32；HTTP 6；Python 3；Firecrac |
| 平均 | 108.5 / 10.2 | 98.6 / 10.0 | | |

### 七、用表格压缩证据，让读者快速比较并得出结论

建议：每篇使用 **11 张高信息量表格**。优先展示方案差异、测试条件、实测结果、失败原因、限制和最终决策。每张表格只回答一个问题，并在表格后用 3 句话说明关键差异及结论。

| 表格类型 | 建议位置 | 应包含的内容 | 要回答的问题 |
|---|---|---|---|
| 问题影响表 | 开场 | 错误率、延迟、失败次数、成本或风险等级 | 问题有多严重，为什么值得解决？ |
| 核心结果摘要表 | 快速结论 | 基准值、优化值、差异、变化率和最终建议 | 最重要的发现是什么？ |
| 组件清单 | What You Will Build | 服务、角色、输入、输出和配置 | 每个组件为何存在，以及它在架构中承担什么职责？ |
| 配置参数表 | 实施步骤 | 资源、区域、实例类型、版本、权限和关键参数 | 读者需要哪些配置才能准确复现？ |
| 方案对比表 | 设计选择 | 延迟、成本、复杂度、安全、扩展性和限制 | 为什么选择当前方案？ |
| 验证标准表 | 验证方法 | 测试条件、运行次数、指标来源和通过标准 | 测试是否公平、可信且可重复？ |
| 实测结果表 | 测量结果 | Median、p90、p99、吞吐量、错误数、成本和变化率 | 哪个方案表现最好，差异有多大？ |
| 成功／失败矩阵 | 失败与修正 | 场景、预期结果、实际结果、根因和修正结果 | 哪些方法失败，为什么失败？ |
| 限制表 | 限制 | 未测试场景、边界条件、潜在影响和缓解方法 | 结论在哪些条件下不适用？ |
| 清理检查表 | Clean Up | 资源名称、删除命令、验证方法和潜在费用 | 资源是否完全删除？ |
| 最终决策表 | Takeaway | 适用场景、不适用场景、收益、成本和风险 | 读者是否应该采用这个方案？ |

高质量表格应遵守以下原则：

1. **统一比较条件**：不同方案使用相同区域、实例、数据量、并发数和测试时间。
2. **同时显示绝对值和变化率**：例如将 `p99 从 420 ms 降至 180 ms` 与 `下降 57%` 放在一起。
3. **明确单位和统计口径**：标明毫秒、请求数、美元、测试次数，以及 Median、p90 或 p99。
4. **突出决定性数据**：使用粗体标记最佳结果、主要风险或最终选择，但不要整张表加粗。
5. **解释异常值**：不要删除失败结果或不利数据；说明原因、影响和修正方法。
6. **表后立即下结论**：明确写出“哪个方案更好、改善多少、在什么条件下成立”。
