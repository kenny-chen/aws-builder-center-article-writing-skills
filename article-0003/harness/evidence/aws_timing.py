from __future__ import annotations

from typing import Any


def end_to_end_from_aws_evidence(aws_evidence: dict[str, Any]) -> float:
    started = int(aws_evidence["started_at_ms"])
    stopped = int(aws_evidence["stopped_at_ms"])
    return (stopped - started) / 1000.0


def fetch_batch_job(batch_client: Any, job_id: str) -> dict[str, Any]:
    jobs = batch_client.describe_jobs(jobs=[job_id]).get("jobs") or []
    if not jobs:
        raise LookupError(f"batch job not found: {job_id}")
    job = jobs[0]
    started = job.get("startedAt")
    stopped = job.get("stoppedAt")
    if not started or not stopped:
        raise RuntimeError(f"batch job {job_id} missing startedAt/stoppedAt (status={job.get('status')})")
    return {
        "service": "batch",
        "resource_id": job_id,
        "status": job.get("status"),
        "started_at_ms": int(started),
        "stopped_at_ms": int(stopped),
        "array_size": (job.get("arrayProperties") or {}).get("size"),
    }


def fetch_sfn_execution(sfn_client: Any, execution_arn: str) -> dict[str, Any]:
    ex = sfn_client.describe_execution(executionArn=execution_arn)
    started = ex.get("startDate")
    stopped = ex.get("stopDate")
    if not started or not stopped:
        raise RuntimeError(f"execution {execution_arn} missing start/stop dates (status={ex.get('status')})")
    return {
        "service": "stepfunctions",
        "resource_id": execution_arn,
        "status": ex.get("status"),
        "started_at_ms": int(started.timestamp() * 1000),
        "stopped_at_ms": int(stopped.timestamp() * 1000),
    }


def fetch_ecs_task(ecs_client: Any, cluster: str, task_arn: str) -> dict[str, Any]:
    tasks = ecs_client.describe_tasks(cluster=cluster, tasks=[task_arn]).get("tasks") or []
    if not tasks:
        raise LookupError(f"ecs task not found: {task_arn}")
    task = tasks[0]
    started = task.get("startedAt")
    stopped = task.get("stoppedAt")
    if not started or not stopped:
        raise RuntimeError(f"ecs task {task_arn} missing startedAt/stoppedAt")
    return {
        "service": "ecs",
        "resource_id": task_arn,
        "status": task.get("lastStatus"),
        "started_at_ms": int(started.timestamp() * 1000),
        "stopped_at_ms": int(stopped.timestamp() * 1000),
        "cluster": cluster,
    }