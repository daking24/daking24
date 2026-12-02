"""
Render data/contributions.json as a GitHub-style contribution heatmap,
53 weeks wide by 7 days tall, as an animated SVG.

Each box fades + slides in along its diagonal (col + row), so the
reveal sweeps corner to corner. It's a CSS keyframe animation that
plays once and holds on the final frame -- no looping.

If data/contributions.json is missing (e.g. the real fetch was
blocked), falls back to deterministic sample data so there's always
something to preview; real data shows up once the GitHub Action runs.

Usage:
    python scripts/render_heatmap_svg.py [output.svg]
"""
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

PALETTE = ["#161b22", "#0e4429", "#006d32", "#26a641", "#39d353", "#69f0a0"]

WEEKS = 53
DAYS = 7
BOX = 11
GAP = 3
MARGIN_LEFT = 30
MARGIN_TOP = 20
MARGIN_RIGHT = 20
MARGIN_BOTTOM = 70

STAGGER_PER_DIAGONAL = 0.012
BOX_DURATION = 0.35

DATA_PATH = Path("data/contributions.json")
DEFAULT_OUTPUT = "contrib-heatmap.svg"

MONTH_LABELS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def make_sample_data() -> dict:
    """Deterministic fake data, just for local previewing."""
    random.seed(24)
    today = date.today()
    start = today - timedelta(days=WEEKS * 7 - 1)
    days = []
    for i in range(WEEKS * 7):
        d = start + timedelta(days=i)
        # Bias towards weekday activity, with some zero days.
        weight = [0.5, 0.8, 0.8, 0.9, 0.8, 0.3, 0.2][d.weekday()]
        count = 0 if random.random() > weight else random.randint(0, 9)
        days.append({"date": d.isoformat(), "count": count})
    return {"username": "daking24", "days": days}


def load_data() -> tuple[dict, bool]:
    if DATA_PATH.exists():
        return json.loads(DATA_PATH.read_text()), False
    return make_sample_data(), True


def bucket_levels(days: list[dict]) -> dict[str, int]:
    """Map each day's count to a palette index 0-5 (0 = none)."""
    counts = sorted({d["count"] for d in days if d["count"] > 0})
    if not counts:
        return {d["date"]: 0 for d in days}

    # Quartile-style thresholds over the nonzero counts, like GitHub does.
    def threshold(pct: float) -> float:
        idx = min(len(counts) - 1, int(pct * len(counts)))
        return counts[idx]

    t1, t2, t3, t4 = (threshold(p) for p in (0.25, 0.5, 0.75, 1.0))

    levels = {}
    for d in days:
        c = d["count"]
        if c <= 0:
            levels[d["date"]] = 0
        elif c <= t1:
            levels[d["date"]] = 1
        elif c <= t2:
            levels[d["date"]] = 2
        elif c <= t3:
            levels[d["date"]] = 3
        elif c <= t4:
            levels[d["date"]] = 4
        else:
            levels[d["date"]] = 5
    return levels


def build_grid(days: list[dict]) -> list[list[dict | None]]:
    """Arrange the last WEEKS*7 days into a [week][weekday] grid, GitHub-style
    (columns = weeks, rows = Sun..Sat)."""
    days_sorted = sorted(days, key=lambda d: d["date"])[-WEEKS * DAYS:]
    levels = bucket_levels(days_sorted)

    grid: list[list[dict | None]] = [[None] * DAYS for _ in range(WEEKS)]
    if not days_sorted:
        return grid

    first_date = date.fromisoformat(days_sorted[0]["date"])
    # Align the first column so weekday 0 (Sunday) lines up with row 0.
    first_weekday = (first_date.weekday() + 1) % 7  # Python Mon=0 -> Sun=0
    col = 0
    row = first_weekday
    for d in days_sorted:
        if row == DAYS:
            row = 0
            col += 1
        if col >= WEEKS:
            break
        grid[col][row] = {
            "date": d["date"],
            "count": d["count"],
            "level": levels[d["date"]],
        }
        row += 1
    return grid


MIN_COLS_BETWEEN_LABELS = 3  # avoid overlapping text on short first/last months


def month_label_positions(grid: list[list[dict | None]]) -> list[tuple[int, str]]:
    labels = []
    last_month = None
    last_col = -MIN_COLS_BETWEEN_LABELS
    for col, week in enumerate(grid):
        first_real = next((cell for cell in week if cell), None)
        if not first_real:
            continue
        month = date.fromisoformat(first_real["date"]).month
        if month != last_month and col - last_col >= MIN_COLS_BETWEEN_LABELS:
            labels.append((col, MONTH_LABELS[month - 1]))
            last_month = month
            last_col = col
    return labels


def escape_xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_svg(data: dict, is_sample: bool) -> str:
    days = data["days"]
    grid = build_grid(days)

    width = MARGIN_LEFT + WEEKS * (BOX + GAP) + MARGIN_RIGHT
    height = MARGIN_TOP + DAYS * (BOX + GAP) + MARGIN_BOTTOM

    boxes = []
    max_diagonal = WEEKS + DAYS
    for col, week in enumerate(grid):
        for row, cell in enumerate(week):
            x = MARGIN_LEFT + col * (BOX + GAP)
            y = MARGIN_TOP + row * (BOX + GAP)
            level = cell["level"] if cell else 0
            color = PALETTE[level]
            diagonal = col + row
            delay = diagonal * STAGGER_PER_DIAGONAL
            title = f"{cell['date']}: {cell['count']} contributions" if cell else ""
            boxes.append(
                f'<rect class="box" x="{x}" y="{y}" width="{BOX}" height="{BOX}" '
                f'rx="2" ry="2" fill="{color}" '
                f'style="animation-delay:{delay:.3f}s">'
                + (f"<title>{escape_xml(title)}</title>" if title else "")
                + "</rect>"
            )

    month_labels = [
        f'<text x="{MARGIN_LEFT + col * (BOX + GAP)}" y="{MARGIN_TOP - 6}" class="month-label">{label}</text>'
        for col, label in month_label_positions(grid)
    ]

    weekday_labels = []
    for row, label in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        y = MARGIN_TOP + row * (BOX + GAP) + BOX - 2
        weekday_labels.append(f'<text x="2" y="{y}" class="weekday-label">{label}</text>')

    # Stats footer.
    stats = {k: data.get(k) for k in ("current_streak", "longest_streak", "best_day")}
    current_streak = stats.get("current_streak", 0) or 0
    longest_streak = stats.get("longest_streak", 0) or 0
    best_day = stats.get("best_day") or {}
    best_day_text = (
        f"{best_day['count']} on {best_day['date']}" if best_day.get("date") else "n/a"
    )
    total_contribs = sum(d["count"] for d in days)

    footer_y = MARGIN_TOP + DAYS * (BOX + GAP) + 24
    footer_text = (
        f"{total_contribs} contributions"
        f"  ·  current streak: {current_streak}d"
        f"  ·  longest streak: {longest_streak}d"
        f"  ·  best day: {best_day_text}"
    )
    if is_sample:
        footer_text += "  ·  (sample data -- real data lands after the first Action run)"

    # Legend: "Less" [boxes] "More".
    legend_y = footer_y + 22
    legend_start_x = width - MARGIN_RIGHT - (len(PALETTE) * (BOX + GAP)) - 70
    legend_parts = [f'<text x="{legend_start_x - 32}" y="{legend_y + BOX - 2}" class="legend-label">Less</text>']
    for i, color in enumerate(PALETTE):
        lx = legend_start_x + i * (BOX + GAP)
        legend_parts.append(
            f'<rect x="{lx}" y="{legend_y}" width="{BOX}" height="{BOX}" rx="2" ry="2" fill="{color}" />'
        )
    legend_parts.append(
        f'<text x="{legend_start_x + len(PALETTE) * (BOX + GAP) + 8}" y="{legend_y + BOX - 2}" class="legend-label">More</text>'
    )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}"
     width="{width}" height="{height}" font-family="monospace">
  <style>
    @keyframes box-in {{
      from {{ opacity: 0; transform: translate(-4px, -4px); }}
      to   {{ opacity: 1; transform: translate(0, 0); }}
    }}
    .box {{
      opacity: 0;
      animation: box-in {BOX_DURATION}s ease-out forwards;
    }}
    .month-label, .weekday-label, .legend-label {{ fill: #8b949e; font-size: 10px; }}
    .footer {{ fill: #8b949e; font-size: 11px; }}
  </style>
  <rect x="0" y="0" width="{width}" height="{height}" fill="#0d1117" />
  {''.join(month_labels)}
  {''.join(weekday_labels)}
  {''.join(boxes)}
  <text x="{MARGIN_LEFT}" y="{footer_y}" class="footer">{escape_xml(footer_text)}</text>
  {''.join(legend_parts)}
</svg>"""
    return svg


def main() -> None:
    output_path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_OUTPUT
    data, is_sample = load_data()
    if is_sample:
        print("data/contributions.json not found -- rendering from sample data.")
    svg = build_svg(data, is_sample)
    Path(output_path).write_text(svg)
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
