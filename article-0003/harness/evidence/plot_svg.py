from __future__ import annotations

import csv
import math
from collections.abc import Callable
from pathlib import Path

from harness.evidence.stats import percentile_seconds

STACK_LABEL = {"B": "Batch B", "M": "Map M", "F": "Fargate F"}
STACK_COLOR = {"B": "#2563eb", "M": "#7c3aed", "F": "#059669"}
_CHART_BG = '  <rect width="640" height="400" fill="#ffffff"/>'


def _tick_values(vmax: float, vmin: float = 0.0, target: int = 5) -> list[float]:
    span = vmax - vmin
    if span <= 0:
        return [vmin]
    rough = span / max(target - 1, 1)
    mag = 10 ** math.floor(math.log10(rough)) if rough > 0 else 1.0
    norm = rough / mag
    if norm <= 1:
        step = mag
    elif norm <= 2:
        step = 2 * mag
    elif norm <= 5:
        step = 5 * mag
    else:
        step = 10 * mag
    start = math.floor(vmin / step) * step
    ticks: list[float] = []
    t = start
    while t <= vmax + step * 0.001:
        if t >= vmin - step * 0.001:
            ticks.append(round(t, 10))
        t += step
    if vmin <= 0 <= vmax and not any(abs(x) < step * 0.001 for x in ticks):
        ticks.insert(0, 0.0)
    return ticks


def _y_axis_svg(
    base_x: int,
    base_y: int,
    top_y: int,
    chart_w: int,
    vmax: float,
    *,
    vmin: float = 0.0,
    fmt: Callable[[float], str] | None = None,
) -> str:
    fmt = fmt or (lambda v: f"{v:.0f}")
    parts: list[str] = []
    for t in _tick_values(vmax, vmin):
        if vmax == vmin:
            y = float(base_y)
        else:
            y = base_y - (t - vmin) / (vmax - vmin) * (base_y - top_y)
        parts.append(
            f'<line x1="{base_x}" y1="{y:.1f}" x2="{base_x + chart_w}" y2="{y:.1f}" '
            f'stroke="#e2e8f0" stroke-dasharray="4 4"/>'
        )
        parts.append(f'<line x1="{base_x - 5}" y1="{y:.1f}" x2="{base_x}" y2="{y:.1f}" stroke="#94a3b8"/>')
        parts.append(
            f'<text x="{base_x - 8}" y="{y + 4:.0f}" text-anchor="end" fill="#64748b" font-size="10">{fmt(t)}</text>'
        )
    return "".join(parts)


def _x_numeric_axis_svg(
    base_x: int,
    base_y: int,
    chart_w: int,
    vmax: float,
    *,
    vmin: float = 0.0,
    fmt: Callable[[float], str] | None = None,
) -> str:
    fmt = fmt or (lambda v: f"{v:.0f}")
    parts: list[str] = []
    for t in _tick_values(vmax, vmin):
        if vmax == vmin:
            x = float(base_x)
        else:
            x = base_x + (t - vmin) / (vmax - vmin) * chart_w
        parts.append(f'<line x1="{x:.1f}" y1="{base_y}" x2="{x:.1f}" y2="{base_y + 5}" stroke="#94a3b8"/>')
        parts.append(
            f'<text x="{x:.1f}" y="{base_y + 18}" text-anchor="middle" fill="#64748b" font-size="10">{fmt(t)}</text>'
        )
    return "".join(parts)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def chart_median_p99_by_stack(csv_path: Path, out_svg: Path) -> None:
    rows = _read_csv(csv_path)
    stacks = ["B", "M", "F"]
    medians: list[float] = []
    p99s: list[float] = []
    for s in stacks:
        e2e = [float(r["end_to_end_s"]) for r in rows if r["stack"] == s and int(r["path_count"]) == 10_000_000]
        if len(e2e) != 3:
            raise ValueError(f"stack {s} at 10M needs 3 runs, got {len(e2e)}")
        medians.append(percentile_seconds(e2e, 50))
        p99s.append(percentile_seconds(e2e, 99))

    ymax = max(max(medians), max(p99s)) * 1.15
    chart_h, chart_w, base_y, base_x = 240, 480, 320, 100
    bar_group_w = chart_w // len(stacks)
    bars = []
    for i, s in enumerate(stacks):
        cx = base_x + i * bar_group_w + bar_group_w // 4
        for val, color, dx in ((medians[i], STACK_COLOR[s], 0), (p99s[i], "#334155", 28)):
            h = (val / ymax) * chart_h if ymax else 0
            bars.append(
                f'<rect x="{cx + dx}" y="{base_y - h:.1f}" width="24" height="{h:.1f}" fill="{color}"/>'
            )
            bars.append(f'<text x="{cx + dx + 12}" y="{base_y - h - 6:.0f}" text-anchor="middle" font-size="10">{val:.1f}</text>')
        tick_x = cx + 26
        bars.append(
            f'<line x1="{tick_x}" y1="{base_y}" x2="{tick_x}" y2="{base_y + 5}" stroke="#94a3b8"/>'
        )
        bars.append(
            f'<text x="{tick_x}" y="{base_y + 20}" text-anchor="middle" fill="#64748b" font-size="10">{STACK_LABEL[s]}</text>'
        )

    top_y = 80
    y_grid = _y_axis_svg(base_x, base_y, top_y, chart_w, ymax, fmt=lambda v: f"{v:.0f}")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" font-family="Segoe UI, sans-serif" font-size="12">
{_CHART_BG}
  <text x="320" y="28" text-anchor="middle" font-size="14" font-weight="600" fill="#0f172a">End-to-end wall-clock @ 10M paths (bar)</text>
  <text x="320" y="48" text-anchor="middle" fill="#64748b">n=3 runs per stack @ 10M paths; colored=median E2E, dark=p99 E2E</text>
  {y_grid}
  <line x1="{base_x}" y1="{base_y}" x2="{base_x + chart_w}" y2="{base_y}" stroke="#334155" stroke-width="1.25"/>
  <line x1="{base_x}" y1="{top_y}" x2="{base_x}" y2="{base_y}" stroke="#334155" stroke-width="1.25"/>
  <text x="330" y="378" text-anchor="middle" fill="#334155">Stack</text>
  <text x="24" y="200" text-anchor="middle" transform="rotate(-90 24 200)" fill="#334155">Wall-clock (s)</text>
  {''.join(bars)}
  <text x="420" y="72" font-size="10" fill="#334155">■ median run E2E</text>
  <text x="420" y="88" font-size="10" fill="#334155">■ p99 run E2E</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")


def chart_chunk_timeline(raw_dir: Path, out_svg: Path, *, stack: str = "B", path_count: int = 10_000_000, run_index: int = 1) -> None:
    from harness.evidence.schema import evidence_filename, RunEvidence

    ev = RunEvidence.from_path(raw_dir / evidence_filename(stack, path_count, run_index))
    times = ev.chunk_wall_seconds
    cum = []
    total = 0.0
    for t in times:
        total += t
        cum.append(total / 60.0)
    xmax = cum[-1] if cum else 1
    n_chunks = max(len(cum) - 1, 1)
    chart_w, chart_h, bx, by = 500, 220, 80, 310
    top_y = 70
    y_vmax = float(len(cum) - 1) if cum else 1.0
    pts = []
    for i, y in enumerate(cum):
        x = bx + (y / xmax) * chart_w if xmax else bx
        pts.append(f"{x:.1f},{by - (i / n_chunks) * chart_h:.1f}")
    path_d = "M " + " L ".join(pts) if pts else ""
    fill_d = path_d + f" L {bx + chart_w} {by} L {bx} {by} Z" if pts else ""

    y_grid = _y_axis_svg(bx, by, top_y, chart_w, y_vmax, fmt=lambda v: f"{int(v)}")
    x_ticks = _x_numeric_axis_svg(bx, by, chart_w, xmax, fmt=lambda v: f"{v:.0f}")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" font-family="Segoe UI, sans-serif" font-size="12">
{_CHART_BG}
  <text x="320" y="28" text-anchor="middle" font-size="14" font-weight="600" fill="#0f172a">Cumulative chunks complete — stack {stack} run {run_index} @ {path_count}</text>
  <text x="320" y="48" text-anchor="middle" fill="#64748b">area: chunk index vs elapsed minutes (sum of chunk_wall_seconds)</text>
  {y_grid}
  <line x1="{bx}" y1="{by}" x2="{bx + chart_w}" y2="{by}" stroke="#334155" stroke-width="1.25"/>
  <line x1="{bx}" y1="{top_y}" x2="{bx}" y2="{by}" stroke="#334155" stroke-width="1.25"/>
  <path d="{fill_d}" fill="#93c5fd" opacity="0.45"/>
  <path d="{path_d}" fill="none" stroke="#1d4ed8" stroke-width="2"/>
  {x_ticks}
  <text x="330" y="378" text-anchor="middle" fill="#334155">Elapsed (minutes)</text>
  <text x="24" y="190" text-anchor="middle" transform="rotate(-90 24 190)" fill="#334155">Chunks completed</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")


def chart_cost_stacked(csv_path: Path, out_svg: Path, cost_breakdown_path: Path | None = None) -> None:
    """If cost_breakdown_path JSON exists, stack compute/orchestration/s3; else single segment from usd_run."""
    rows = _read_csv(csv_path)
    stacks = ["B", "M", "F"]
    totals: dict[str, float] = {}
    for s in stacks:
        vals = [
            float(r["usd_run"])
            for r in rows
            if r["stack"] == s and int(r["path_count"]) == 10_000_000 and r["usd_run"] != ""
        ]
        if len(vals) != 3:
            raise ValueError(f"need usd_run on 3 runs at 10M for stack {s}")
        totals[s] = sum(vals) / len(vals)

    import json

    segments = ["compute", "orchestration", "s3"]
    seg_colors = {"compute": "#2563eb", "orchestration": "#7c3aed", "s3": "#ea580c"}
    breakdown: dict[str, dict[str, float]] = {}
    if cost_breakdown_path and cost_breakdown_path.is_file():
        breakdown = json.loads(cost_breakdown_path.read_text(encoding="utf-8"))
    else:
        for s in stacks:
            breakdown[s] = {"compute": totals[s], "orchestration": 0.0, "s3": 0.0}

    ymax = max(totals.values()) * 1.2 if totals else 1
    axis_x, by, bw, chart_h = 80, 310, 120, 200
    chart_w = 480
    top_y = by - chart_h
    parts = []
    for i, s in enumerate(stacks):
        x = 120 + i * (bw + 40)
        y_cursor = by
        for seg in segments:
            val = float(breakdown.get(s, {}).get(seg, 0))
            h = (val / ymax) * chart_h if ymax else 0
            y_cursor -= h
            parts.append(f'<rect x="{x}" y="{y_cursor:.1f}" width="80" height="{h:.1f}" fill="{seg_colors[seg]}"/>')
        tick_x = x + 40
        parts.append(f'<line x1="{tick_x}" y1="{by}" x2="{tick_x}" y2="{by + 5}" stroke="#94a3b8"/>')
        parts.append(
            f'<text x="{tick_x}" y="{by + 20}" text-anchor="middle" fill="#64748b" font-size="10">{STACK_LABEL[s]}</text>'
        )
        parts.append(
            f'<text x="{tick_x}" y="{top_y - 8}" text-anchor="middle" fill="#334155" font-size="10">${totals[s]:.2f} avg</text>'
        )

    y_grid = _y_axis_svg(axis_x, by, top_y, chart_w, ymax, fmt=lambda v: f"${v:.0f}")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 400" font-family="Segoe UI, sans-serif" font-size="12">
{_CHART_BG}
  <text x="320" y="28" text-anchor="middle" font-size="14" font-weight="600" fill="#0f172a">USD per run @ 10M paths (stacked bar)</text>
  <text x="320" y="48" text-anchor="middle" fill="#64748b">mean of 3 runs; segments from results/cost-breakdown-10m.json when present</text>
  {y_grid}
  <line x1="{axis_x}" y1="{by}" x2="{axis_x + chart_w}" y2="{by}" stroke="#334155" stroke-width="1.25"/>
  <line x1="{axis_x}" y1="{top_y}" x2="{axis_x}" y2="{by}" stroke="#334155" stroke-width="1.25"/>
  {''.join(parts)}
  <text x="330" y="378" text-anchor="middle" fill="#334155">Stack</text>
  <text x="24" y="200" text-anchor="middle" transform="rotate(-90 24 200)" fill="#334155">USD / run</text>
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")