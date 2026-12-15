from __future__ import annotations

import argparse
import json
from pathlib import Path

import boto3

from harness.evidence.aws_cost import fetch_tagged_usd
from harness.evidence.aws_timing import (
    end_to_end_from_aws_evidence,
    fetch_batch_job,
    fetch_ecs_task,
    fetch_sfn_execution,
)
from harness.evidence.io_chunks import count_chunk_errors, load_chunk_wall_seconds
from harness.evidence.schema import SCHEMA_VERSION, RunEvidence, evidence_filename


def _resolve_aws_evidence(args: argparse.Namespace) -> dict:
    region = args.region
    if args.batch_job_id:
        client = boto3.client("batch", region_name=region)
        return fetch_batch_job(client, args.batch_job_id)
    if args.sfn_execution_arn:
        client = boto3.client("stepfunctions", region_name=region)
        return fetch_sfn_execution(client, args.sfn_execution_arn)
    if args.ecs_cluster and args.ecs_task_arn:
        client = boto3.client("ecs", region_name=region)
        return fetch_ecs_task(client, args.ecs_cluster, args.ecs_task_arn)
    raise SystemExit("provide --batch-job-id, --sfn-execution-arn, or --ecs-cluster + --ecs-task-arn")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record one lab run from AWS APIs + harness chunk JSONL.")
    parser.add_argument("--stack", choices=["B", "M", "F"], required=True)
    parser.add_argument("--path-count", type=int, choices=[1_000_000, 10_000_000], required=True)
    parser.add_argument("--run-index", type=int, choices=[1, 2, 3], required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--chunk-jsonl", type=Path, required=True, help="Harness chunk timings export")
    parser.add_argument("--raw-dir", type=Path, default=Path("results/raw"))
    parser.add_argument("--harness-log", type=Path, default=None)
    parser.add_argument("--fetch-cost", action="store_true", help="Query Cost Explorer for Project tag")
    parser.add_argument("--cost-tag-key", default="Project")
    parser.add_argument("--cost-tag-value", default="article-0003")
    parser.add_argument("--batch-job-id", default=None)
    parser.add_argument("--sfn-execution-arn", default=None)
    parser.add_argument("--ecs-cluster", default=None)
    parser.add_argument("--ecs-task-arn", default=None)
    args = parser.parse_args(argv)

    aws_evidence = _resolve_aws_evidence(args)
    end_to_end_s = end_to_end_from_aws_evidence(aws_evidence)
    chunk_seconds = load_chunk_wall_seconds(args.chunk_jsonl)
    chunk_errors = count_chunk_errors(args.chunk_jsonl)

    cost_evidence = None
    usd_run = None
    if args.fetch_cost:
        ce = boto3.client("ce", region_name="us-east-1")
        cost_evidence = fetch_tagged_usd(
            ce,
            tag_key=args.cost_tag_key,
            tag_value=args.cost_tag_value,
            started_at_ms=aws_evidence["started_at_ms"],
            stopped_at_ms=aws_evidence["stopped_at_ms"],
            region_filter=args.region,
        )
        usd_run = cost_evidence["unblended_usd"]

    ev = RunEvidence(
        schema_version=SCHEMA_VERSION,
        stack=args.stack,
        path_count=args.path_count,
        run_index=args.run_index,
        run_id=args.run_id,
        region=args.region,
        end_to_end_s=end_to_end_s,
        chunk_wall_seconds=chunk_seconds,
        chunk_errors=chunk_errors,
        usd_run=usd_run,
        aws_evidence=aws_evidence,
        harness_log_path=str(args.harness_log) if args.harness_log else None,
        cost_evidence=cost_evidence,
    )
    ev.validate()

    out_path = args.raw_dir / evidence_filename(args.stack, args.path_count, args.run_index)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(ev.to_json(), encoding="utf-8")
    print(json.dumps({"written": str(out_path), "end_to_end_s": end_to_end_s}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())