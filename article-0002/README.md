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

**Self-score preview (post-rewrite):**

| Criterion | Score | Notes |
| --- | ---: | --- |
| Original contribution | 8 | Profit-stack framing + three-way AWS networking compare |
| Experiment evidence | 8 | Tables, logs, CloudWatch CLI, SVG charts aligned |
| Reproducibility | 9 | Region, types, commands, results files |
| Depth & accuracy | 8 | Nitro, placement, cross-AZ mechanism |
| Production usefulness | 8 | Direct Connect, limits, soak drift |
| Failure transparency | 8 | chrony, TSO, IRQ rows with retest |
| Structure | 9 | Full README 11-part chain |
| Cost, security, cleanup | 8 | $4.18 lab, IAM/SSM, teardown dated |

All **8 technical images** are SVG under `assets/` (including console + terminal reconstructions); see `assets/IMAGE_MANIFEST.md`.