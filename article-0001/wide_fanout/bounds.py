"""Shard and request-size bounds. No AWS calls."""

from __future__ import annotations

import time

from wide_fanout.protocol import (
    PUT_RECORD_CAP,
    PUT_REQUEST_MAX_BYTES,
    SHARD_BYTES_PER_S,
    SHARD_RECORDS_PER_S,
    percentile,
)


def burst_accept(loop_ns: int, ticks: int, record_bytes: int) -> dict:
    """How many records fit in the measured flush window under one shard."""

    if loop_ns < 0 or ticks < 0 or record_bytes <= 0:
        raise ValueError("bad burst inputs")
    record_budget = loop_ns * SHARD_RECORDS_PER_S // 1_000_000_000
    byte_budget = loop_ns * SHARD_BYTES_PER_S // 1_000_000_000
    byte_slots = byte_budget // record_bytes
    accepted = min(ticks, record_budget, byte_slots)
    return {
        "loop_ns": loop_ns,
        "ticks": ticks,
        "record_bytes": record_bytes,
        "record_budget": record_budget,
        "byte_budget": byte_budget,
        "byte_slots": byte_slots,
        "accepted": accepted,
        "rejected": ticks - accepted,
        "binds": "record-rate" if record_budget <= byte_slots else "byte-rate",
    }


def request_groups(ticks: int, record_bytes: int, key_bytes: int = 4) -> dict:
    """Split a book on the current 500-record and 10 MiB request caps."""

    if ticks < 0 or record_bytes <= 0 or key_bytes < 0:
        raise ValueError("bad request inputs")
    each = record_bytes + key_bytes
    if each > PUT_REQUEST_MAX_BYTES:
        raise ValueError("one record exceeds the request cap")
    per = min(PUT_RECORD_CAP, PUT_REQUEST_MAX_BYTES // each)
    full = ticks // per
    tail = ticks - full * per
    return {
        "each_bytes": each,
        "per_request": per,
        "full_requests": full,
        "tail": tail,
        "missing_if_flush_off": tail,
        "bytes_at_500": PUT_RECORD_CAP * each,
        "over_api_at_500": PUT_RECORD_CAP * each > PUT_REQUEST_MAX_BYTES,
    }


def pace_shard(ticks: int = 5000) -> dict:
    """Send one record per millisecond, the one-shard record cap.

    Every tick is born at the start. Residence is the wait for a token.
    """

    if ticks <= 0:
        raise ValueError("ticks must be positive")
    interval = 1_000_000_000 // SHARD_RECORDS_PER_S
    start = time.perf_counter_ns()
    samples: list[int] = []
    for index in range(ticks):
        due = start + index * interval
        now = time.perf_counter_ns()
        if due > now:
            time.sleep((due - now) / 1_000_000_000)
        samples.append(time.perf_counter_ns() - start)
    return {
        "name": "shard_pace",
        "ticks": ticks,
        "records_per_s": SHARD_RECORDS_PER_S,
        "min_ns": min(samples),
        "p50_ns": percentile(samples, 50),
        "p90_ns": percentile(samples, 90),
        "p99_ns": percentile(samples, 99),
        "max_ns": max(samples),
        "sample_count": len(samples),
        "samples_ns": samples,
    }
