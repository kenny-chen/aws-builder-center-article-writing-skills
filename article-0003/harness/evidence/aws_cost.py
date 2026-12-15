from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any


def fetch_tagged_usd(
    ce_client: Any,
    *,
    tag_key: str,
    tag_value: str,
    started_at_ms: int,
    stopped_at_ms: int,
    region_filter: str | None = None,
) -> dict[str, Any]:
    """Cost Explorer UnblendedCost for the job window (end times padded by 1 hour)."""
    start_dt = datetime.fromtimestamp(started_at_ms / 1000, tz=timezone.utc).date()
    stop_dt = datetime.fromtimestamp(stopped_at_ms / 1000, tz=timezone.utc).date()
    start = start_dt.isoformat()
    # Cost Explorer End is exclusive; include the stop day.
    stop = (stop_dt + timedelta(days=1)).isoformat()

    filt: dict[str, Any] = {
        "And": [
            {"Tags": {"Key": tag_key, "Values": [tag_value]}},
        ]
    }
    if region_filter:
        filt["And"].append({"Dimensions": {"Key": "REGION", "Values": [region_filter]}})

    resp = ce_client.get_cost_and_usage(
        TimePeriod={"Start": start, "End": stop},
        Granularity="DAILY",
        Metrics=["UnblendedCost"],
        Filter=filt,
    )
    total = 0.0
    for row in resp.get("ResultsByTime") or []:
        amount = row.get("Total", {}).get("UnblendedCost", {}).get("Amount")
        if amount is not None:
            total += float(amount)
    return {
        "tag_key": tag_key,
        "tag_value": tag_value,
        "time_start": start,
        "time_end": stop,
        "unblended_usd": round(total, 4),
        "raw_result_count": len(resp.get("ResultsByTime") or []),
    }