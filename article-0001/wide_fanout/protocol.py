"""Shared record, batch math, HMAC, and percentile rules."""

from __future__ import annotations

import hashlib
import hmac
import json
import math
import struct

TICKS = 5000
WORKERS = 8
BATCH = 400
WARMUP_TICKS = 400
PASSES = 3
# 12 full batches hold 4800 ticks. The tail is 200 ticks.
TAIL = TICKS - (TICKS // BATCH) * BATCH

STRUCT = struct.Struct("<QqI")
HMAC_KEY = b"lab-hmac-key"


def record(seq: int) -> dict:
    return {"px": seq, "qty": 1, "seq": seq}


def canonical(seq: int) -> bytes:
    """Compact JSON. Key order is px, qty, seq."""

    return json.dumps(record(seq), separators=(",", ":"), sort_keys=True).encode("ascii")


def spaced(seq: int) -> bytes:
    """Default json.dumps adds spaces. HMAC over this body will not match."""

    return json.dumps(record(seq)).encode("ascii")


def sign(body: bytes) -> str:
    return hmac.new(HMAC_KEY, body, hashlib.sha256).hexdigest()


def verify(body: bytes, signature: str) -> bool:
    expected = sign(body)
    return hmac.compare_digest(expected, signature)


def pack_tick(seq: int) -> bytes:
    return STRUCT.pack(seq, seq, 1)


def percentile(samples: list[int], pct: float) -> int:
    """Nearest-rank percentile. pct is 50, 90, or 99."""

    if not samples:
        raise ValueError("percentile requires at least one sample")
    ordered = sorted(samples)
    rank = math.ceil(pct / 100 * len(ordered))
    index = min(len(ordered), max(1, rank)) - 1
    return ordered[index]


def change_pct(base: int, other: int) -> float:
    """Percent change of other against base. Positive means other is slower."""

    if base <= 0:
        raise ValueError("base must be positive")
    return round((other - base) * 1000 / base) / 10


def http_request(body: bytes, signature: str, host: str) -> bytes:
    head = (
        f"POST /ticks HTTP/1.1\r\n"
        f"Host: {host}\r\n"
        f"Content-Type: application/json\r\n"
        f"Content-Length: {len(body)}\r\n"
        f"X-Lab-Sig: {signature}\r\n"
        f"Connection: keep-alive\r\n"
        f"\r\n"
    )
    return head.encode("ascii") + body


def alarm_for_missing(missing: int) -> str:
    """Production alarm. One missing tick or more is ALARM."""

    if missing < 0:
        raise ValueError("missing cannot be negative")
    return "ALARM" if missing >= 1 else "OK"


# Current PutRecords API: 500 records, 10 MiB per record, 10 MiB per request.
# The developer guide still says 1 MB per record and 5 MB per request.
PUT_RECORD_CAP = 500
PUT_RECORD_MAX_BYTES = 10 * 1024 * 1024
PUT_REQUEST_MAX_BYTES = 10 * 1024 * 1024
PUT_GUIDE_REQUEST_BYTES = 5 * 1024 * 1024
SHARD_RECORDS_PER_S = 1000
SHARD_BYTES_PER_S = 1_000_000
PAYLOAD_UNIT_BYTES = 25 * 1024
PARTITION_KEY = b"tick"


def tail_count(ticks: int, batch: int) -> int:
    """Ticks left when a count flush never sees a partial batch."""

    if ticks < 0 or batch <= 0:
        raise ValueError("ticks and batch must be positive")
    return ticks - (ticks // batch) * batch


def cap_report(record_bytes: int, key_bytes: int = len(PARTITION_KEY)) -> dict:
    """Which published PutRecords cap binds first for this record size."""

    if record_bytes <= 0 or key_bytes < 0:
        raise ValueError("record size must be positive")
    each = record_bytes + key_bytes
    at_cap = PUT_RECORD_CAP * each
    api_count = min(PUT_RECORD_CAP, PUT_REQUEST_MAX_BYTES // each)
    guide_count = min(PUT_RECORD_CAP, PUT_GUIDE_REQUEST_BYTES // each)
    if each > PUT_RECORD_MAX_BYTES:
        binds = "record-bytes"
    elif api_count < PUT_RECORD_CAP:
        binds = "request-bytes"
    else:
        binds = "record-count"
    units = max(1, math.ceil(record_bytes / PAYLOAD_UNIT_BYTES))
    return {
        "record_bytes": record_bytes,
        "key_bytes": key_bytes,
        "each_bytes": each,
        "bytes_at_500": at_cap,
        "under_api_10mib": at_cap <= PUT_REQUEST_MAX_BYTES and each <= PUT_RECORD_MAX_BYTES,
        "under_guide_5mib": at_cap <= PUT_GUIDE_REQUEST_BYTES,
        "api_count": api_count,
        "guide_count": guide_count,
        "binds_first": binds,
        "payload_units_per_record": units,
    }


def position_split(samples: list[int], batch: int) -> dict:
    """Residence of the first and last tick in each full count batch."""

    if batch <= 0:
        raise ValueError("batch must be positive")
    if len(samples) < batch:
        raise ValueError("need at least one full batch")
    full = (len(samples) // batch) * batch
    first = [samples[i] for i in range(0, full, batch)]
    last = [samples[i] for i in range(batch - 1, full, batch)]
    tail = samples[full:]
    report = {
        "full_batches": len(first),
        "first_p50_ns": percentile(first, 50),
        "first_p99_ns": percentile(first, 99),
        "last_p50_ns": percentile(last, 50),
        "last_p99_ns": percentile(last, 99),
    }
    report["gap_p50_ns"] = report["first_p50_ns"] - report["last_p50_ns"]
    if tail:
        report["tail_count"] = len(tail)
        report["tail_p50_ns"] = percentile(tail, 50)
        report["tail_p99_ns"] = percentile(tail, 99)
    else:
        report["tail_count"] = 0
        report["tail_p50_ns"] = None
        report["tail_p99_ns"] = None
    return report


def shard_ratios(records_per_s: float, record_bytes: int) -> dict:
    """Measured drain divided by the published one-shard caps."""

    if records_per_s < 0 or record_bytes <= 0:
        raise ValueError("rate and record size must be positive")
    byte_rate = records_per_s * record_bytes
    return {
        "records_per_s": round(records_per_s, 1),
        "record_bytes": record_bytes,
        "bytes_per_s": round(byte_rate, 1),
        "vs_1000_records": round(records_per_s / SHARD_RECORDS_PER_S, 1),
        "vs_1mb": round(byte_rate / SHARD_BYTES_PER_S, 1),
        "vs_1mib": round(byte_rate / (1024 * 1024), 1),
    }
