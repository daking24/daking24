"""
Build a neofetch-style info card as an animated SVG.

A title bar up top, then colored "key: value" rows that fade in and
slide up into place, one after another. Set STATIC=1 to render a
single frozen frame (the fully-revealed card) instead -- useful for
quickly previewing layout changes without waiting for the animation.

Usage:
    python scripts/make_info_card.py [output.svg]
    STATIC=1 python scripts/make_info_card.py [output.svg]
"""
import os
import sys
from pathlib import Path

NAME = "Ajayi King-David"
ROLE = "Software Engineer"

# Edit these to keep the card current.
ROWS = [
    ("now", "Pageturn Club -- an AI-assisted redesign of an online book club"),
    ("stack", "AI / LLM agents, n8n, AWS, React, Node.js, Python"),
    ("highlights", "Ships AI-driven automations and full-stack web apps end to end"),
]

WIDTH = 490
PADDING = 18
TITLE_BAR_H = 34
ROW_H = 46
FONT_SIZE = 14

ROW_DURATION = 0.5
ROW_STAGGER = 0.35

DEFAULT_OUTPUT = "info-card.svg"


def escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def wrap_text(text: str, max_chars: int) -> list[str]:
    """Greedy word-wrap so long values don't spill past the card edge."""
    words = text.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if len(candidate) > max_chars and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return lines


LABEL_COL_W = 110  # x-offset where value text starts


def build_svg(static: bool) -> str:
    # Keep wrapped value lines inside the card: width left of the value
    # column, divided by an average monospace advance of ~0.6em.
    avg_char_w = FONT_SIZE * 0.6
    max_chars = int((WIDTH - PADDING - LABEL_COL_W - PADDING) / avg_char_w)
    wrapped_rows = [(label, wrap_text(value, max_chars)) for label, value in ROWS]

    header_y = TITLE_BAR_H + PADDING
    divider_y = header_y + 32

    # Each row's height grows with how many lines it wrapped to.
    row_blocks = []
    y = divider_y + 26
    for label, lines in wrapped_rows:
        row_blocks.append((label, lines, y))
        y += 20 * len(lines) + 14

    footer_y = y + 6
    height = footer_y + PADDING

    body_parts = []

    # Title bar with traffic-light dots.
    body_parts.append(f"""
  <rect x="0" y="0" width="{WIDTH}" height="{TITLE_BAR_H}" fill="#21262d" />
  <circle cx="20" cy="{TITLE_BAR_H / 2}" r="6" fill="#ff5f56" />
  <circle cx="40" cy="{TITLE_BAR_H / 2}" r="6" fill="#ffbd2e" />
  <circle cx="60" cy="{TITLE_BAR_H / 2}" r="6" fill="#27c93f" />
  <text x="{WIDTH / 2}" y="{TITLE_BAR_H / 2 + 5}" text-anchor="middle"
        class="title-text">daking24@github</text>""")

    # Name / role header (always visible, no animation -- it's the identity).
    body_parts.append(f"""
  <text x="{PADDING}" y="{header_y}" class="name-text">{escape_xml(NAME)}</text>
  <text x="{PADDING}" y="{header_y + 20}" class="role-text">{escape_xml(ROLE)}</text>
  <line x1="{PADDING}" y1="{divider_y}" x2="{WIDTH - PADDING}" y2="{divider_y}"
        stroke="#30363d" stroke-width="1" />""")

    colors = ["#39d353", "#58a6ff", "#f78166"]
    for i, (label, lines, row_y) in enumerate(row_blocks):
        color = colors[i % len(colors)]
        begin = i * ROW_STAGGER
        label_text = f"{label}:"

        group_style = "" if static else f' opacity="0"'
        animations = "" if static else f"""
        <animate attributeName="opacity" from="0" to="1"
                 begin="{begin}s" dur="{ROW_DURATION}s" fill="freeze" />
        <animateTransform attributeName="transform" type="translate"
                 from="0 10" to="0 0"
                 begin="{begin}s" dur="{ROW_DURATION}s" fill="freeze"
                 additive="sum" />"""

        value_lines_svg = "".join(
            f'<tspan x="{PADDING + LABEL_COL_W}" dy="{0 if j == 0 else 20}">{escape_xml(line)}</tspan>'
            for j, line in enumerate(lines)
        )

        body_parts.append(f"""
  <g{group_style}>{animations}
    <text x="{PADDING}" y="{row_y}" class="label-text" fill="{color}">{escape_xml(label_text)}</text>
    <text x="{PADDING + LABEL_COL_W}" y="{row_y}" class="value-text">{value_lines_svg}</text>
  </g>""")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}"
     width="{WIDTH}" height="{height}" font-family="monospace">
  <style>
    .title-text {{ fill: #8b949e; font-size: 12px; }}
    .name-text {{ fill: #e6edf3; font-size: 18px; font-weight: bold; }}
    .role-text {{ fill: #8b949e; font-size: 13px; }}
    .label-text {{ font-size: {FONT_SIZE}px; font-weight: bold; }}
    .value-text {{ fill: #c9d1d9; font-size: {FONT_SIZE}px; }}
  </style>
  <rect x="0" y="0" width="{WIDTH}" height="{height}" fill="#0d1117" />
  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" fill="none"
        stroke="#30363d" stroke-width="1" />
  {''.join(body_parts)}
</svg>"""
    return svg


def main() -> None:
    output_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUTPUT
    static = os.environ.get("STATIC") == "1"
    svg = build_svg(static)
    Path(output_path).write_text(svg)
    print(f"Wrote {output_path}{' (static frame)' if static else ''}")


if __name__ == "__main__":
    main()
