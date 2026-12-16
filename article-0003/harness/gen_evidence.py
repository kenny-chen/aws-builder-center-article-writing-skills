from __future__ import annotations

import argparse
import sys
from pathlib import Path

from harness.evidence.build_csv import build_measured_results_csv
from harness.evidence.plot_svg import chart_chunk_timeline, chart_cost_stacked, chart_median_p99_by_stack
from harness.evidence.bind_article import render_article
from harness.evidence.devtool_svg import write_devtool_svg
from harness.evidence.schema import evidence_filename
from harness.evidence.terminal_svg import write_terminal_svg


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build measured-results.csv and chart SVGs from results/raw/*.json (AWS-recorded runs only)."
    )
    parser.add_argument("--raw-dir", type=Path, default=Path("results/raw"))
    parser.add_argument("--csv", type=Path, default=Path("results/measured-results.csv"))
    parser.add_argument("--assets-dir", type=Path, default=Path("assets"))
    parser.add_argument("--timeline-stack", default="B")
    parser.add_argument("--timeline-run-index", type=int, default=1)
    parser.add_argument("--cost-breakdown", type=Path, default=Path("results/cost-breakdown-10m.json"))
    parser.add_argument("--terminal-batch-log", type=Path, default=Path("results/logs/batch-submit.txt"))
    parser.add_argument("--terminal-golden-log", type=Path, default=Path("results/logs/golden-compare.txt"))
    parser.add_argument("--bind-article", action="store_true", help="Rewrite article.md from CSV + manifest")
    parser.add_argument(
        "--article-path",
        type=Path,
        default=Path("article.md"),
    )
    parser.add_argument(
        "--draft-banner",
        default=(
            "We built and measured all three stacks in a live AWS account "
            "(ap-northeast-1). Numbers come from service API timestamps and "
            "logs in `results/raw/*.json`, Cost Explorer tags, and "
            "`results/measured-results.csv`. Rebuild charts with "
            "`python -m harness.gen_evidence`."
        ),
    )
    args = parser.parse_args(argv)

    if not args.raw_dir.is_dir() or not any(args.raw_dir.glob("*.json")):
        print(
            "error: no raw JSON evidence in results/raw. "
            "Run harness.evidence.record_run after each AWS job.",
            file=sys.stderr,
        )
        return 2

    build_measured_results_csv(args.raw_dir, args.csv)
    chart_median_p99_by_stack(args.csv, args.assets_dir / "chart-median-p99-by-stack.svg")
    chart_chunk_timeline(
        args.raw_dir,
        args.assets_dir / "chart-chunk-completion-timeline.svg",
        stack=args.timeline_stack,
        path_count=10_000_000,
        run_index=args.timeline_run_index,
    )
    chart_cost_stacked(
        args.csv,
        args.assets_dir / "chart-cost-per-run-stacked.svg",
        cost_breakdown_path=args.cost_breakdown if args.cost_breakdown.is_file() else None,
    )

    manifest_path = Path("results/lab-manifest.json")
    devtool_evidence = args.raw_dir / evidence_filename(
        args.timeline_stack, 10_000_000, args.timeline_run_index
    )
    if devtool_evidence.is_file():
        write_devtool_svg(
            devtool_evidence,
            manifest_path,
            args.assets_dir / "devtool-scenario-runner.svg",
        )

    if args.terminal_batch_log.is_file():
        write_terminal_svg(
            args.terminal_batch_log,
            args.assets_dir / "terminal-submit-batch-run.svg",
            session_title="ec2-user@article-0003-control - PuTTY",
        )
    if args.terminal_golden_log.is_file():
        write_terminal_svg(
            args.terminal_golden_log,
            args.assets_dir / "terminal-golden-vs-distributed.svg",
            session_title="ec2-user@article-0003-analytics - PuTTY",
        )

    if args.bind_article:
        golden = Path("results/golden-compare.json")
        text = render_article(
            csv_path=args.csv,
            manifest_path=manifest_path,
            golden_path=golden,
            draft_banner=args.draft_banner,
        )
        args.article_path.write_text(text, encoding="utf-8")
        print(f"wrote {args.article_path}")

    print(f"wrote {args.csv} and chart SVGs under {args.assets_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())