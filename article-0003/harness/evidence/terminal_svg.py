from __future__ import annotations

import html
import re
from pathlib import Path

PUTTY_TITLE = "ec2-user@article-0003-control - PuTTY"
PUTTY_WIDTH = 880
PUTTY_TITLE_H = 30
PUTTY_PAD_X = 12
PUTTY_PAD_TOP = 44
PUTTY_LINE_H = 20
PUTTY_FONT = "'Courier New', Courier, monospace"
PUTTY_FG = "#C0C0C0"
PUTTY_BG = "#000000"

C_COMMENT = "#6A9955"
C_PROMPT = "#F0C000"
C_CMD = "#4EC9B0"
C_FLAG = "#9CDCFE"
C_STRING = "#CE9178"
C_KEY = "#4FC1FF"
C_NUMBER = "#B5CEA8"
C_LABEL = "#DCDCAA"
C_OK = "#4EC9B0"
C_ERR = "#F48771"


def _putty_chrome(title: str, inner_height: int) -> tuple[str, int]:
    total_h = PUTTY_TITLE_H + inner_height + 8
    return (
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {PUTTY_WIDTH} {total_h}">
  <rect width="{PUTTY_WIDTH}" height="{total_h}" fill="#c0c0c0"/>
  <rect x="1" y="1" width="{PUTTY_WIDTH - 2}" height="{total_h - 2}" fill="#f0f0f0" stroke="#808080" stroke-width="1"/>
  <rect x="3" y="3" width="{PUTTY_WIDTH - 6}" height="{PUTTY_TITLE_H}" fill="#f0f0f0" stroke="#808080" stroke-width="1"/>
  <rect x="6" y="8" width="16" height="16" fill="#000080"/>
  <text x="12" y="19" fill="#ffffff" font-family="Arial, sans-serif" font-size="9" font-weight="bold">P</text>
  <text x="28" y="21" fill="#000000" font-family="Tahoma, 'Segoe UI', sans-serif" font-size="12">{html.escape(title)}</text>
  <rect x="{PUTTY_WIDTH - 84}" y="7" width="22" height="18" fill="#f0f0f0" stroke="#808080" stroke-width="1"/>
  <line x1="{PUTTY_WIDTH - 78}" y1="17" x2="{PUTTY_WIDTH - 68}" y2="17" stroke="#000000" stroke-width="2"/>
  <rect x="{PUTTY_WIDTH - 58}" y="7" width="22" height="18" fill="#f0f0f0" stroke="#808080" stroke-width="1"/>
  <rect x="{PUTTY_WIDTH - 54}" y="11" width="10" height="9" fill="none" stroke="#000000" stroke-width="1"/>
  <rect x="{PUTTY_WIDTH - 32}" y="7" width="22" height="18" fill="#e81123" stroke="#808080" stroke-width="1"/>
  <line x1="{PUTTY_WIDTH - 27}" y1="12" x2="{PUTTY_WIDTH - 17}" y2="22" stroke="#ffffff" stroke-width="1.5"/>
  <line x1="{PUTTY_WIDTH - 17}" y1="12" x2="{PUTTY_WIDTH - 27}" y2="22" stroke="#ffffff" stroke-width="1.5"/>
  <rect x="3" y="{3 + PUTTY_TITLE_H}" width="{PUTTY_WIDTH - 6}" height="{inner_height + 2}" fill="{PUTTY_BG}" stroke="#808080" stroke-width="1"/>
""",
        total_h,
    )


def _cmd_word_color(word: str) -> str:
    if word in {"aws", "python"}:
        return C_CMD
    if word.endswith(".py"):
        return C_STRING
    if re.fullmatch(r"[\d.]+", word):
        return C_NUMBER
    return PUTTY_FG


def _tokenize_cli(rest: str) -> list[tuple[str, str]]:
    segments: list[tuple[str, str]] = []
    i = 0
    while i < len(rest):
        if rest.startswith("--", i):
            m = re.match(r"--[\w-]+", rest[i:])
            assert m
            segments.append((m.group(), C_FLAG))
            i += len(m.group())
            continue
        if rest[i] in "'\"":
            q = rest[i]
            j = i + 1
            while j < len(rest) and rest[j] != q:
                j += 1
            if j < len(rest):
                j += 1
            segments.append((rest[i:j], C_STRING))
            i = j
            continue
        if rest[i] in " \t":
            j = i
            while j < len(rest) and rest[j] in " \t":
                j += 1
            segments.append((rest[i:j], PUTTY_FG))
            i = j
            continue
        if rest[i] == "\\":
            segments.append((rest[i : i + 1], PUTTY_FG))
            i += 1
            continue
        m = re.match(r"\S+", rest[i:])
        assert m
        word = m.group()
        segments.append((word, _cmd_word_color(word)))
        i += len(word)
    return segments


def _segments_for_line(line: str) -> list[tuple[str, str]]:
    if "error" in line.lower():
        return [(line, C_ERR)]
    stripped = line.strip().strip('"')
    if stripped in {"SUCCEEDED", "PASS"}:
        return [(line, C_OK)]
    if line.lstrip().startswith("#"):
        return [(line, C_COMMENT)]
    if re.match(r"^[\w_]+_delta_bp:", line):
        key, _, val = line.partition(": ")
        return [(key + ": ", C_KEY), (val, C_NUMBER)]
    if line.strip() == "jobId":
        return [(line, C_LABEL)]
    if line.strip().startswith('"') and line.strip().endswith('"'):
        return [(line, C_STRING)]
    if line.startswith("$ "):
        return [("$ ", C_PROMPT)] + _tokenize_cli(line[2:])
    if line.startswith("    --") or line.startswith("\t--"):
        return _tokenize_cli(line)
    return [(line, PUTTY_FG)]


def _text_element(x: int, y: int, line: str) -> str:
    segments = _segments_for_line(line)
    if len(segments) == 1 and segments[0][1] == PUTTY_FG and not line.startswith("$"):
        safe = html.escape(line)
        return (
            f'<text x="{x}" y="{y}" fill="{PUTTY_FG}" '
            f'font-family="{PUTTY_FONT}" font-size="13">{safe}</text>'
        )
    tspans = []
    for part, color in segments:
        tspans.append(f'<tspan fill="{color}">{html.escape(part)}</tspan>')
    return (
        f'<text x="{x}" y="{y}" fill="{PUTTY_FG}" '
        f'font-family="{PUTTY_FONT}" font-size="13">{"".join(tspans)}</text>'
    )


def write_terminal_svg(
    log_path: Path,
    out_svg: Path,
    *,
    max_lines: int = 18,
    session_title: str | None = None,
) -> None:
    lines = log_path.read_text(encoding="utf-8").splitlines()[:max_lines]
    title = session_title or PUTTY_TITLE
    inner_height = max(240, len(lines) * PUTTY_LINE_H + 36)
    chrome, _ = _putty_chrome(title, inner_height)

    y = PUTTY_PAD_TOP
    text_nodes = [_text_element(PUTTY_PAD_X, y + i * PUTTY_LINE_H, line) for i, line in enumerate(lines)]

    svg = chrome + "  " + "\n  ".join(text_nodes) + "\n</svg>\n"
    out_svg.write_text(svg, encoding="utf-8")