#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot of Roblox game records and writes a ranked shortlist of
the eligible games (under 25,000 total visits) most likely to pass 100,000
visits within the 30 days after the snapshot.

Method (sustained-growth projection)
------------------------------------
1. Platform gate: add up every game's daily visits per day across the whole
   snapshot. Compare the mean of the last 3 days against the mean of the
   first half of the window. When that drift is below 1.10 the platform is
   in a dead week and nothing is picked: an empty list.
2. Per eligible game, take the trailing run of nonzero daily visits (the
   tail since launch). The median of the day-to-day log changes over that
   tail is the game's sustained daily growth; a single spike cannot move a
   median. Short tails are shrunk toward zero with
   w = (m - 1) / (m - 1 + 4), where m is the tail length, and growth is
   capped at +15% a day (floored at -50%).
3. Project 30 days forward from the median of the last 3 daily counts at
   that growth rate and sum the projected daily visits. A game is picked
   when the projected 30-day visits cover at least 1.2x the visits it still
   needs to reach 100,000. Picks are ranked by that coverage ratio,
   strongest first, at most 10.

I/O contract (program/v1): the harness runs the program once per case with
a fresh input directory holding only `<id>.in` and a fresh output directory.
The program reads MAKEFUN_INPUT_DIR (default /input) and writes
`<id>.out` into MAKEFUN_OUTPUT_DIR (default /output). Standard library
only, deterministic, no network.
"""

import json
import math
import os
import statistics
import sys

ELIGIBLE_VISITS = 25000
BREAKOUT_VISITS = 100000
HORIZON_DAYS = 30
GROWTH_CAP = 0.15
GROWTH_FLOOR = -0.5
SHRINK_K = 4.0
COVERAGE_FLOOR = 1.2
DRIFT_GATE = 1.10
MAX_PICKS = 10


def platform_drift(games):
    """Mean of the last 3 days' platform totals over the mean of the first half."""
    if not games:
        return 0.0
    width = min(len(game["daily_visits"]) for game in games)
    if width == 0:
        return 0.0
    totals = [0] * width
    for game in games:
        daily = game["daily_visits"]
        for day in range(width):
            totals[day] += daily[day]
    half = max(1, width // 2)
    early = sum(totals[:half]) / half
    late = sum(totals[-3:]) / 3
    if early <= 0:
        return 0.0
    return late / early


def sustained_growth(daily):
    """Median log-daily change over the nonzero tail, shrunk by tail length."""
    start = 0
    while start < len(daily) and daily[start] == 0:
        start += 1
    tail = daily[start:]
    tail_len = len(tail)
    if tail_len == 0:
        return None, 0
    if tail_len < 2:
        return 0.0, tail_len
    changes = [
        math.log(tail[i + 1] + 1) - math.log(tail[i] + 1)
        for i in range(tail_len - 1)
    ]
    median_change = statistics.median(changes)
    shrink = (tail_len - 1) / ((tail_len - 1) + SHRINK_K)
    growth = median_change * shrink
    return max(GROWTH_FLOOR, min(growth, GROWTH_CAP)), tail_len


def projected_coverage(game):
    """Projected 30-day visits over the visits still needed to reach 100k."""
    daily = game["daily_visits"]
    growth, tail_len = sustained_growth(daily)
    if growth is None:
        return None
    level = statistics.median(daily[-3:])
    future = 0.0
    today = level
    for _ in range(HORIZON_DAYS):
        today *= 1.0 + growth
        future += today
    need = BREAKOUT_VISITS - game["visits"]
    return future / max(need, 1)


def rank(snapshot):
    games = snapshot["games"]
    if platform_drift(games) < DRIFT_GATE:
        return []
    scored = []
    for game in games:
        if game["visits"] >= ELIGIBLE_VISITS:
            continue
        coverage = projected_coverage(game)
        if coverage is None:
            continue
        if coverage >= COVERAGE_FLOOR:
            scored.append((coverage, game["id"]))
    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [game_id for _, game_id in scored[:MAX_PICKS]]


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    inputs = sorted(
        name for name in os.listdir(input_dir) if name.endswith(".in")
    )
    if not inputs:
        print("undervisited-radar: no .in file in input dir", file=sys.stderr)
        return 1
    case_id = inputs[0][:-3]
    with open(os.path.join(input_dir, inputs[0]), "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    answer = {"ranked": rank(snapshot)}
    os.makedirs(output_dir, exist_ok=True)
    with open(
        os.path.join(output_dir, case_id + ".out"), "w", encoding="utf-8"
    ) as fh:
        json.dump(answer, fh)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
