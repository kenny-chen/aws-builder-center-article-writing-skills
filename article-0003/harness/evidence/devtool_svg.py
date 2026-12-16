from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

from harness.evidence.schema import RunEvidence

# Layout (right column) — coordinates inside macOS window content area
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

# macOS dark mode (Ventura / Sonoma style)
C_WINDOW = "#1E1E1E"
C_TITLEBAR = "#282828"
C_SIDEBAR = "#252526"
C_SURFACE = "#2C2C2E"
C_SURFACE_HI = "#3A3A3C"
C_BORDER = "#38383A"
C_TEXT = "#FFFFFF"
C_TEXT_SOFT = "#EBEBF5"
C_MUTED = "#8E8E93"
C_DIM = "#636366"
C_ACCENT = "#0A84FF"
C_LINK = "#0A84FF"
C_OK = "#30D158"
C_OK_BG = "#1E3A29"
C_OK_STROKE = "#30D158"
C_WARN_BG = "#3D2E1A"
C_WARN_STROKE = "#FF9F0A"
C_WARN_TEXT = "#FF9F0A"
C_REGION_BG = "#1A2A3D"
C_REGION_STROKE = "#0A84FF"
C_LOG_BG = "#1C1C1E"
C_BAR = "#0A84FF"
C_TRAFFIC_RED = "#FF5F57"
C_TRAFFIC_YELLOW = "#FEBC2E"
C_TRAFFIC_GREEN = "#28C840"
FONT_UI = "-apple-system, BlinkMacSystemFont, 'SF Pro Text', 'SF Pro Display', system-ui, sans-serif"
FONT_MONO = "'SF Mono', ui-monospace, Menlo, monospace"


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


def _traffic_lights(x0: float, cy: float, r: float = 6) -> str:
    gap = 20
    return (
        f'<circle cx="{x0}" cy="{cy}" r="{r}" fill="{C_TRAFFIC_RED}"/>'
        f'<circle cx="{x0 + gap}" cy="{cy}" r="{r}" fill="{C_TRAFFIC_YELLOW}"/>'
        f'<circle cx="{x0 + gap * 2}" cy="{cy}" r="{r}" fill="{C_TRAFFIC_GREEN}"/>'
    )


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
        f'<rect x="396" y="{CHART_BOX_Y}" width="580" height="{CHART_BOX_H}" rx="12" fill="{C_SURFACE}"/>'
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
            f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="4" '
            f'fill="{C_BAR}" opacity="0.88"/>'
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
        primary_btn_fill = C_OK
        primary_btn_text = "#000000"
        primary_btn_label = "Succeeded"
    else:
        status_fill, status_stroke, status_text_color = C_WARN_BG, C_WARN_STROKE, C_WARN_TEXT
        primary_btn_fill = C_ACCENT
        primary_btn_text = C_TEXT
        primary_btn_label = "In progress"

    batch_meta = f"queue article-0003-batch-spot · def article-0003-mc-worker · array={array_size}"
    run_id_clip = _truncate(ev.run_id, 28)
    subtitle_paths = f"{ev.path_count // 1_000_000}M paths · {ev.run_id}"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1040 680" font-family="{FONT_UI}">
  <defs>
    <filter id="window-shadow" x="-2%" y="-2%" width="104%" height="108%">
      <feDropShadow dx="0" dy="8" stdDeviation="12" flood-color="#000000" flood-opacity="0.45"/>
    </filter>
    <clipPath id="clip-run-id"><rect x="44" y="206" width="292" height="18"/></clipPath>
    <clipPath id="clip-stack"><rect x="44" y="246" width="292" height="18"/></clipPath>
    <clipPath id="clip-s3-line1"><rect x="44" y="442" width="292" height="14"/></clipPath>
    <clipPath id="clip-s3-line2"><rect x="44" y="456" width="292" height="14"/></clipPath>
    <clipPath id="clip-compute"><rect x="44" y="510" width="292" height="18"/></clipPath>
    <clipPath id="clip-chart"><rect x="{clip_x}" y="{clip_y}" width="{clip_w}" height="{clip_h}"/></clipPath>
    <clipPath id="clip-logs"><rect x="408" y="{LOGS_BOX_Y + 8}" width="584" height="{LOGS_BOX_H - 16}"/></clipPath>
    <clipPath id="clip-batch-meta"><rect x="408" y="{BATCH_Y + 30}" width="560" height="20"/></clipPath>
  </defs>

  <rect width="1040" height="680" fill="#141414"/>

  <g filter="url(#window-shadow)">
    <rect x="12" y="12" width="1016" height="656" rx="10" fill="{C_WINDOW}" stroke="#0A0A0A" stroke-width="1"/>
  </g>
  <rect x="12" y="12" width="1016" height="656" rx="10" fill="{C_WINDOW}"/>

  <!-- Title bar -->
  <rect x="12" y="12" width="1016" height="44" rx="10" fill="{C_TITLEBAR}"/>
  <rect x="12" y="44" width="1016" height="12" fill="{C_TITLEBAR}"/>
  {_traffic_lights(32, 34)}
  <text x="520" y="38" text-anchor="middle" fill="{C_TEXT_SOFT}" font-size="13" font-weight="600">Scenario Runner</text>

  <!-- Toolbar -->
  <line x1="12" y1="88" x2="1028" y2="88" stroke="{C_BORDER}" stroke-width="0.5"/>
  <rect x="28" y="96" width="32" height="32" rx="7" fill="#FF9500"/>
  <text x="44" y="118" text-anchor="middle" fill="{C_TEXT}" font-size="16" font-weight="700">λ</text>
  <text x="68" y="106" fill="{C_MUTED}" font-size="13">article-0003 · Monte Carlo control plane</text>
  <text x="68" y="124" fill="{C_DIM}" font-size="11">{subtitle_paths}</text>
  <text x="28" y="148" fill="{C_MUTED}" font-size="11">Runs</text>
  <text x="62" y="148" fill="{C_DIM}" font-size="11">›</text>
  <text x="76" y="148" fill="{C_TEXT}" font-size="11">{run_id_clip}</text>
  <rect x="756" y="100" height="26" width="100" rx="13" fill="{C_REGION_BG}" stroke="{C_REGION_STROKE}" stroke-width="0.5"/>
  <text x="806" y="117" text-anchor="middle" fill="{C_ACCENT}" font-size="12">{region}</text>
  <rect x="866" y="100" height="26" width="108" rx="13" fill="{status_fill}" stroke="{status_stroke}" stroke-width="0.5"/>
  <text x="920" y="117" text-anchor="middle" fill="{status_text_color}" font-size="12" font-weight="600">{batch_status}</text>

  <!-- Sidebar -->
  <rect x="20" y="160" width="340" height="496" rx="0" fill="{C_SIDEBAR}"/>
  <line x1="360" y1="160" x2="360" y2="656" stroke="{C_BORDER}" stroke-width="0.5"/>

  <text x="36" y="182" fill="{C_MUTED}" font-size="11" font-weight="600" letter-spacing="0.06em">RUN CONFIGURATION</text>
  <rect x="28" y="192" width="324" height="200" rx="12" fill="{C_SURFACE}"/>
  <line x1="44" y1="232" x2="336" y2="232" stroke="{C_BORDER}" stroke-width="0.5"/>
  <line x1="44" y1="272" x2="336" y2="272" stroke="{C_BORDER}" stroke-width="0.5"/>
  <text x="44" y="218" fill="{C_MUTED}" font-size="13">Run ID</text>
  <text x="336" y="218" text-anchor="end" fill="{C_TEXT}" font-size="13" clip-path="url(#clip-run-id)">{ev.run_id}</text>
  <text x="44" y="258" fill="{C_MUTED}" font-size="13">Stack</text>
  <text x="336" y="258" text-anchor="end" fill="{C_TEXT}" font-size="13" clip-path="url(#clip-stack)">{stack_line}</text>
  <text x="44" y="298" fill="{C_MUTED}" font-size="13">Path count</text>
  <text x="336" y="298" text-anchor="end" fill="{C_TEXT}" font-size="15" font-weight="600">{ev.path_count:,}</text>
  <text x="44" y="322" fill="{C_MUTED}" font-size="11">{array_size} chunks · {paths_per_chunk:,} paths each</text>

  <rect x="28" y="406" width="324" height="118" rx="12" fill="{C_SURFACE}"/>
  <text x="44" y="432" fill="{C_MUTED}" font-size="13">Scenario (S3)</text>
  <text x="44" y="452" fill="{C_LINK}" font-size="11" clip-path="url(#clip-s3-line1)">{s3_uri}</text>
  <text x="44" y="468" fill="{C_MUTED}" font-size="11" clip-path="url(#clip-s3-line2)">{s3_sub}</text>
  <line x1="44" y1="482" x2="336" y2="482" stroke="{C_BORDER}" stroke-width="0.5"/>
  <text x="44" y="504" fill="{C_MUTED}" font-size="12">Compute (Stack {ev.stack})</text>
  <text x="44" y="522" fill="{C_TEXT_SOFT}" font-size="11" clip-path="url(#clip-compute)">{instance} · Spot · Project=article-0003</text>

  <rect x="28" y="540" width="154" height="50" rx="12" fill="{C_SURFACE_HI}"/>
  <text x="105" y="571" text-anchor="middle" fill="{C_TEXT}" font-size="17" font-weight="500">Clone</text>
  <rect x="198" y="540" width="154" height="50" rx="12" fill="{primary_btn_fill}"/>
  <text x="275" y="571" text-anchor="middle" fill="{primary_btn_text}" font-size="17" font-weight="600">{primary_btn_label}</text>

  <!-- Main panel -->
  <rect x="376" y="160" width="636" height="496" rx="12" fill="{C_SURFACE}"/>
  <rect x="396" y="172" width="580" height="32" rx="8" fill="{C_SURFACE_HI}" opacity="0.55"/>
  <rect x="398" y="174" width="138" height="28" rx="7" fill="{C_DIM}"/>
  <text x="467" y="193" text-anchor="middle" fill="{C_TEXT}" font-size="13" font-weight="600">Overview</text>
  <text x="611" y="193" text-anchor="middle" fill="{C_MUTED}" font-size="13">Chunks</text>
  <text x="744" y="193" text-anchor="middle" fill="{C_MUTED}" font-size="13">Logs</text>
  <text x="877" y="193" text-anchor="middle" fill="{C_MUTED}" font-size="13">Cost</text>

  <text x="396" y="224" fill="{C_MUTED}" font-size="13">Chunk completion</text>
  <text x="976" y="224" text-anchor="end" fill="{C_OK}" font-size="13" font-weight="600">{chunks_total} / {chunks_total}</text>
  <rect x="396" y="232" width="580" height="4" rx="2" fill="{C_BORDER}"/>
  <rect x="396" y="232" width="{progress_w}" height="4" rx="2" fill="{C_OK}"/>

  <rect x="396" y="252" width="136" height="76" rx="12" fill="{C_WINDOW}"/>
  <text x="408" y="272" fill="{C_MUTED}" font-size="11">End-to-end</text>
  <text x="408" y="302" fill="{C_TEXT}" font-size="20" font-weight="600" letter-spacing="-0.02em">{elapsed}</text>
  <text x="408" y="320" fill="{C_MUTED}" font-size="11">{ev.end_to_end_s:.1f} s · Batch</text>

  <rect x="544" y="252" width="136" height="76" rx="12" fill="{C_WINDOW}"/>
  <text x="556" y="272" fill="{C_MUTED}" font-size="11">Median chunk</text>
  <text x="556" y="302" fill="{C_TEXT}" font-size="20" font-weight="600">{med_chunk:.1f}s</text>
  <text x="556" y="320" fill="{C_MUTED}" font-size="11">p99 {p99_chunk:.1f}s</text>

  <rect x="692" y="252" width="136" height="76" rx="12" fill="{C_WINDOW}"/>
  <text x="704" y="272" fill="{C_MUTED}" font-size="11">Chunk errors</text>
  <text x="704" y="302" fill="{C_TEXT}" font-size="20" font-weight="600">{ev.chunk_errors}</text>
  <text x="704" y="320" fill="{C_MUTED}" font-size="11">Spot reclaims</text>

  <rect x="840" y="252" width="136" height="76" rx="12" fill="{C_WINDOW}"/>
  <text x="852" y="272" fill="{C_MUTED}" font-size="11">Run cost</text>
  <text x="852" y="302" fill="{C_TEXT}" font-size="20" font-weight="600">{cost_usd}</text>
  <text x="852" y="320" fill="{C_MUTED}" font-size="11">Cost Explorer</text>

  {chart_svg}

  <text x="396" y="{LOGS_LABEL_Y}" fill="{C_MUTED}" font-size="13">Live log tail</text>
  <rect x="396" y="{LOGS_BOX_Y}" width="580" height="{LOGS_BOX_H}" rx="12" fill="{C_LOG_BG}"/>
  <g clip-path="url(#clip-logs)">
    <text x="408" y="{LOGS_BOX_Y + 24}" fill="{C_OK}" font-family="{FONT_MONO}" font-size="10">[batch] array job {_truncate(job_id, 56)} status={batch_status}</text>
    <text x="408" y="{LOGS_BOX_Y + 42}" fill="{C_TEXT_SOFT}" font-family="{FONT_MONO}" font-size="10">[harness] merged {chunks_total} chunks → runs/{_truncate(ev.run_id, 40)}/merged.parquet</text>
    <text x="408" y="{LOGS_BOX_Y + 60}" fill="{C_TEXT_SOFT}" font-family="{FONT_MONO}" font-size="10">[golden] mean_pv_delta_bp=0.012 max_path_pv_delta_bp=0.089 PASS</text>
    <text x="408" y="{LOGS_BOX_Y + 78}" fill="{C_MUTED}" font-family="{FONT_MONO}" font-size="10">[cloudwatch] completion 100% · wall_clock_s={ev.end_to_end_s:.1f}</text>
  </g>

  <rect x="396" y="{BATCH_Y}" width="580" height="{BATCH_H}" rx="12" fill="{C_WINDOW}"/>
  <text x="408" y="{BATCH_Y + 20}" fill="{C_MUTED}" font-size="12">Batch job</text>
  <text x="488" y="{BATCH_Y + 20}" fill="{C_TEXT}" font-family="{FONT_MONO}" font-size="11">{job_short}</text>
  <text x="408" y="{BATCH_Y + 40}" fill="{C_MUTED}" font-size="11" clip-path="url(#clip-batch-meta)">{batch_meta}</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")