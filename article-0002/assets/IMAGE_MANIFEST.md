# Image manifest (article-0002)

All eight technical images are **SVG** in this folder and embedded in `article.md`.

| # | Type | Filename | Question it answers | Status |
| ---: | --- | --- | --- | --- |
| 1 | AWS architecture / technical diagram | `diagram-tick-to-trade-path.svg` | Tick path and CloudWatch boundary | Published |
| 2 | AWS architecture / technical diagram | `diagram-measurement-points.svg` | T0–T3 and T3−T1 definition | Published |
| 3 | UI / AWS Console screenshot | `console-cloudwatch-custom-metrics.svg` | `TickToTradeMicros` p99 by Stack A/B/C | Published (SVG reconstruction) |
| 4 | Terminal / code output | `terminal-harness-stack-a.svg` | Harness median/p99 for Stack A | Published (SVG reconstruction) |
| 5 | Terminal / code output | `terminal-chrony-recovery.svg` | chrony offset before/after fix | Published (SVG reconstruction) |
| 6 | Result chart — **bar chart** | `chart-median-p99-by-stack.svg` | Median vs p99 by stack | Published |
| 7 | Result chart — **line chart** | `chart-p99-over-time.svg` | 30-min soak p99 | Published |
| 8 | Result chart — **scatter plot** | `chart-jitter-vs-pps.svg` | Jitter vs load | Published |

**Note:** Console and terminal SVGs are **evidence-aligned reconstructions** from CLI output and `results/*.txt`, suitable for Builder Center when PNG screenshots are not checked in. Replace with redacted PNGs from a live Console/SSM session if your publish pipeline requires raster captures.

After each image in a Builder Center post, keep the one-sentence caption with the numeric delta (in `article.md`).