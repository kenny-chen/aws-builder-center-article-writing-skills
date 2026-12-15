from __future__ import annotations

import html
from pathlib import Path


def write_terminal_svg(log_path: Path, out_svg: Path, *, max_lines: int = 18) -> None:
    lines = log_path.read_text(encoding="utf-8").splitlines()[:max_lines]
    y = 28
    text_nodes = []
    for line in lines:
        safe = html.escape(line)
        color = "#6a9955" if line.lstrip().startswith("#") else "#d4d4d4"
        if "error" in line.lower():
            color = "#f48771"
        if line.strip() in {"SUCCEEDED", "PASS"} or "PASS" in line:
            color = "#4ec9b0"
        text_nodes.append(f'<text x="16" y="{y}" fill="{color}" font-family="Consolas, monospace" font-size="12">{safe}</text>')
        y += 20
    height = max(280, y + 20)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 {height}">
  <rect width="880" height="{height}" fill="#0c0c0c"/>
  {''.join(text_nodes)}
</svg>"""
    out_svg.write_text(svg, encoding="utf-8")