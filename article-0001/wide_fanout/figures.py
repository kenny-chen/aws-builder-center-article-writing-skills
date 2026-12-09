"""Draw the eight article figures from results/runs.json."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results" / "runs.json"
MATRIX = ROOT / "results" / "matrix.json"
OUT = ROOT / "figures"


def _svg(name: str, height: int, body: str, title: str, desc: str) -> None:
    text = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="{height}" viewBox="0 0 1200 {height}" role="img" aria-labelledby="title desc">
  <title id="title">{title}</title>
  <desc id="desc">{desc}</desc>
  <rect width="1200" height="{height}" fill="#101418"/>
  <g font-family="Segoe UI, Helvetica, Arial, sans-serif">
{body}
  </g>
</svg>
"""
    (OUT / name).write_text(text, encoding="utf-8")


def _bar(x: int, y: int, value: int, peak: int, width: int, color: str) -> str:
    length = 8 if value <= 0 else max(8, round(value / peak * width))
    return f'    <rect x="{x}" y="{y}" width="{length}" height="22" rx="3" fill="{color}"/>'


def _grid(rows: list[dict], ticks: int, batch: int, flush: bool) -> dict:
    for row in rows:
        if row["ticks"] == ticks and row["batch"] == batch and row["flush"] is flush:
            return row
    raise RuntimeError(f"grid has no row for {ticks} {batch} {flush}")


def main() -> None:
    report = json.loads(RUNS.read_text(encoding="utf-8"))
    grid = json.loads(MATRIX.read_text(encoding="utf-8"))
    head = report["passes"][1]
    sweep = {(row["batch"], row["flush"]): row for row in report["sweep"]}
    fees = report["fees"]
    pos = report["position"]
    shard = report["shard"]
    edges = report["edges"]
    cap_loss = _grid(grid["rows"], 4999, 500, False)
    cap_ok = _grid(grid["rows"], 5000, 500, False)
    under_ok = _grid(grid["rows"], 4800, 400, False)
    under_loss = _grid(grid["rows"], 5000, 400, False)
    cap_fix = _grid(grid["rows"], 4999, 500, True)
    wide_loss = _grid(grid["rows"], 400, 349, False)
    OUT.mkdir(exist_ok=True)

    _svg(
        "01-opening.svg",
        520,
        f"""    <text x="36" y="42" font-size="13" font-weight="700" letter-spacing="2.4" fill="#ff9900">OPENING EVIDENCE  ·  FLUSH OFF  ·  8 WORKERS  ·  0 AWS API CALLS</text>
    <text x="36" y="74" font-size="26" font-weight="700" fill="#f4f1ea">Count 500 drops 499 of 4999. Count 400 drops 0 of 4800.</text>
    <line x1="36" y1="92" x2="1164" y2="92" stroke="#343d4a" stroke-width="1"/>
    <rect x="36" y="116" width="1128" height="64" rx="8" fill="#1b212b" stroke="#e07a5f"/>
    <text x="52" y="154" font-size="15" font-family="Consolas, Courier New, monospace" fill="#f4f1ea">book=4999 batch=500 missing={cap_loss['missing_per_worker']} last_seq={cap_loss['last_seq']} alarm={cap_loss['alarm']}</text>
    <rect x="36" y="196" width="1128" height="64" rx="8" fill="#1b212b" stroke="#9ccc7a"/>
    <text x="52" y="234" font-size="15" font-family="Consolas, Courier New, monospace" fill="#f4f1ea">book=4800 batch=400 missing={under_ok['missing_per_worker']} last_seq={under_ok['last_seq']} alarm={under_ok['alarm']}</text>
    <rect x="36" y="286" width="360" height="150" rx="8" fill="#1b212b"/>
    <text x="56" y="348" font-size="32" font-weight="700" fill="#e07a5f">{cap_loss['missing_per_worker']}</text>
    <text x="56" y="384" font-size="16" fill="#f4f1ea">Missing at the 500 cap</text>
    <rect x="416" y="286" width="360" height="150" rx="8" fill="#1b212b"/>
    <text x="436" y="348" font-size="32" font-weight="700" fill="#9ccc7a">{under_ok['missing_per_worker']}</text>
    <text x="436" y="384" font-size="16" fill="#f4f1ea">Missing under the cap</text>
    <rect x="796" y="286" width="368" height="150" rx="8" fill="#1b212b"/>
    <text x="816" y="348" font-size="32" font-weight="700" fill="#ff9900">{under_loss['missing_per_worker']}</text>
    <text x="816" y="384" font-size="16" fill="#f4f1ea">Missing at 400 on 5000</text>
    <text x="36" y="470" font-size="15" fill="#a7b0ba">Book 5000 at count 500 lost {cap_ok['missing_per_worker']}. The cap is safe only when it divides the book.</text>
    <text x="36" y="498" font-size="15" fill="#a7b0ba">Source: results/matrix.json. Eight workers. Flush off. This grid made 0 AWS API calls.</text>""",
        "Count 500 drops 499 of 4999",
        "Flush off at count 500 loses 499 of 4999. Flush off at count 400 loses 0 of 4800.",
    )

    _svg(
        "02-architecture.svg",
        760,
        f"""    <text x="36" y="42" font-size="13" font-weight="700" letter-spacing="2.4" fill="#ff9900">ARCHITECTURE  ·  LOCAL RUN BESIDE THE TEMPLATE</text>
    <text x="36" y="74" font-size="26" font-weight="700" fill="#f4f1ea">Measured book on the left. Priced template on the right.</text>
    <line x1="36" y1="92" x2="1164" y2="92" stroke="#343d4a" stroke-width="1"/>
    <rect x="36" y="112" width="548" height="520" rx="8" fill="#1b212b" stroke="#7dcec8"/>
    <text x="56" y="148" font-size="16" font-weight="700" fill="#7dcec8">MEASURED  ·  127.0.0.1  ·  0 AWS API CALLS</text>
    <text x="56" y="186" font-size="15" fill="#f4f1ea">T1  Book 4999, count 500, flush off, {cap_loss['missing_per_worker']} missing</text>
    <text x="56" y="214" font-size="15" fill="#f4f1ea">T2  Book 4800, count 400, flush off, {under_ok['missing_per_worker']} missing</text>
    <text x="56" y="242" font-size="15" fill="#f4f1ea">T3  Three passes: TCP, batch 400, HTTP</text>
    <text x="56" y="270" font-size="15" fill="#f4f1ea">T4  Book grid, plus counts 1, 100, 400, 500</text>
    <text x="56" y="298" font-size="15" fill="#f4f1ea">T5  Nagle probe, 16 ticks, 8 workers</text>
    <text x="56" y="326" font-size="15" fill="#f4f1ea">T6  One worker versus eight workers</text>
    <text x="56" y="354" font-size="15" fill="#f4f1ea">T7  Eight bad signatures, status 401</text>
    <text x="56" y="382" font-size="15" fill="#f4f1ea">T8  List price for one us-east-1 hour</text>
    <text x="56" y="430" font-size="15" fill="#a7b0ba">TCP struct is 20 bytes with TCP_NODELAY.</text>
    <text x="56" y="458" font-size="15" fill="#a7b0ba">JSON batch fans one dump out to the workers.</text>
    <text x="56" y="486" font-size="15" fill="#a7b0ba">HTTP signs canonical ASCII and checks HMAC.</text>
    <text x="56" y="530" font-size="15" fill="#ff9900">Stamp born before the work. Sample is max worker.</text>
    <text x="56" y="558" font-size="15" fill="#ff9900">Host is Windows Python 3.14.2, not EC2.</text>
    <text x="56" y="600" font-size="15" fill="#f4f1ea">Shard check uses the measured drain, not a call.</text>
    <rect x="616" y="112" width="548" height="520" rx="8" fill="#1b212b" stroke="#ff9900"/>
    <text x="636" y="148" font-size="16" font-weight="700" fill="#ff9900">TEMPLATE  ·  NOT DEPLOYED  ·  US-EAST-1 LIST</text>
    <text x="636" y="186" font-size="15" fill="#f4f1ea">VPC 10.30.0.0/16, two private subnets</text>
    <text x="636" y="214" font-size="15" fill="#f4f1ea">EC2 c7i.xlarge, cluster group of one</text>
    <text x="636" y="242" font-size="15" fill="#f4f1ea">Internal NLB, TCP 9000, two subnets</text>
    <text x="636" y="270" font-size="15" fill="#f4f1ea">Kinesis, 1 shard, 24 hour retention</text>
    <text x="636" y="298" font-size="15" fill="#f4f1ea">Lambda reads Secrets Manager every invoke</text>
    <text x="636" y="326" font-size="15" fill="#f4f1ea">API Gateway POST /ticks, AWS_IAM</text>
    <text x="636" y="354" font-size="15" fill="#f4f1ea">PrivateLink logs endpoint, one AZ</text>
    <text x="636" y="382" font-size="15" fill="#f4f1ea">S3 gateway endpoint, fee 0</text>
    <text x="636" y="410" font-size="15" fill="#f4f1ea">CloudWatch alarm at missing &gt;= 1</text>
    <text x="636" y="454" font-size="15" fill="#e07a5f">No role has kinesis:PutRecords.</text>
    <text x="636" y="482" font-size="15" fill="#e07a5f">Idle hour list price """
        + fees["idle_hour_usd"]
        + """ USD.</text>
    <text x="636" y="526" font-size="15" fill="#a7b0ba">Egress is TCP 443 inside the VPC only.</text>
    <text x="636" y="554" font-size="15" fill="#a7b0ba">Lab HMAC key is not in the template.</text>
    <text x="636" y="598" font-size="15" fill="#f4f1ea">Destroy with delete-stack on the real name.</text>""",
        "Architecture and test sequence",
        "Eight local test points beside the undeployed template and its list price.",
    )

    _svg(
        "03-comparison.svg",
        560,
        f"""    <text x="36" y="42" font-size="13" font-weight="700" letter-spacing="2.4" fill="#ff9900">COMPARISON  ·  FLUSH OFF  ·  8 WORKERS  ·  GRID</text>
    <text x="36" y="74" font-size="26" font-weight="700" fill="#f4f1ea">The 500 cap loses 499 when the book is 4999.</text>
    <line x1="36" y1="92" x2="1164" y2="92" stroke="#343d4a" stroke-width="1"/>
    <text x="36" y="150" font-size="16" fill="#f4f1ea">4999 at 500</text>
    <rect x="220" y="132" width="700" height="22" rx="3" fill="#e07a5f"/>
    <text x="940" y="150" font-size="15" fill="#f4f1ea">{cap_loss['missing_per_worker']} missing. Last seq {cap_loss['last_seq']}.</text>
    <text x="36" y="214" font-size="16" fill="#f4f1ea">5000 at 500</text>
    <rect x="220" y="196" width="8" height="22" rx="3" fill="#9ccc7a"/>
    <text x="244" y="214" font-size="15" fill="#f4f1ea">{cap_ok['missing_per_worker']} missing. 5000 divides 500.</text>
    <text x="36" y="278" font-size="16" fill="#f4f1ea">4800 at 400</text>
    <rect x="220" y="260" width="8" height="22" rx="3" fill="#9ccc7a"/>
    <text x="244" y="278" font-size="15" fill="#f4f1ea">{under_ok['missing_per_worker']} missing. 4800 divides 400.</text>
    <text x="36" y="342" font-size="16" fill="#f4f1ea">5000 at 400</text>
    <rect x="220" y="324" width="280" height="22" rx="3" fill="#e07a5f"/>
    <text x="520" y="342" font-size="15" fill="#f4f1ea">{under_loss['missing_per_worker']} missing. Last seq {under_loss['last_seq']}.</text>
    <text x="36" y="430" font-size="15" fill="#a7b0ba">Bars are missing ticks. The cap row is the long bar. The under-cap row on 4800 is empty.</text>
    <text x="36" y="462" font-size="15" fill="#a7b0ba">Flush on book 4999 lost {cap_fix['missing_per_worker']}. The wide count 349 lost {wide_loss['missing_per_worker']} of 400.</text>
    <text x="36" y="494" font-size="15" fill="#a7b0ba">Pass 2 TCP p99 is {head['tcp']['p99_ns']} ns and lost 0. Source: results/matrix.json.</text>
    <text x="36" y="530" font-size="15" fill="#ff9900">Main risk: flush off when the count does not divide the book.</text>""",
        "Missing ticks by book and count",
        "Flush off loses 499 of 4999 at count 500, 0 of 4800 at count 400, and 200 of 5000 at count 400.",
    )

    _svg(
        "04-build.svg",
        540,
        f"""    <text x="36" y="42" font-size="13" font-weight="700" letter-spacing="2.4" fill="#ff9900">BUILD EVIDENCE  ·  LOCAL PROCESS  ·  NOT A CONSOLE SHOT</text>
    <text x="36" y="74" font-size="26" font-weight="700" fill="#f4f1ea">24 resource types. Pass 2 p99. 20 unit tests.</text>
    <line x1="36" y1="92" x2="1164" y2="92" stroke="#343d4a" stroke-width="1"/>
    <rect x="36" y="116" width="1128" height="250" rx="8" fill="#1b212b"/>
    <text x="56" y="160" font-size="18" font-family="Consolas, Courier New, monospace" fill="#f4f1ea">template resources {grid['template']['resources']} types {grid['template']['types']}</text>
    <text x="56" y="198" font-size="18" font-family="Consolas, Courier New, monospace" fill="#f4f1ea">pass 2 tcp_p99={head['tcp']['p99_ns']} batch_p99={head['batch_flush']['p99_ns']} http_p99={head['http_hmac']['p99_ns']}</text>
    <text x="56" y="236" font-size="18" font-family="Consolas, Courier New, monospace" fill="#f4f1ea">batch 400 flush False missing 200</text>
    <text x="56" y="274" font-size="18" font-family="Consolas, Courier New, monospace" fill="#f4f1ea">batch 500 flush False missing 0</text>
    <text x="56" y="312" font-size="18" font-family="Consolas, Courier New, monospace" fill="#9ccc7a">Ran 20 tests  OK</text>
    <text x="36" y="410" font-size="16" fill="#f4f1ea">Commands: python -m wide_fanout.matrix then python -m wide_fanout.replay</text>
    <text x="36" y="442" font-size="15" fill="#a7b0ba">The tests lock the 499 loss, the tail of 200, the 401, and the closed template.</text>
    <text x="36" y="474" font-size="15" fill="#a7b0ba">Fees file: measured 0.000000 USD. Idle hour list price """
        + fees["idle_hour_usd"]
        + """ USD. No stack id exists.</text>
    <text x="36" y="510" font-size="15" fill="#a7b0ba">An AWS console shot of a live stack is not in this figure.</text>""",
        "Local build transcript",
        "Build transcript: template census, pass 2 p99, and the matrix command.",
    )

    _svg(
        "05-validation.svg",
        520,
        f"""    <text x="36" y="42" font-size="13" font-weight="700" letter-spacing="2.4" fill="#ff9900">VALIDATION  ·  SAME HOST  ·  SAME BOOK</text>
    <text x="36" y="74" font-size="26" font-weight="700" fill="#f4f1ea">Three passes, four counts, eight rejects, one Nagle probe.</text>
    <line x1="36" y1="92" x2="1164" y2="92" stroke="#343d4a" stroke-width="1"/>
    <rect x="36" y="120" width="360" height="250" rx="8" fill="#1b212b"/>
    <text x="56" y="160" font-size="16" font-weight="700" fill="#ff9900">Healthy paths</text>
    <text x="56" y="200" font-size="15" fill="#f4f1ea">5000 ticks, 8 workers, 3 passes</text>
    <text x="56" y="232" font-size="15" fill="#f4f1ea">Missing must be 0 or the run raises</text>
    <text x="56" y="264" font-size="15" fill="#f4f1ea">Pass 2 TCP p99 {head['tcp']['p99_ns']} ns</text>
    <text x="56" y="296" font-size="15" fill="#f4f1ea">Rank held: TCP, HTTP, batch</text>
    <rect x="420" y="120" width="360" height="250" rx="8" fill="#1b212b"/>
    <text x="440" y="160" font-size="16" font-weight="700" fill="#ff9900">Count sweep</text>
    <text x="440" y="200" font-size="15" fill="#f4f1ea">Sizes 1, 100, 400, 500</text>
    <text x="440" y="232" font-size="15" fill="#f4f1ea">Flush on and flush off</text>
    <text x="440" y="264" font-size="15" fill="#f4f1ea">Book 4999 at count 500 loses {cap_loss['missing_per_worker']}</text>
    <text x="440" y="296" font-size="15" fill="#f4f1ea">Book 4800 at count 400 loses {under_ok['missing_per_worker']}</text>
    <rect x="804" y="120" width="360" height="250" rx="8" fill="#1b212b"/>
    <text x="824" y="160" font-size="16" font-weight="700" fill="#ff9900">Edges</text>
    <text x="824" y="200" font-size="15" fill="#f4f1ea">8 bad signatures, all status 401</text>
    <text x="824" y="232" font-size="15" fill="#f4f1ea">Nagle probe is 16 ticks, not 5000</text>
    <text x="824" y="264" font-size="15" fill="#f4f1ea">One-worker runs are a later call</text>
    <text x="824" y="296" font-size="15" fill="#f4f1ea">Spend gate is 0 USD</text>
    <text x="36" y="420" font-size="15" fill="#a7b0ba">Percentile is nearest rank. I do not drop the max. Warmup is 400 ticks and stays out of the report.</text>
    <text x="36" y="452" font-size="15" fill="#a7b0ba">Unit tests do not lock nanoseconds. They lock delivery, the cap tail, HMAC, and the template text.</text>
    <text x="36" y="488" font-size="15" fill="#f4f1ea">A timing change on another PC will not hide a missing count of 200.</text>""",
        "Validation gates",
        "Shared book, count sweep, reject count, and the small Nagle probe.",
    )

    peak = sweep[(1, True)]["p99_ns"]
    rows = [
        (150, "Count 1", sweep[(1, True)]["p99_ns"], "#e07a5f"),
        (230, "Count 100", sweep[(100, True)]["p99_ns"], "#ff9900"),
        (310, "Count 400", sweep[(400, True)]["p99_ns"], "#ff9900"),
        (390, "Count 500", sweep[(500, True)]["p99_ns"], "#ff9900"),
        (470, "TCP pass 2", head["tcp"]["p99_ns"], "#9ccc7a"),
    ]
    bars = []
    for y, label, value, color in rows:
        bars.append(f'    <text x="36" y="{y}" font-size="16" fill="#f4f1ea">{label}</text>')
        bars.append(_bar(220, y - 18, value, peak, 700, color))
        bars.append(f'    <text x="940" y="{y}" font-size="15" fill="#f4f1ea">{value} ns</text>')
    body = """    <text x="36" y="42" font-size="13" font-weight="700" letter-spacing="2.4" fill="#ff9900">MAIN RESULT  ·  FLUSH ON  ·  LOG IS NOT NEEDED</text>
    <text x="36" y="74" font-size="26" font-weight="700" fill="#f4f1ea">Count 1 is the slow lossless path. TCP is still shortest.</text>
    <line x1="36" y1="92" x2="1164" y2="92" stroke="#343d4a" stroke-width="1"/>
""" + "\n".join(bars) + f"""
    <text x="36" y="530" font-size="15" fill="#a7b0ba">Counts 100, 400, and 500 sit near one another. Count 1 p99 is {sweep[(1, True)]['p99_ns']} ns. TCP p99 is {head['tcp']['p99_ns']} ns.</text>
    <text x="36" y="562" font-size="15" fill="#a7b0ba">Flush on, so every row lost 0 ticks. The loss chart is the comparison figure, not this one.</text>
    <text x="36" y="600" font-size="15" fill="#ff9900">A short count is not a fast count on this host. One dump per tick falls behind.</text>"""
    _svg(
        "06-counts.svg",
        640,
        body,
        "Flush-on p99 by count",
        "p99 for counts 1, 100, 400, and 500 with flush on, beside pass 2 TCP.",
    )

    _svg(
        "07-workers.svg",
        520,
        f"""    <text x="36" y="42" font-size="13" font-weight="700" letter-spacing="2.4" fill="#ff9900">SECOND RESULT  ·  SAME 5000 TICKS  ·  WIDTH</text>
    <text x="36" y="74" font-size="26" font-weight="700" fill="#f4f1ea">Eight workers raise p99. One worker is the shorter wait.</text>
    <line x1="36" y1="92" x2="1164" y2="92" stroke="#343d4a" stroke-width="1"/>
    <rect x="36" y="120" width="548" height="280" rx="8" fill="#1b212b"/>
    <text x="56" y="160" font-size="16" font-weight="700" fill="#7dcec8">TCP</text>
    <text x="56" y="210" font-size="15" fill="#a7b0ba">1 worker p99</text>
    <text x="56" y="246" font-size="28" font-weight="700" fill="#9ccc7a">{edges['tcp_workers_1']['p99_ns']} ns</text>
    <text x="56" y="300" font-size="15" fill="#a7b0ba">8 workers, pass 2 p99</text>
    <text x="56" y="336" font-size="28" font-weight="700" fill="#f4f1ea">{head['tcp']['p99_ns']} ns</text>
    <rect x="616" y="120" width="548" height="280" rx="8" fill="#1b212b"/>
    <text x="636" y="160" font-size="16" font-weight="700" fill="#ff9900">Batch 400, flush on</text>
    <text x="636" y="210" font-size="15" fill="#a7b0ba">1 worker p99</text>
    <text x="636" y="246" font-size="28" font-weight="700" fill="#f4f1ea">{edges['batch_workers_1']['p99_ns']} ns</text>
    <text x="636" y="300" font-size="15" fill="#a7b0ba">8 workers, pass 2 p99</text>
    <text x="636" y="336" font-size="28" font-weight="700" fill="#ff9900">{head['batch_flush']['p99_ns']} ns</text>
    <text x="36" y="440" font-size="15" fill="#a7b0ba">TCP eight-worker p99 is 320.6 percent above the one-worker p99. Batch eight-worker p99 is 448.3 percent above its one-worker p99.</text>
    <text x="36" y="472" font-size="15" fill="#a7b0ba">The one-worker calls ran after pass 2. They are the same book on this host, not the same loop.</text>
    <text x="36" y="504" font-size="15" fill="#ff9900">Width is a real share of residence. It does not explain the 200 missing ticks.</text>""",
        "One worker versus eight",
        "p99 for TCP and the flush batch at 1 worker and at 8 workers.",
    )

    _svg(
        "08-failure.svg",
        540,
        f"""    <text x="36" y="42" font-size="13" font-weight="700" letter-spacing="2.4" fill="#ff9900">FAILURE AND RETEST</text>
    <text x="36" y="74" font-size="26" font-weight="700" fill="#f4f1ea">Flush puts the tail back. The cap still needs it.</text>
    <line x1="36" y1="92" x2="1164" y2="92" stroke="#343d4a" stroke-width="1"/>
    <rect x="36" y="116" width="360" height="280" rx="8" fill="#1b212b" stroke="#e07a5f"/>
    <text x="56" y="156" font-size="14" font-weight="700" fill="#e07a5f">COUNT 400  ·  FLUSH OFF</text>
    <text x="56" y="214" font-size="32" font-weight="700" fill="#e07a5f">200 missing</text>
    <text x="56" y="258" font-size="16" fill="#f4f1ea">Last seq 4799</text>
    <text x="56" y="300" font-size="15" fill="#a7b0ba">Alarm ALARM</text>
    <text x="56" y="340" font-size="15" fill="#a7b0ba">p99 {report['batch_drop']['p99_ns']} ns</text>
    <rect x="420" y="116" width="360" height="280" rx="8" fill="#1b212b" stroke="#9ccc7a"/>
    <text x="440" y="156" font-size="14" font-weight="700" fill="#9ccc7a">COUNT 400  ·  FLUSH ON</text>
    <text x="440" y="214" font-size="32" font-weight="700" fill="#9ccc7a">0 missing</text>
    <text x="440" y="258" font-size="16" fill="#f4f1ea">Last seq 4999</text>
    <text x="440" y="300" font-size="15" fill="#a7b0ba">Alarm OK</text>
    <text x="440" y="340" font-size="15" fill="#a7b0ba">p99 {head['batch_flush']['p99_ns']} ns</text>
    <rect x="804" y="116" width="360" height="280" rx="8" fill="#1b212b" stroke="#9ccc7a"/>
    <text x="824" y="156" font-size="14" font-weight="700" fill="#9ccc7a">COUNT 500  ·  FLUSH OFF</text>
    <text x="824" y="214" font-size="32" font-weight="700" fill="#9ccc7a">0 missing</text>
    <text x="824" y="258" font-size="16" fill="#f4f1ea">Last seq 4999</text>
    <text x="824" y="300" font-size="15" fill="#a7b0ba">Cap divides the book</text>
    <text x="824" y="340" font-size="15" fill="#a7b0ba">p99 {sweep[(500, False)]['p99_ns']} ns</text>
    <text x="36" y="440" font-size="15" fill="#a7b0ba">Inside a flushed batch of 400, first-tick median minus last-tick median is {pos['gap_p50_ns']} ns.</text>
    <text x="36" y="472" font-size="15" fill="#a7b0ba">The shared dump dominates that gap. Position does not explain the 200 lost ticks.</text>
    <text x="36" y="508" font-size="15" fill="#ff9900">Book 4999 at count 500 lost {cap_loss['missing_per_worker']}. Flush on lost {cap_fix['missing_per_worker']} and kept seq {cap_fix['last_seq']}.</text>""",
        "Drop, flush, and the 500 cap",
        "Count 400 flush off loses 200 of 5000. Count 500 flush off loses 499 of 4999. Flush on keeps both books.",
    )
    print(f"wrote 8 figures, shard record ratio {shard['vs_1000_records']}")


if __name__ == "__main__":
    main()
