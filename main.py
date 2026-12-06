"""Undervisited Radar: rank the next Roblox breakout.

Reads one snapshot ({"snapshot_date": ..., "games": [...]}) from
/input/<id>.in and writes {"ranked": [...]} (at most 10 eligible game ids,
visits < 25,000) to /output/<id>.out. Pure stdlib, deterministic, no
network, no clock, no randomness.

Method (fitted on the 12 public practice snapshots):
  1. Week-kind classification from platform drift: the median relative
     daily slope of established games (>= 25,000 visits) plus half the
     median relative slope of eligible games. The combined drift separates
     the four week kinds: no-breakout weeks drift down hard, quiet weeks
     drift down slightly, normal weeks are flat, viral weeks drift up.
     The kind sets the shortlist length: 0 / 2 / 5 / 10.
  2. Per-game forecaster: a log-linear growth slope fitted over the game's
     nonzero daily counts only (leading zeros are pre-release days, not
     flat days), winsorized against single-day spikes; a recent-vs-early
     growth term; a robust level (median of the last 5 nonzero days, so a
     one-day spike cannot inflate it); a strong penalty for one-day-spike
     games, which fade within days; and a persistence multiplier from the
     favorites share and the average session length, which carry the
     game's staying power. New launches (< 7 nonzero days) get no
     measurable slope, so they are scored on their launch-run slope only,
     damped. The 30-day total is projected by exponentiating the damped
     slope from the robust level, and games are ranked by the log margin
     of that projection over the 100,000-visit breakout line.
"""

import json
import math
import os
import sys

TARGET = 100000
ELIGIBLE_MAX = 25000
FORECAST_DAYS = 30

# Fitted weights (12 practice snapshots; see README for the validation).
W_CAP = 4.893        # winsorize cap, as a multiple of the median day
W_FULL = 1.1         # weight on the log-linear slope over nonzero days
W_HALF = 1.067       # weight on recent-vs-early half growth
W_NEW = 0.453        # slope weight for launches with < 7 nonzero days
SLOPE_MIN = -0.026   # clamp on the effective daily log-slope
SLOPE_MAX = 0.213
SPIKE_THR = 6.9      # max-day / median-day ratio above which a spike bites
SPIKE_PEN = 0.073    # level multiplier for spike games
W_FAV = 0.635        # persistence weight on (favorites share - 0.05)
W_SESS = 0.281       # persistence weight on (avg_session_min - 13) / 10
FAV_BASE = 0.05
SESS_BASE = 13.0

# Kind-score thresholds on (median established drift + 0.5 * median
# eligible drift); shortlist lengths per kind: none / quiet / normal / viral.
KIND_T0 = -0.016
KIND_T1 = 0.008
KIND_T2 = 0.035
KIND_LEN = (0, 2, 5, 10)


def median(values):
    s = sorted(values)
    n = len(s)
    if n == 0:
        return 0.0
    if n % 2:
        return float(s[n // 2])
    return (s[n // 2 - 1] + s[n // 2]) / 2.0


def lin_slope(ys):
    """Least-squares slope of ys against 0..n-1."""
    n = len(ys)
    if n < 2:
        return 0.0
    mx = (n - 1) / 2.0
    my = sum(ys) / n
    den = sum((i - mx) ** 2 for i in range(n))
    if den == 0:
        return 0.0
    return sum((i - mx) * (y - my) for i, y in enumerate(ys)) / den


def rel_slope(daily):
    """Relative daily slope: linear slope divided by the mean day."""
    n = len(daily)
    if n < 2:
        return 0.0
    mean = sum(daily) / n
    if mean <= 0:
        return 0.0
    xs = list(range(n))
    mx = (n - 1) / 2.0
    my = mean
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, daily)) / den / mean


def kind_length(games):
    """Shortlist length from the week's platform drift."""
    est = [g for g in games if g["visits"] >= ELIGIBLE_MAX]
    elig = [g for g in games if g["visits"] < ELIGIBLE_MAX]
    try:
        drift_est = median([rel_slope(g["daily_visits"]) for g in est]) if est else 0.0
    except (KeyError, TypeError, ValueError):
        drift_est = 0.0
    try:
        drift_elig = median([rel_slope(g["daily_visits"]) for g in elig]) if elig else 0.0
    except (KeyError, TypeError, ValueError):
        drift_elig = 0.0
    ks = drift_est + 0.5 * drift_elig
    if ks < KIND_T0:
        return KIND_LEN[0]
    if ks < KIND_T1:
        return KIND_LEN[1]
    if ks < KIND_T2:
        return KIND_LEN[2]
    return KIND_LEN[3]


def game_score(g):
    """Log margin of the projected 30-day total over the breakout line."""
    daily = g["daily_visits"]
    nz = [x for x in daily if x > 0]
    n = len(nz)
    if n == 0:
        return math.log(max(g["visits"], 1) / TARGET)
    med = median(nz)
    level = median(nz[-5:])
    # Log-linear slope over nonzero days only, winsorized so one spike
    # day cannot fake growth.
    cap = W_CAP * max(med, 1.0)
    ys = [math.log(min(x, cap) + 1.0) for x in nz]
    slope = lin_slope(ys)
    if n < 7:
        # Launch: too little history for a measured slope; use the
        # launch-run slope, damped.
        s = W_NEW * slope
    else:
        half = n // 2
        early = sum(nz[:half]) / half
        late = sum(nz[-half:]) / half
        growth = (math.log(late + 1.0) - math.log(early + 1.0)) / max(1, n - half)
        s = W_FULL * slope + W_HALF * growth
    s = max(SLOPE_MIN, min(SLOPE_MAX, s))
    # One-day spike: a max day far above the median fades within days.
    spike = max(nz) / max(med, 1.0)
    pen = SPIKE_PEN if spike > SPIKE_THR else 1.0
    # Staying power: favorites share and session length.
    fav = g["favorites"] / max(1, g["visits"])
    pers = 1.0 + W_FAV * (fav - FAV_BASE) + W_SESS * (g["avg_session_min"] - SESS_BASE) / 10.0
    pers = max(0.5, min(1.8, pers))
    base = max(level, 1.0) * pers * pen
    total = float(g["visits"])
    for t in range(1, FORECAST_DAYS + 1):
        total += base * math.exp(s * t)
    return math.log(max(total, 1.0) / TARGET)


def rank(snapshot):
    games = snapshot["games"]
    elig = [g for g in games if g["visits"] < ELIGIBLE_MAX]
    k = kind_length(games)
    if k == 0 or not elig:
        return []
    # A malformed record must not sink the whole run: score what can be
    # scored and skip the rest.
    scored = []
    for g in elig:
        try:
            scored.append((-game_score(g), g["id"]))
        except (KeyError, TypeError, ValueError):
            continue
    scored.sort()
    return [gid for _, gid in scored[:k]]


def main(argv):
    if len(argv) >= 3:
        in_path, out_path = argv[1], argv[2]
    else:
        in_dir = "/input"
        names = sorted(n for n in os.listdir(in_dir) if n.endswith(".in"))
        if not names:
            return 1
        in_path = os.path.join(in_dir, names[0])
        stem = names[0][:-3]
        out_path = os.path.join("/output", stem + ".out")
    with open(in_path, "r", encoding="utf-8") as fh:
        snapshot = json.load(fh)
    answer = {"ranked": rank(snapshot)}
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(answer, fh)
        fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
