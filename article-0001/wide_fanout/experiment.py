"""Write results/runs.json from three local fan-out paths."""

from __future__ import annotations

import hashlib
import json
import platform
import sys
import time
from pathlib import Path

from wide_fanout.measure import run_batch, run_http, run_http_rejects, run_tcp
from wide_fanout.production import read_path
from wide_fanout.pricing import price_window
from wide_fanout.protocol import (
    BATCH,
    PASSES,
    STRUCT,
    TAIL,
    TICKS,
    WARMUP_TICKS,
    WORKERS,
    canonical,
    cap_report,
    change_pct,
    percentile,
    position_split,
    shard_ratios,
    tail_count,
)

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
TEMPLATE = ROOT / "template.yaml"

RESOURCE_TYPES = [
    "AWS::EC2::VPC",
    "AWS::EC2::Subnet",
    "AWS::EC2::SecurityGroup",
    "AWS::EC2::PlacementGroup",
    "AWS::EC2::Instance",
    "AWS::ElasticLoadBalancingV2::LoadBalancer",
    "AWS::ElasticLoadBalancingV2::TargetGroup",
    "AWS::ElasticLoadBalancingV2::Listener",
    "AWS::Kinesis::Stream",
    "AWS::Lambda::Function",
    "AWS::Lambda::Permission",
    "AWS::ApiGatewayV2::Api",
    "AWS::ApiGatewayV2::Integration",
    "AWS::ApiGatewayV2::Route",
    "AWS::ApiGatewayV2::Stage",
    "AWS::IAM::Role",
    "AWS::S3::Bucket",
    "AWS::Logs::LogGroup",
    "AWS::SecretsManager::Secret",
    "AWS::CloudWatch::Alarm",
    "AWS::EC2::VPCEndpoint",
]

SWEEP = (1, 100, 400, 500)


def summarize(result) -> dict:
    samples = result.samples_ns
    row = result.as_dict()
    if samples:
        row.update(
            {
                "min_ns": min(samples),
                "p50_ns": percentile(samples, 50),
                "p90_ns": percentile(samples, 90),
                "p99_ns": percentile(samples, 99),
                "max_ns": max(samples),
                "ticks_per_s": round(result.delivered_per_worker * 1_000_000_000 / result.loop_ns, 1)
                if result.loop_ns
                else 0,
            }
        )
    else:
        row.update({"min_ns": None, "p50_ns": None, "p90_ns": None, "p99_ns": None, "max_ns": None, "ticks_per_s": 0})
    digest = hashlib.sha256(repr(samples).encode("ascii")).hexdigest()
    row["samples_sha256"] = digest
    return row


def bars(rows: list[tuple[str, int]], width: int = 40) -> str:
    peak = max(value for _name, value in rows) or 1
    lines = []
    for name, value in rows:
        marks = max(1, round(value / peak * width)) if value else 0
        lines.append(f"{name:<14} {value:>12} ns  {'#' * marks}")
    return "\n".join(lines) + "\n"


def missing_bars(rows: list[tuple[str, int]], width: int = 40) -> str:
    peak = max(value for _name, value in rows) or 1
    lines = []
    for name, value in rows:
        marks = 0 if value == 0 else max(1, round(value / peak * width))
        lines.append(f"{name:<14} {value:>8} ticks  {'#' * marks}")
    return "\n".join(lines) + "\n"


def resource_report() -> list[str]:
    text = TEMPLATE.read_text(encoding="utf-8")
    found = [name for name in RESOURCE_TYPES if f"Type: {name}" in text]
    missing = [name for name in RESOURCE_TYPES if name not in found]
    if missing:
        raise RuntimeError(f"template is missing {missing}")
    if "0.0.0.0/0" in text:
        raise RuntimeError("template opens 0.0.0.0/0")
    if "AuthorizationType: NONE" in text:
        raise RuntimeError("template route is anonymous")
    return found


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    found = resource_report()
    print(f"template_resources {len(found)}")
    for name in found:
        print(f"resource {name}")

    print(f"warmup ticks={WARMUP_TICKS} workers={WORKERS} batch={BATCH}")
    run_tcp(WARMUP_TICKS, WORKERS)
    run_batch(WARMUP_TICKS, WORKERS, BATCH, True)
    run_http(WARMUP_TICKS, WORKERS)
    print("warmup_done")

    report: dict = {
        "lab": "local-stand-in",
        "aws_api_calls": 0,
        "measured_usd": 0,
        "region_price_usd": "MISSING",
        "region_latency_ns": "MISSING",
        "percentile": "nearest-rank",
        "config": {
            "ticks": TICKS,
            "workers": WORKERS,
            "batch": BATCH,
            "tail": TAIL,
            "warmup_ticks": WARMUP_TICKS,
            "passes": PASSES,
            "record": "<QqI",
            "hmac": "SHA-256",
            "http": "HTTP/1.1 POST /ticks",
        },
        "host": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "system": platform.system(),
        },
        "passes": [],
    }

    started = time.perf_counter_ns()
    headline_batch_samples: list[int] = []
    stored: dict[str, list[int]] = {}
    pass_tcp = [None, None, None]
    for index in range(PASSES):
        print(f"pass {index + 1}")
        tcp_result = run_tcp(TICKS, WORKERS)
        tcp = summarize(tcp_result)
        stored[f"pass{index + 1}_tcp"] = tcp_result.samples_ns
        pass_tcp[index] = tcp_result
        batch_result = run_batch(TICKS, WORKERS, BATCH, True)
        batch = summarize(batch_result)
        stored[f"pass{index + 1}_batch_flush"] = batch_result.samples_ns
        http_result = run_http(TICKS, WORKERS)
        http = summarize(http_result)
        stored[f"pass{index + 1}_http_hmac"] = http_result.samples_ns
        for row in (tcp, batch, http):
            if row["delivered_per_worker"] != TICKS or row["missing_per_worker"] != 0 or row["dupes"] or row["rejects"]:
                raise RuntimeError(f"healthy path failed on pass {index + 1}: {row['name']}")
        tcp_p99 = tcp["p99_ns"]
        batch["change_pct_vs_tcp_p99"] = change_pct(tcp_p99, batch["p99_ns"])
        http["change_pct_vs_tcp_p99"] = change_pct(tcp_p99, http["p99_ns"])
        tcp["change_pct_vs_tcp_p99"] = 0.0
        if index == 1:
            headline_batch_samples = list(batch_result.samples_ns)
        report["passes"].append({"pass": index + 1, "tcp": tcp, "batch_flush": batch, "http_hmac": http})
        print(
            f"pass {index + 1} tcp_p99={tcp['p99_ns']} batch_p99={batch['p99_ns']} http_p99={http['p99_ns']}"
        )

    dropped_result = run_batch(TICKS, WORKERS, BATCH, False)
    dropped = summarize(dropped_result)
    stored["batch_drop"] = dropped_result.samples_ns
    flushed = report["passes"][1]["batch_flush"]
    if dropped["missing_per_worker"] != TAIL or dropped["delivered_per_worker"] != TICKS - TAIL:
        raise RuntimeError(f"unexpected tail loss {dropped}")
    report["batch_drop"] = dropped
    report["headline_pass"] = 2
    json_bytes = len(canonical(TICKS - 1))
    report["limits"] = {
        "json_seq_0_bytes": len(canonical(0)),
        "json_seq_last_bytes": json_bytes,
        "struct_bytes": STRUCT.size,
        "tail_400": tail_count(TICKS, 400),
        "tail_500": tail_count(TICKS, 500),
        "tail_100": tail_count(TICKS, 100),
        "json_cap": cap_report(json_bytes),
        "struct_cap": cap_report(STRUCT.size),
        "wide_cap": cap_report(30_000),
    }
    report["position"] = position_split(headline_batch_samples, BATCH)
    report["shard"] = shard_ratios(flushed["ticks_per_s"], json_bytes)

    print("sweep")
    sweep = []
    sweep_results = []
    for batch_size in SWEEP:
        for flush in (True, False):
            sweep_result = run_batch(TICKS, WORKERS, batch_size, flush)
            result = summarize(sweep_result)
            stored[f"sweep_{len(sweep)}"] = sweep_result.samples_ns
            sweep_results.append(sweep_result)
            expect = 0 if flush else tail_count(TICKS, batch_size)
            if result["missing_per_worker"] != expect:
                raise RuntimeError(f"sweep tail mismatch {result}")
            result["expected_missing"] = expect
            result["change_pct_vs_tcp_p99"] = change_pct(report["passes"][1]["tcp"]["p99_ns"], result["p99_ns"])
            sweep.append(result)
            print(
                f"batch {batch_size} flush {flush} missing {result['missing_per_worker']} p99 {result['p99_ns']}"
            )
    report["sweep"] = sweep

    print("edges")
    nagle_ticks = 16
    nodelay_result = run_tcp(nagle_ticks, WORKERS, True)
    nagle_result = run_tcp(nagle_ticks, WORKERS, False)
    one_tcp_result = run_tcp(TICKS, 1, True)
    one_batch_result = run_batch(TICKS, 1, BATCH, True)
    nodelay = summarize(nodelay_result)
    nagle = summarize(nagle_result)
    one_tcp = summarize(one_tcp_result)
    one_batch = summarize(one_batch_result)
    stored["tcp_nodelay"] = nodelay_result.samples_ns
    stored["tcp_nagle"] = nagle_result.samples_ns
    stored["tcp_workers_1"] = one_tcp_result.samples_ns
    stored["batch_workers_1"] = one_batch_result.samples_ns
    report["edges"] = {
        "nagle_ticks": nagle_ticks,
        "tcp_nodelay": nodelay,
        "tcp_nagle": nagle,
        "tcp_workers_1": one_tcp,
        "batch_workers_1": one_batch,
    }
    report["rejects"] = run_http_rejects(WORKERS)
    report["fees"] = price_window(TICKS)
    cap_result = sweep_results[-1]
    if cap_result.batch != 500 or cap_result.flush:
        raise RuntimeError("sweep did not end on the 500 cap with flush off")
    report["production"] = {
        "reader": "keep a tick only when that tick arrived",
        "tcp": read_path(
            "tcp",
            pass_tcp[1].ticks,
            pass_tcp[1].last_seq,
            pass_tcp[1].missing_per_worker,
            pass_tcp[1].delivered_per_worker,
        ),
        "drop": read_path(
            "batch_drop",
            dropped_result.ticks,
            dropped_result.last_seq,
            dropped_result.missing_per_worker,
            dropped_result.delivered_per_worker,
        ),
        "rollback": read_path(
            "batch_flush",
            report["passes"][1]["batch_flush"]["ticks"],
            report["passes"][1]["batch_flush"]["last_seq"],
            report["passes"][1]["batch_flush"]["missing_per_worker"],
            report["passes"][1]["batch_flush"]["delivered_per_worker"],
        ),
        "cap500": read_path(
            "cap500",
            cap_result.ticks,
            cap_result.last_seq,
            cap_result.missing_per_worker,
            cap_result.delivered_per_worker,
        ),
    }
    if report["production"]["drop"]["alarm"] != "ALARM" or report["production"]["rollback"]["alarm"] != "OK":
        raise RuntimeError("production alarm did not move from ALARM to OK")
    report["wall_ns"] = time.perf_counter_ns() - started
    report["template_resources"] = found

    path = RESULTS / "runs.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    (RESULTS / "samples.json").write_text(json.dumps(stored), encoding="utf-8")
    print(f"wrote {path}")

    head = report["passes"][1]
    chart = bars(
        [
            ("tcp", head["tcp"]["p99_ns"]),
            ("batch_flush", head["batch_flush"]["p99_ns"]),
            ("http_hmac", head["http_hmac"]["p99_ns"]),
        ]
    )
    (RESULTS / "chart_p99.txt").write_text(chart, encoding="utf-8")
    p50_chart = bars(
        [
            ("tcp", head["tcp"]["p50_ns"]),
            ("batch_flush", head["batch_flush"]["p50_ns"]),
            ("http_hmac", head["http_hmac"]["p50_ns"]),
        ]
    )
    (RESULTS / "chart_p50.txt").write_text(p50_chart, encoding="utf-8")
    pass_rows = []
    for item in report["passes"]:
        for key in ("tcp", "batch_flush", "http_hmac"):
            pass_rows.append((f"{key} p{item['pass']}", item[key]["p99_ns"]))
    (RESULTS / "chart_passes.txt").write_text(bars(pass_rows), encoding="utf-8")
    cap_drop = next(row for row in sweep if row["batch"] == 500 and row["flush"] is False)
    loss = missing_bars(
        [
            ("count 1", next(row["missing_per_worker"] for row in sweep if row["batch"] == 1 and not row["flush"])),
            ("count 100", next(row["missing_per_worker"] for row in sweep if row["batch"] == 100 and not row["flush"])),
            ("count 400", dropped["missing_per_worker"]),
            ("count 500", cap_drop["missing_per_worker"]),
        ]
    )
    (RESULTS / "chart_missing.txt").write_text(loss, encoding="utf-8")

    opening = (
        f"path=batch_drop ticks={TICKS} batch={BATCH} workers={WORKERS} "
        f"delivered_per_worker={dropped['delivered_per_worker']} "
        f"missing_per_worker={dropped['missing_per_worker']} last_seq={dropped['last_seq']}\n"
        f"path=cap_500 ticks={TICKS} batch=500 workers={WORKERS} "
        f"delivered_per_worker={cap_drop['delivered_per_worker']} "
        f"missing_per_worker={cap_drop['missing_per_worker']} last_seq={cap_drop['last_seq']}\n"
    )
    (RESULTS / "opening.log").write_text(opening, encoding="utf-8")
    failure = (
        opening
        + f"path=batch_flush ticks={TICKS} batch={BATCH} workers={WORKERS} "
        + f"delivered_per_worker={flushed['delivered_per_worker']} "
        + f"missing_per_worker={flushed['missing_per_worker']} last_seq={flushed['last_seq']}\n"
    )
    (RESULTS / "failure.log").write_text(failure, encoding="utf-8")

    lines = ["design,pass,p50_ns,p90_ns,p99_ns,max_ns,missing,ticks_per_s,change_pct_vs_tcp_p99"]
    for item in report["passes"]:
        for key in ("tcp", "batch_flush", "http_hmac"):
            row = item[key]
            lines.append(
                f"{row['name']},{item['pass']},{row['p50_ns']},{row['p90_ns']},{row['p99_ns']},"
                f"{row['max_ns']},{row['missing_per_worker']},{row['ticks_per_s']},{row['change_pct_vs_tcp_p99']}"
            )
    lines.append(
        f"{dropped['name']},1,{dropped['p50_ns']},{dropped['p90_ns']},{dropped['p99_ns']},"
        f"{dropped['max_ns']},{dropped['missing_per_worker']},{dropped['ticks_per_s']},"
    )
    for row in sweep:
        lines.append(
            f"sweep_{row['batch']}_{'flush' if row['flush'] else 'drop'},1,{row['p50_ns']},{row['p90_ns']},{row['p99_ns']},"
            f"{row['max_ns']},{row['missing_per_worker']},{row['ticks_per_s']},{row['change_pct_vs_tcp_p99']}"
        )
    (RESULTS / "summary.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (RESULTS / "fees.json").write_text(json.dumps(report["fees"], indent=2) + "\n", encoding="utf-8")
    print(opening.strip())
    print(chart)
    print(loss)
    from wide_fanout.figures import main as draw_figures

    draw_figures()


if __name__ == "__main__":
    main()
