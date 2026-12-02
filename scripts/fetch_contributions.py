"""
Fetch the public contributions graph for a GitHub user without a token
or the GraphQL API -- GitHub serves a plain HTML fragment of the
calendar at /users/<username>/contributions that doesn't require auth.

Parses each day cell with BeautifulSoup and writes data/contributions.json
with the raw per-day counts plus some derived stats (current streak,
longest streak, best single day, totals by month).

Usage:
    python scripts/fetch_contributions.py [username]

Exit code is non-zero if the page couldn't be fetched/parsed, so the
caller (make_sample_data.py, or you, by hand) can fall back to sample
data.
"""
import json
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup

DEFAULT_USERNAME = "daking24"
OUTPUT_PATH = Path("data/contributions.json")


def fetch_html(username: str) -> str:
    url = f"https://github.com/users/{username}/contributions"
    resp = requests.get(url, headers={"User-Agent": "profile-readme-bot"}, timeout=15)
    resp.raise_for_status()
    return resp.text


def parse_days(html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    days = []
    # GitHub renders each day as a <td> (older markup) or <table-cell>/rect
    # style elements depending on markup version; the common thread is a
    # data-date attribute and either data-level or data-count.
    cells = soup.select("td.ContributionCalendar-day, [data-date]")
    for cell in cells:
        data_date = cell.get("data-date")
        if not data_date:
            continue
        count = cell.get("data-count") or cell.get("data-level")
        try:
            count = int(count) if count is not None else 0
        except ValueError:
            count = 0
        days.append({"date": data_date, "count": count})

    days.sort(key=lambda d: d["date"])
    return days


def compute_stats(days: list[dict]) -> dict:
    if not days:
        return {
            "current_streak": 0,
            "longest_streak": 0,
            "best_day": None,
            "monthly_totals": {},
        }

    current_streak = 0
    longest_streak = 0
    running = 0
    best_day = {"date": None, "count": -1}
    monthly_totals: dict[str, int] = defaultdict(int)

    for day in days:
        count = day["count"]
        if count > 0:
            running += 1
            longest_streak = max(longest_streak, running)
        else:
            running = 0

        if count > best_day["count"]:
            best_day = {"date": day["date"], "count": count}

        month_key = day["date"][:7]  # "YYYY-MM"
        monthly_totals[month_key] += count

    # Current streak = run of contributing days ending at the most recent
    # day that isn't in the future.
    today = date.today().isoformat()
    past_days = [d for d in days if d["date"] <= today]
    for day in reversed(past_days):
        if day["count"] > 0:
            current_streak += 1
        else:
            break

    return {
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "best_day": best_day,
        "monthly_totals": dict(sorted(monthly_totals.items())),
    }


def main() -> None:
    username = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_USERNAME

    try:
        html = fetch_html(username)
        days = parse_days(html)
        if not days:
            raise ValueError("no day cells parsed from contributions page")
    except Exception as exc:  # noqa: BLE001 - we want any failure to fall back
        print(f"Could not fetch/parse contributions for {username}: {exc}")
        sys.exit(1)

    stats = compute_stats(days)
    payload = {
        "username": username,
        "days": days,
        **stats,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {OUTPUT_PATH} ({len(days)} days)")


if __name__ == "__main__":
    main()
