"""
Turn the prepped grayscale portrait into an animated ASCII-art SVG.

- Downsamples the image to roughly 100x53 characters (character cells
  are taller than wide, so we correct for that when sampling).
- Maps brightness -> a single ramp " .`:-=+*cs#%@" (space = background,
  darkest pixels get the densest glyph).
- Every row is wrapped in its own <g>, clipped by an animated <rect>
  that wipes left-to-right, so the whole thing "types" itself in top
  to bottom, one row at a time. A small block "cursor" rides the edge
  of the wipe. It plays once and freezes on the finished frame.

Usage:
    python scripts/make_ascii_svg.py [input.png] [output.svg]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

RAMP = " .`:-=+*cs#%@"  # space = background, index increases with darkness

COLS = 100
ROWS = 53

CHAR_W = 8.2   # px per character cell, horizontal
CHAR_H = 16    # px per character cell, vertical
FONT_SIZE = 15

ROW_DURATION = 0.9      # seconds for one row's wipe to complete
ROW_STAGGER = 0.12      # seconds between the start of each row's wipe

DEFAULT_INPUT = "source-prepped.png"
DEFAULT_OUTPUT = "avi-ascii.svg"


def sample_to_grid(image_path: str) -> np.ndarray:
    """Downsample the grayscale image to COLS x ROWS brightness values."""
    img = Image.open(image_path).convert("L")

    # Character cells are taller than wide, so the COLSxROWS grid doesn't
    # have the same aspect ratio as the rendered pixels (COLS*CHAR_W x
    # ROWS*CHAR_H). Center-crop the source to that target aspect first so
    # the portrait isn't stretched when it's squeezed into the grid.
    target_aspect = (COLS * CHAR_W) / (ROWS * CHAR_H)
    src_w, src_h = img.size
    src_aspect = src_w / src_h
    if src_aspect > target_aspect:
        new_w = round(src_h * target_aspect)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    else:
        new_h = round(src_w / target_aspect)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))

    resized = img.resize((COLS, ROWS), Image.LANCZOS)
    return np.array(resized, dtype=np.float32)


def grid_to_ascii_rows(grid: np.ndarray) -> list[str]:
    rows = []
    ramp_max = len(RAMP) - 1
    for row in grid:
        chars = []
        for brightness in row:
            # Darker pixel (low brightness) -> denser glyph.
            idx = int((255 - brightness) / 255 * ramp_max)
            idx = max(0, min(ramp_max, idx))
            chars.append(RAMP[idx])
        rows.append("".join(chars))
    return rows


def escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def build_svg(rows: list[str]) -> str:
    width = round(COLS * CHAR_W)
    height = ROWS * CHAR_H + 20

    defs_clips = []
    row_groups = []

    for i, row_text in enumerate(rows):
        y_baseline = 20 + i * CHAR_H + CHAR_H * 0.75
        clip_id = f"wipe{i}"
        start = i * ROW_STAGGER
        end = start + ROW_DURATION

        # Clip rect wipes from 0 width to full width, then holds.
        defs_clips.append(f"""
    <clipPath id="{clip_id}">
      <rect x="0" y="{20 + i * CHAR_H}" width="0" height="{CHAR_H}">
        <animate attributeName="width" from="0" to="{width}"
                 begin="{start}s" dur="{ROW_DURATION}s"
                 fill="freeze" calcMode="linear" />
      </rect>
    </clipPath>""")

        safe_text = escape_xml(row_text)
        row_groups.append(f"""
    <g clip-path="url(#{clip_id})">
      <text x="0" y="{y_baseline}" class="ascii-row">{safe_text}</text>
      <rect class="cursor" y="{20 + i * CHAR_H}" width="{CHAR_W}" height="{CHAR_H}">
        <animate attributeName="x" from="0" to="{width}"
                 begin="{start}s" dur="{ROW_DURATION}s"
                 fill="freeze" calcMode="linear" />
        <animate attributeName="opacity" from="1" to="0"
                 begin="{end}s" dur="0.01s" fill="freeze" />
      </rect>
    </g>""")

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}"
     width="{width}" height="{height}" font-family="monospace">
  <defs>{''.join(defs_clips)}
  </defs>
  <style>
    .ascii-row {{ fill: #c9d1d9; font-size: {FONT_SIZE}px; white-space: pre; }}
    .cursor {{ fill: #39d353; }}
  </style>
  <rect x="0" y="0" width="{width}" height="{height}" fill="#0d1117" />
  {''.join(row_groups)}
</svg>"""
    return svg


def main() -> None:
    input_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_INPUT
    output_path = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_OUTPUT

    if not Path(input_path).exists():
        print(f"Input image not found: {input_path}")
        print("Run scripts/prep_photo.py first.")
        sys.exit(1)

    grid = sample_to_grid(input_path)
    rows = grid_to_ascii_rows(grid)
    svg = build_svg(rows)
    Path(output_path).write_text(svg)
    print(f"Wrote {output_path} ({COLS}x{ROWS} chars)")


if __name__ == "__main__":
    main()
