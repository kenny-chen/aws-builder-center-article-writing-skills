"""List-price arithmetic for one us-east-1 hour of the template.

Rates come from the AWS Price List files cited in SOURCES.
This module does not call AWS. Measured spend stays 0.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

# AWS Price List offer files, publication 2026-11-25.
SHARD_HOUR = Decimal("0.015")
PUT_PER_MILLION = Decimal("0.014")
NLB_HOUR = Decimal("0.0225")
NLB_LCU_HOUR = Decimal("0.006")
SECRET_MONTH = Decimal("0.40")
SECRET_PER_10K = Decimal("0.05")
# Linux on-demand c7i.xlarge in us-east-1. Public price-list mirrors on 2026-12-08.
EC2_HOUR = Decimal("0.1785")
# Interface endpoint, per endpoint-hour per AZ. VPC catalog quotes used by the 2026 price notes.
ENDPOINT_HOUR = Decimal("0.01")
# gp3 storage, us-east-1, baseline IOPS included. AWS EBS pricing page example uses 0.08 USD per GB-month.
GP3_GB_MONTH = Decimal("0.08")
ROOT_GB = 8
MONTH_HOURS = Decimal(730)
QUANT = Decimal("0.000001")

SOURCES = [
    "AmazonKinesis us-east-1 offer, publication 2026-11-25: 0.015 USD per shard-hour; 0.014 USD per 1 million PUT payload units",
    "AWSELB us-east-1 offer, publication 2026-11-25: 0.0225 USD per Network Load Balancer-hour; 0.006 USD per LCU-hour",
    "AWSSecretsManager offer, publication 2026-11-25: 0.40 USD per secret-month; 0.05 USD per 10000 API requests",
    "EC2 c7i.xlarge Linux on-demand us-east-1: 0.1785 USD per hour, public price-list mirrors checked 2026-12-08",
    "Interface VPC endpoint us-east-1: 0.01 USD per endpoint-hour per AZ",
    "EBS gp3 us-east-1: 0.08 USD per GB-month, baseline 3000 IOPS and 125 MB/s included",
]


def _money(value: Decimal) -> str:
    return str(value.quantize(QUANT, rounding=ROUND_HALF_UP))


def root_hour(gb: int = ROOT_GB, hours: int = 1) -> dict:
    """gp3 root disk for the template size. Baseline IOPS, so no extra IOPS fee."""

    if gb <= 0 or hours <= 0:
        raise ValueError("gb and hours must be positive")
    month = GP3_GB_MONTH * Decimal(gb)
    hour = month / MONTH_HOURS * Decimal(hours)
    return {
        "gb": gb,
        "volume_type": "gp3",
        "usd_per_gb_month": _money(GP3_GB_MONTH),
        "month_usd": _money(month),
        "hour_usd": _money(hour),
    }


def shards_for_rate(records_per_s: float) -> dict:
    """How many 1000-record shards the measured drain would need."""

    if records_per_s < 0:
        raise ValueError("rate must be positive")
    import math

    count = max(1, math.ceil(records_per_s / 1000))
    hour = SHARD_HOUR * Decimal(count)
    return {"shards": count, "hour_usd": _money(hour), "one_shard_hour_usd": _money(SHARD_HOUR)}


def price_window(ticks: int, hours: int = 1) -> dict:
    """One-hour list price, plus one book of secret reads and PUT units.

    The handler calls GetSecretValue on every invoke. Each small tick is one
    PUT payload unit. This process did not make those calls.
    """

    if ticks < 0 or hours <= 0:
        raise ValueError("ticks and hours must be valid")
    hours_d = Decimal(hours)
    tick_d = Decimal(ticks)
    secret_hour = SECRET_MONTH / MONTH_HOURS * hours_d
    idle_lines = {
        "ec2_c7i_xlarge": EC2_HOUR * hours_d,
        "nlb_hour": NLB_HOUR * hours_d,
        "nlb_lcu_idle": Decimal(0),
        "kinesis_shard": SHARD_HOUR * hours_d,
        "privatelink_one_az": ENDPOINT_HOUR * hours_d,
        "secret_hour_share": secret_hour,
        "s3_gateway_endpoint": Decimal(0),
        "logs_zero_bytes": Decimal(0),
        "lambda_zero_invokes": Decimal(0),
    }
    put_units = tick_d
    put_usd = put_units / Decimal(1_000_000) * PUT_PER_MILLION
    secret_reads = tick_d * SECRET_PER_10K / Decimal(10_000)
    idle = sum(idle_lines.values(), Decimal(0))
    with_book = idle + put_usd + secret_reads
    lines = {key: _money(value) for key, value in idle_lines.items()}
    lines["put_units_one_book"] = _money(put_usd)
    lines["secret_reads_one_book"] = _money(secret_reads)
    return {
        "region": "us-east-1",
        "window_hours": hours,
        "ticks": ticks,
        "measured_usd": "0.000000",
        "aws_api_calls": 0,
        "idle_hour_usd": _money(idle),
        "with_one_book_usd": _money(with_book),
        "put_units": int(put_units),
        "put_units_usd": _money(put_usd),
        "secret_reads": ticks,
        "secret_reads_usd": _money(secret_reads),
        "lines": lines,
        "root_volume_usd": "MISSING",
        "lambda_duration_usd": "MISSING",
        "sources": SOURCES,
    }
