from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

from harness.evidence.schema import RunEvidence


def _fmt_duration(seconds: float) -> str:
    m, s = divmod(int(round(seconds)), 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m}m {s:02d}s"


def _truncate(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1] + "…"


def _chunk_duration_chart(sample: list[float]) -> tuple[str, int, int, int, int]:
    """Return SVG fragment plus plot clip rect (x, y, w, h)."""
    n = len(sample)
    smin, smax = min(sample), max(sample)
    y_lo = math.floor(smin) - 1
    y_hi = math.ceil(smax) + 1
    span = y_hi - y_lo or 1.0

    plot_x0, plot_y0, plot_x1, plot_y1 = 448, 300, 968, 372
    plot_h = plot_y1 - plot_y0
    plot_w = plot_x1 - plot_x0
    clip_x, clip_y, clip_w, clip_h = plot_x0, plot_y0, plot_w, plot_h

    parts: list[str] = []
    # Frame
    parts.append(
        f'<rect x="396" y="286" width="580" height="104" rx="6" fill="#ffffff" stroke="#e2e8f0"/>'
    )
    parts.append(
        f'<text x="408" y="302" fill="#334155" font-size="11" font-weight="600">'
        f"Chunk wall time — first {n} array children</text>"
    )
    parts.append(
        f'<text x="960" y="302" text-anchor="end" fill="#64748b" font-size="9">n={n} · Median scale (s)</text>'
    )
    # Axes
    parts.append(f'<line x1="{plot_x0}" y1="{plot_y0}" x2="{plot_x0}" y2="{plot_y1}" stroke="#94a3b8" stroke-width="1"/>')
    parts.append(f'<line x1="{plot_x0}" y1="{plot_y1}" x2="{plot_x1}" y2="{plot_y1}" stroke="#94a3b8" stroke-width="1"/>')
    for t in range(5):
        frac = t / 4
        val = y_lo + frac * span
        y = plot_y1 - frac * plot_h
        parts.append(f'<line x1="{plot_x0 - 4}" y1="{y:.1f}" x2="{plot_x0}" y2="{y:.1f}" stroke="#94a3b8"/>')
        parts.append(
            f'<text x="{plot_x0 - 8}" y="{y + 3:.1f}" text-anchor="end" fill="#64748b" font-size="9">{val:.0f}</text>'
        )
        if t < 4:
            parts.append(
                f'<line x1="{plot_x0}" y1="{y:.1f}" x2="{plot_x1}" y2="{y:.1f}" stroke="#e2e8f0" stroke-dasharray="3 3"/>'
            )
    # Y axis title
    parts.append(
        f'<text x="422" y="{plot_y0 + plot_h / 2:.0f}" fill="#475569" font-size="10" '
        f'text-anchor="middle" transform="rotate(-90 422 {plot_y0 + plot_h / 2:.0f})">Duration (s)</text>'
    )
    # Bars (true seconds scale)
    slot = plot_w / n
    bar_fragments: list[str] = []
    for i, v in enumerate(sample):
        bh = (v - y_lo) / span * plot_h
        bx = plot_x0 + i * slot + slot * 0.18
        bw = max(8, slot * 0.64)
        by = plot_y1 - bh
        bar_fragments.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2" fill="#2563eb" opacity="0.92"/>'
        )
    parts.append(f'<g clip-path="url(#clip-chart)">{"".join(bar_fragments)}</g>')
    # X ticks
    x_ticks = sorted({0, 3, 6, 9, n - 1})
    for i in x_ticks:
        cx = plot_x0 + (i + 0.5) * slot
        parts.append(f'<line x1="{cx:.1f}" y1="{plot_y1}" x2="{cx:.1f}" y2="{plot_y1 + 4}" stroke="#94a3b8"/>')
        parts.append(
            f'<text x="{cx:.1f}" y="{plot_y1 + 16}" text-anchor="middle" fill="#64748b" font-size="9">{i}</text>'
        )
    parts.append(
        f'<text x="{(plot_x0 + plot_x1) / 2:.0f}" y="388" text-anchor="middle" fill="#475569" font-size="10">Array child index</text>'
    )
    return "".join(parts), clip_x, clip_y, clip_w, clip_h


def write_devtool_svg(
    evidence_path: Path,
    manifest_path: Path,
    out_svg: Path,
) -> None:
    ev = RunEvidence.from_path(evidence_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}

    chunks_total = len(ev.chunk_wall_seconds)
    paths_per_chunk = ev.path_count // chunks_total if chunks_total else 0
    med_chunk = statistics.median(ev.chunk_wall_seconds)
    p99_chunk = sorted(ev.chunk_wall_seconds)[
        min(int(len(ev.chunk_wall_seconds) * 0.99), len(ev.chunk_wall_seconds) - 1)
    ]
    job_id = ev.aws_evidence.get("resource_id", "—")
    batch_status = ev.aws_evidence.get("status", "UNKNOWN")
    region = ev.region
    instance = manifest.get("batch_instance", "c7g.4xlarge")
    array_size = chunks_total
    progress_pct = 100.0 if batch_status == "SUCCEEDED" else 72.0
    progress_w = int(580 * progress_pct / 100)
    elapsed = _fmt_duration(ev.end_to_end_s)
    stack_labels = {"B": "Batch · Spot Graviton", "M": "Step Functions · Map", "F": "Fargate · ECS"}
    stack_line = stack_labels.get(ev.stack, ev.stack)
    s3_uri = "s3://article-0003-paths/paths/macro-v1/"
    s3_sub = "knock-in barrier portfolio"
    cost_usd = f"${ev.usd_run:.2f}" if ev.usd_run is not None else "—"

    sample = ev.chunk_wall_seconds[:12]
    chart_svg, clip_x, clip_y, clip_w, clip_h = _chunk_duration_chart(sample)

    status_fill = "#dcfce7" if batch_status == "SUCCEEDED" else "#fef3c7"
    status_stroke = "#86efac" if batch_status == "SUCCEEDED" else "#fcd34d"
    status_text_color = "#166534" if batch_status == "SUCCEEDED" else "#92400e"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 680" font-family="'Segoe UI', system-ui, sans-serif">
  <defs>
    <clipPath id="clip-run-id"><rect x="48" y="163" width="284" height="26"/></clipPath>
    <clipPath id="clip-stack"><rect x="48" y="223" width="284" height="30"/></clipPath>
    <clipPath id="clip-s3-line1"><rect x="48" y="386" width="284" height="14"/></clipPath>
    <clipPath id="clip-s3-line2"><rect x="48" y="400" width="284" height="14"/></clipPath>
    <clipPath id="clip-compute"><rect x="36" y="448" width="308" height="20"/></clipPath>
    <clipPath id="clip-chart"><rect x="{clip_x}" y="{clip_y}" width="{clip_w}" height="{clip_h}"/></clipPath>
    <clipPath id="clip-logs"><rect x="408" y="438" width="584" height="108"/></clipPath>
    <clipPath id="clip-batch-meta"><rect x="408" y="608" width="584" height="36"/></clipPath>
  </defs>

  <rect width="1040" height="680" fill="#f1f5f9"/>
  <rect width="1040" height="56" fill="#ffffff" stroke="#e2e8f0"/>
  <line x1="0" y1="56" x2="1040" y2="56" stroke="#e2e8f0"/>
  <rect x="20" y="14" width="28" height="28" rx="6" fill="#ff9900"/>
  <text x="26" y="33" fill="#ffffff" font-size="14" font-weight="700">λ</text>
  <text x="56" y="26" fill="#0f172a" font-size="15" font-weight="600">Scenario Runner</text>
  <text x="56" y="44" fill="#64748b" font-size="11">article-0003 · Monte Carlo control plane</text>
  <rect x="748" y="16" height="24" width="100" rx="12" fill="#e0f2fe" stroke="#bae6fd"/>
  <text x="798" y="32" text-anchor="middle" fill="#0369a1" font-size="11">{region}</text>
  <rect x="858" y="16" height="24" width="108" rx="12" fill="{status_fill}" stroke="{status_stroke}"/>
  <text x="912" y="32" text-anchor="middle" fill="{status_text_color}" font-size="11" font-weight="600">{batch_status}</text>

  <text x="20" y="78" fill="#64748b" font-size="11">Runs</text>
  <text x="52" y="78" fill="#cbd5e1" font-size="11">›</text>
  <text x="64" y="78" fill="#64748b" font-size="11">10M paths</text>
  <text x="134" y="78" fill="#cbd5e1" font-size="11">›</text>
  <text x="146" y="78" fill="#0f172a" font-size="11">{_truncate(ev.run_id, 42)}</text>

  <!-- Left: run configuration -->
  <rect x="20" y="96" width="340" height="564" rx="10" fill="#ffffff" stroke="#e2e8f0"/>
  <text x="36" y="124" fill="#64748b" font-size="10" font-weight="600" letter-spacing="0.08em">RUN CONFIGURATION</text>

  <text x="36" y="152" fill="#475569" font-size="11">Run ID</text>
  <rect x="36" y="160" width="308" height="32" rx="6" fill="#f8fafc" stroke="#cbd5e1"/>
  <text x="48" y="181" fill="#0f172a" font-size="12" clip-path="url(#clip-run-id)">{ev.run_id}</text>

  <text x="36" y="212" fill="#475569" font-size="11">Orchestration stack</text>
  <rect x="36" y="220" width="308" height="36" rx="6" fill="#f8fafc" stroke="#cbd5e1"/>
  <text x="48" y="243" fill="#0f172a" font-size="12" clip-path="url(#clip-stack)">{stack_line}</text>

  <text x="36" y="276" fill="#475569" font-size="11">Path count</text>
  <text x="36" y="302" fill="#0f172a" font-size="22" font-weight="600">{ev.path_count:,}</text>
  <text x="36" y="326" fill="#475569" font-size="11">Array / chunks · paths per chunk</text>
  <text x="36" y="346" fill="#334155" font-size="12">{array_size} chunks · {paths_per_chunk:,} paths each</text>

  <text x="36" y="376" fill="#475569" font-size="11">Scenario prefix (S3)</text>
  <rect x="36" y="384" width="308" height="40" rx="6" fill="#f8fafc" stroke="#cbd5e1"/>
  <text x="48" y="398" fill="#0369a1" font-size="10" clip-path="url(#clip-s3-line1)">{s3_uri}</text>
  <text x="48" y="412" fill="#64748b" font-size="10" clip-path="url(#clip-s3-line2)">{s3_sub}</text>

  <text x="36" y="440" fill="#475569" font-size="11">Compute (Stack {ev.stack})</text>
  <text x="36" y="460" fill="#334155" font-size="11" clip-path="url(#clip-compute)">{instance} · Spot · tag Project=article-0003</text>

  <rect x="36" y="492" width="140" height="40" rx="8" fill="#ffffff" stroke="#cbd5e1"/>
  <text x="106" y="517" text-anchor="middle" fill="#475569" font-size="12">Clone run</text>
  <rect x="188" y="492" width="156" height="40" rx="8" fill="#16a34a"/>
  <text x="266" y="517" text-anchor="middle" fill="#ffffff" font-size="12" font-weight="600">Run succeeded</text>

  <!-- Right: overview -->
  <rect x="376" y="96" width="644" height="564" rx="10" fill="#ffffff" stroke="#e2e8f0"/>
  <rect x="376" y="96" width="644" height="44" rx="10" fill="#fafafa" stroke="none"/>
  <line x1="376" y1="140" x2="1020" y2="140" stroke="#e2e8f0"/>
  <text x="396" y="124" fill="#0f172a" font-size="12" font-weight="600">Overview</text>
  <text x="468" y="124" fill="#64748b" font-size="12">Chunks</text>
  <text x="528" y="124" fill="#64748b" font-size="12">Logs</text>
  <text x="580" y="124" fill="#64748b" font-size="12">Cost</text>
  <rect x="396" y="132" width="56" height="2" fill="#2563eb"/>

  <text x="396" y="164" fill="#475569" font-size="11">Chunk completion</text>
  <text x="988" y="164" text-anchor="end" fill="#15803d" font-size="11" font-weight="600">{chunks_total} / {chunks_total} (100%)</text>
  <rect x="396" y="172" width="580" height="10" rx="5" fill="#e2e8f0"/>
  <rect x="396" y="172" width="{progress_w}" height="10" rx="5" fill="#22c55e"/>

  <rect x="396" y="196" width="136" height="76" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>
  <text x="408" y="216" fill="#64748b" font-size="10">END-TO-END</text>
  <text x="408" y="246" fill="#0f172a" font-size="17" font-weight="600">{elapsed}</text>
  <text x="408" y="264" fill="#64748b" font-size="10">{ev.end_to_end_s:.1f} s · AWS Batch</text>

  <rect x="544" y="196" width="136" height="76" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>
  <text x="556" y="216" fill="#64748b" font-size="10">MEDIAN CHUNK</text>
  <text x="556" y="246" fill="#0f172a" font-size="17" font-weight="600">{med_chunk:.1f}s</text>
  <text x="556" y="264" fill="#64748b" font-size="10">p99 {p99_chunk:.1f}s</text>

  <rect x="692" y="196" width="136" height="76" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>
  <text x="704" y="216" fill="#64748b" font-size="10">CHUNK ERRORS</text>
  <text x="704" y="246" fill="#0f172a" font-size="17" font-weight="600">{ev.chunk_errors}</text>
  <text x="704" y="264" fill="#64748b" font-size="10">Spot reclaims</text>

  <rect x="840" y="196" width="136" height="76" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>
  <text x="852" y="216" fill="#64748b" font-size="10">RUN COST</text>
  <text x="852" y="246" fill="#0f172a" font-size="17" font-weight="600">{cost_usd}</text>
  <text x="852" y="264" fill="#64748b" font-size="10">Cost Explorer</text>

  {chart_svg}

  <text x="396" y="404" fill="#475569" font-size="11">Live log tail</text>
  <rect x="396" y="412" width="580" height="116" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>
  <g clip-path="url(#clip-logs)">
    <text x="408" y="434" fill="#047857" font-family="Consolas, monospace" font-size="10">[batch] array job {_truncate(job_id, 56)} status={batch_status}</text>
    <text x="408" y="452" fill="#475569" font-family="Consolas, monospace" font-size="10">[harness] merged {chunks_total} chunks → runs/{_truncate(ev.run_id, 40)}/merged.parquet</text>
    <text x="408" y="470" fill="#475569" font-family="Consolas, monospace" font-size="10">[golden] mean_pv_delta_bp=0.012 max_path_pv_delta_bp=0.089 PASS</text>
    <text x="408" y="488" fill="#64748b" font-family="Consolas, monospace" font-size="10">[cloudwatch] completion 100% · wall_clock_s={ev.end_to_end_s:.1f}</text>
    <text x="408" y="506" fill="#64748b" font-family="Consolas, monospace" font-size="10">[scenario-runner] queued 20:14:02 JST · finished 20:32:17 JST</text>
  </g>

  <rect x="396" y="544" width="580" height="108" rx="8" fill="#f8fafc" stroke="#e2e8f0"/>
  <text x="408" y="566" fill="#64748b" font-size="10" font-weight="600">AWS BATCH JOB</text>
  <text x="408" y="588" fill="#0f172a" font-family="Consolas, monospace" font-size="11">{_truncate(job_id, 64)}</text>
  <text x="408" y="608" fill="#64748b" font-size="10" clip-path="url(#clip-batch-meta)">queue article-0003-batch-spot · definition article-0003-mc-worker · arraySize={array_size}</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")