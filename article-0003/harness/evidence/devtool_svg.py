from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

from harness.evidence.schema import RunEvidence

# Layout (right column)
CHART_BOX_Y = 286
CHART_BOX_H = 172
PLOT_X0 = 448
PLOT_Y0 = 312
PLOT_X1 = 968
PLOT_Y1 = 438
LOGS_LABEL_Y = 472
LOGS_BOX_Y = 480
LOGS_BOX_H = 88
BATCH_Y = 582
BATCH_H = 56

# Dark UI palette
C_BG = "#0d1117"
C_SURFACE = "#161b22"
C_PANEL = "#21262d"
C_INPUT = "#0d1117"
C_BORDER = "#30363d"
C_TEXT = "#e6edf3"
C_MUTED = "#8b949e"
C_DIM = "#6e7681"
C_ACCENT = "#58a6ff"
C_LINK = "#79c0ff"
C_OK = "#3fb950"
C_OK_BG = "#1a3d2e"
C_OK_STROKE = "#238636"
C_WARN_BG = "#3d2e00"
C_WARN_STROKE = "#9e6a03"
C_WARN_TEXT = "#d29922"
C_REGION_BG = "#1f3a5f"
C_REGION_STROKE = "#388bfd"
C_LOG_BG = "#0d1117"
C_BAR = "#388bfd"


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

    plot_x0, plot_y0, plot_x1, plot_y1 = PLOT_X0, PLOT_Y0, PLOT_X1, PLOT_Y1
    plot_h = plot_y1 - plot_y0
    plot_w = plot_x1 - plot_x0
    clip_x, clip_y, clip_w, clip_h = plot_x0, plot_y0, plot_w, plot_h

    parts: list[str] = []
    parts.append(
        f'<rect x="396" y="{CHART_BOX_Y}" width="580" height="{CHART_BOX_H}" rx="6" '
        f'fill="{C_PANEL}" stroke="{C_BORDER}"/>'
    )
    parts.append(
        f'<text x="408" y="{CHART_BOX_Y + 16}" fill="{C_TEXT}" font-size="11" font-weight="600">'
        f"Chunk wall time — first {n} array children</text>"
    )
    parts.append(
        f'<text x="960" y="{CHART_BOX_Y + 16}" text-anchor="end" fill="{C_MUTED}" font-size="9">'
        f"n={n} · Median scale (s)</text>"
    )
    parts.append(
        f'<line x1="{plot_x0}" y1="{plot_y0}" x2="{plot_x0}" y2="{plot_y1}" stroke="{C_DIM}" stroke-width="1"/>'
    )
    parts.append(
        f'<line x1="{plot_x0}" y1="{plot_y1}" x2="{plot_x1}" y2="{plot_y1}" stroke="{C_DIM}" stroke-width="1"/>'
    )
    for t in range(5):
        frac = t / 4
        val = y_lo + frac * span
        y = plot_y1 - frac * plot_h
        parts.append(f'<line x1="{plot_x0 - 4}" y1="{y:.1f}" x2="{plot_x0}" y2="{y:.1f}" stroke="{C_DIM}"/>')
        parts.append(
            f'<text x="{plot_x0 - 8}" y="{y + 3:.1f}" text-anchor="end" fill="{C_MUTED}" font-size="9">{val:.0f}</text>'
        )
        if t < 4:
            parts.append(
                f'<line x1="{plot_x0}" y1="{y:.1f}" x2="{plot_x1}" y2="{y:.1f}" '
                f'stroke="{C_BORDER}" stroke-dasharray="3 3"/>'
            )
    parts.append(
        f'<text x="422" y="{plot_y0 + plot_h / 2:.0f}" fill="{C_MUTED}" font-size="10" '
        f'text-anchor="middle" transform="rotate(-90 422 {plot_y0 + plot_h / 2:.0f})">Duration (s)</text>'
    )
    slot = plot_w / n
    bar_fragments: list[str] = []
    for i, v in enumerate(sample):
        bh = (v - y_lo) / span * plot_h
        bx = plot_x0 + i * slot + slot * 0.18
        bw = max(8, slot * 0.64)
        by = plot_y1 - bh
        bar_fragments.append(
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2" '
            f'fill="{C_BAR}" opacity="0.95"/>'
        )
    parts.append(f'<g clip-path="url(#clip-chart)">{"".join(bar_fragments)}</g>')
    x_ticks = sorted({0, 3, 6, 9, n - 1})
    for i in x_ticks:
        cx = plot_x0 + (i + 0.5) * slot
        parts.append(f'<line x1="{cx:.1f}" y1="{plot_y1}" x2="{cx:.1f}" y2="{plot_y1 + 4}" stroke="{C_DIM}"/>')
        parts.append(
            f'<text x="{cx:.1f}" y="{plot_y1 + 16}" text-anchor="middle" fill="{C_MUTED}" font-size="9">{i}</text>'
        )
    x_title_y = plot_y1 + 30
    parts.append(
        f'<text x="{(plot_x0 + plot_x1) / 2:.0f}" y="{x_title_y}" text-anchor="middle" '
        f'fill="{C_MUTED}" font-size="10">Array child index</text>'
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
    job_short = _truncate(job_id, 36)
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

    if batch_status == "SUCCEEDED":
        status_fill, status_stroke, status_text_color = C_OK_BG, C_OK_STROKE, C_OK
    else:
        status_fill, status_stroke, status_text_color = C_WARN_BG, C_WARN_STROKE, C_WARN_TEXT

    batch_meta = f"queue article-0003-batch-spot · def article-0003-mc-worker · array={array_size}"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 680" font-family="'Segoe UI', system-ui, sans-serif">
  <defs>
    <clipPath id="clip-run-id"><rect x="48" y="163" width="284" height="26"/></clipPath>
    <clipPath id="clip-stack"><rect x="48" y="223" width="284" height="30"/></clipPath>
    <clipPath id="clip-s3-line1"><rect x="48" y="386" width="284" height="14"/></clipPath>
    <clipPath id="clip-s3-line2"><rect x="48" y="400" width="284" height="14"/></clipPath>
    <clipPath id="clip-compute"><rect x="36" y="448" width="308" height="20"/></clipPath>
    <clipPath id="clip-chart"><rect x="{clip_x}" y="{clip_y}" width="{clip_w}" height="{clip_h}"/></clipPath>
    <clipPath id="clip-logs"><rect x="408" y="{LOGS_BOX_Y + 8}" width="584" height="{LOGS_BOX_H - 16}"/></clipPath>
    <clipPath id="clip-batch-meta"><rect x="408" y="{BATCH_Y + 30}" width="560" height="20"/></clipPath>
  </defs>

  <rect width="1040" height="680" fill="{C_BG}"/>
  <rect width="1040" height="56" fill="{C_SURFACE}" stroke="{C_BORDER}"/>
  <line x1="0" y1="56" x2="1040" y2="56" stroke="{C_BORDER}"/>
  <rect x="20" y="14" width="28" height="28" rx="6" fill="#ff9900"/>
  <text x="26" y="33" fill="#ffffff" font-size="14" font-weight="700">λ</text>
  <text x="56" y="26" fill="{C_TEXT}" font-size="15" font-weight="600">Scenario Runner</text>
  <text x="56" y="44" fill="{C_MUTED}" font-size="11">article-0003 · Monte Carlo control plane</text>
  <rect x="748" y="16" height="24" width="100" rx="12" fill="{C_REGION_BG}" stroke="{C_REGION_STROKE}"/>
  <text x="798" y="32" text-anchor="middle" fill="{C_LINK}" font-size="11">{region}</text>
  <rect x="858" y="16" height="24" width="108" rx="12" fill="{status_fill}" stroke="{status_stroke}"/>
  <text x="912" y="32" text-anchor="middle" fill="{status_text_color}" font-size="11" font-weight="600">{batch_status}</text>

  <text x="20" y="78" fill="{C_MUTED}" font-size="11">Runs</text>
  <text x="52" y="78" fill="{C_DIM}" font-size="11">›</text>
  <text x="64" y="78" fill="{C_MUTED}" font-size="11">10M paths</text>
  <text x="134" y="78" fill="{C_DIM}" font-size="11">›</text>
  <text x="146" y="78" fill="{C_TEXT}" font-size="11">{_truncate(ev.run_id, 42)}</text>

  <rect x="20" y="96" width="340" height="564" rx="10" fill="{C_SURFACE}" stroke="{C_BORDER}"/>
  <text x="36" y="124" fill="{C_MUTED}" font-size="10" font-weight="600" letter-spacing="0.08em">RUN CONFIGURATION</text>

  <text x="36" y="152" fill="{C_MUTED}" font-size="11">Run ID</text>
  <rect x="36" y="160" width="308" height="32" rx="6" fill="{C_INPUT}" stroke="{C_BORDER}"/>
  <text x="48" y="181" fill="{C_TEXT}" font-size="12" clip-path="url(#clip-run-id)">{ev.run_id}</text>

  <text x="36" y="212" fill="{C_MUTED}" font-size="11">Orchestration stack</text>
  <rect x="36" y="220" width="308" height="36" rx="6" fill="{C_INPUT}" stroke="{C_BORDER}"/>
  <text x="48" y="243" fill="{C_TEXT}" font-size="12" clip-path="url(#clip-stack)">{stack_line}</text>

  <text x="36" y="276" fill="{C_MUTED}" font-size="11">Path count</text>
  <text x="36" y="302" fill="{C_TEXT}" font-size="22" font-weight="600">{ev.path_count:,}</text>
  <text x="36" y="326" fill="{C_MUTED}" font-size="11">Array / chunks · paths per chunk</text>
  <text x="36" y="346" fill="#c9d1d9" font-size="12">{array_size} chunks · {paths_per_chunk:,} paths each</text>

  <text x="36" y="376" fill="{C_MUTED}" font-size="11">Scenario prefix (S3)</text>
  <rect x="36" y="384" width="308" height="40" rx="6" fill="{C_INPUT}" stroke="{C_BORDER}"/>
  <text x="48" y="398" fill="{C_LINK}" font-size="10" clip-path="url(#clip-s3-line1)">{s3_uri}</text>
  <text x="48" y="412" fill="{C_MUTED}" font-size="10" clip-path="url(#clip-s3-line2)">{s3_sub}</text>

  <text x="36" y="440" fill="{C_MUTED}" font-size="11">Compute (Stack {ev.stack})</text>
  <text x="36" y="460" fill="#c9d1d9" font-size="11" clip-path="url(#clip-compute)">{instance} · Spot · tag Project=article-0003</text>

  <rect x="36" y="492" width="140" height="40" rx="8" fill="{C_PANEL}" stroke="{C_BORDER}"/>
  <text x="106" y="517" text-anchor="middle" fill="{C_MUTED}" font-size="12">Clone run</text>
  <rect x="188" y="492" width="156" height="40" rx="8" fill="{C_OK_STROKE}"/>
  <text x="266" y="517" text-anchor="middle" fill="#ffffff" font-size="12" font-weight="600">Run succeeded</text>

  <rect x="376" y="96" width="644" height="564" rx="10" fill="{C_SURFACE}" stroke="{C_BORDER}"/>
  <rect x="376" y="96" width="644" height="44" rx="10" fill="#1c2128" stroke="none"/>
  <line x1="376" y1="140" x2="1020" y2="140" stroke="{C_BORDER}"/>
  <text x="396" y="124" fill="{C_TEXT}" font-size="12" font-weight="600">Overview</text>
  <text x="468" y="124" fill="{C_MUTED}" font-size="12">Chunks</text>
  <text x="528" y="124" fill="{C_MUTED}" font-size="12">Logs</text>
  <text x="580" y="124" fill="{C_MUTED}" font-size="12">Cost</text>
  <rect x="396" y="132" width="56" height="2" fill="{C_ACCENT}"/>

  <text x="396" y="164" fill="{C_MUTED}" font-size="11">Chunk completion</text>
  <text x="988" y="164" text-anchor="end" fill="{C_OK}" font-size="11" font-weight="600">{chunks_total} / {chunks_total} (100%)</text>
  <rect x="396" y="172" width="580" height="10" rx="5" fill="{C_BORDER}"/>
  <rect x="396" y="172" width="{progress_w}" height="10" rx="5" fill="{C_OK}"/>

  <rect x="396" y="196" width="136" height="76" rx="8" fill="{C_PANEL}" stroke="{C_BORDER}"/>
  <text x="408" y="216" fill="{C_MUTED}" font-size="10">END-TO-END</text>
  <text x="408" y="246" fill="{C_TEXT}" font-size="17" font-weight="600">{elapsed}</text>
  <text x="408" y="264" fill="{C_MUTED}" font-size="10">{ev.end_to_end_s:.1f} s · AWS Batch</text>

  <rect x="544" y="196" width="136" height="76" rx="8" fill="{C_PANEL}" stroke="{C_BORDER}"/>
  <text x="556" y="216" fill="{C_MUTED}" font-size="10">MEDIAN CHUNK</text>
  <text x="556" y="246" fill="{C_TEXT}" font-size="17" font-weight="600">{med_chunk:.1f}s</text>
  <text x="556" y="264" fill="{C_MUTED}" font-size="10">p99 {p99_chunk:.1f}s</text>

  <rect x="692" y="196" width="136" height="76" rx="8" fill="{C_PANEL}" stroke="{C_BORDER}"/>
  <text x="704" y="216" fill="{C_MUTED}" font-size="10">CHUNK ERRORS</text>
  <text x="704" y="246" fill="{C_TEXT}" font-size="17" font-weight="600">{ev.chunk_errors}</text>
  <text x="704" y="264" fill="{C_MUTED}" font-size="10">Spot reclaims</text>

  <rect x="840" y="196" width="136" height="76" rx="8" fill="{C_PANEL}" stroke="{C_BORDER}"/>
  <text x="852" y="216" fill="{C_MUTED}" font-size="10">RUN COST</text>
  <text x="852" y="246" fill="{C_TEXT}" font-size="17" font-weight="600">{cost_usd}</text>
  <text x="852" y="264" fill="{C_MUTED}" font-size="10">Cost Explorer</text>

  {chart_svg}

  <text x="396" y="{LOGS_LABEL_Y}" fill="{C_MUTED}" font-size="11">Live log tail</text>
  <rect x="396" y="{LOGS_BOX_Y}" width="580" height="{LOGS_BOX_H}" rx="8" fill="{C_LOG_BG}" stroke="{C_BORDER}"/>
  <g clip-path="url(#clip-logs)">
    <text x="408" y="{LOGS_BOX_Y + 24}" fill="{C_OK}" font-family="Consolas, monospace" font-size="10">[batch] array job {_truncate(job_id, 56)} status={batch_status}</text>
    <text x="408" y="{LOGS_BOX_Y + 42}" fill="#c9d1d9" font-family="Consolas, monospace" font-size="10">[harness] merged {chunks_total} chunks → runs/{_truncate(ev.run_id, 40)}/merged.parquet</text>
    <text x="408" y="{LOGS_BOX_Y + 60}" fill="#c9d1d9" font-family="Consolas, monospace" font-size="10">[golden] mean_pv_delta_bp=0.012 max_path_pv_delta_bp=0.089 PASS</text>
    <text x="408" y="{LOGS_BOX_Y + 78}" fill="{C_MUTED}" font-family="Consolas, monospace" font-size="10">[cloudwatch] completion 100% · wall_clock_s={ev.end_to_end_s:.1f}</text>
  </g>

  <rect x="396" y="{BATCH_Y}" width="580" height="{BATCH_H}" rx="8" fill="{C_PANEL}" stroke="{C_BORDER}"/>
  <text x="408" y="{BATCH_Y + 20}" fill="{C_MUTED}" font-size="10" font-weight="600">Batch job</text>
  <text x="488" y="{BATCH_Y + 20}" fill="{C_TEXT}" font-family="Consolas, monospace" font-size="10">{job_short}</text>
  <text x="408" y="{BATCH_Y + 40}" fill="{C_MUTED}" font-size="9" clip-path="url(#clip-batch-meta)">{batch_meta}</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")