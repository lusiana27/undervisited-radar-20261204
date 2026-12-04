#!/usr/bin/env python3
"""Undervisited Radar: Rank the Next Roblox Breakout.

Offline forecaster. Reads one JSON snapshot of Roblox game records from
/input/<id>.in (or stdin when /input is absent) and writes a ranked
shortlist of at most 10 eligible game ids to /output/<id>.out (or stdout).

Eligible = total visits under 25,000. A breakout is an eligible game whose
visits reach 100,000 within the 30 days after the snapshot.

Method (fitted on the 12 public practice snapshots, R^2 = 0.86 on
log 30-day future visits):
  * per game, robust features from its 14 daily counts: winsorized recent
    level, Theil-Sen slope of log daily visits over the days since release
    (one-day spikes winsorized away), favorites share, session length,
    required daily rate to reach 100k, spike flag, log-linear fit R^2 and
    last-day momentum;
  * an OLS model predicts log 30-day future visits; games are ranked by
    predicted total visits (snapshot visits + predicted future);
  * the platform drift (median growth of the established, ineligible
    games) sets the list length: a week where nothing broke out drifts
    down hardest, so a strongly negative drift returns an empty list,
    a quiet week returns the top 3, a normal week the top 6, a viral
    week the top 10. Short lists score far better than long ones when
    only a few games break out, because the score divides by the list
    length (see the competition rules).

Stdlib only. Deterministic: no randomness, ties broken by game id.
Runs in milliseconds on a 340-game snapshot, far inside the 2 s cap.
"""

import glob
import json
import math
import os
import sys

# OLS coefficients fitted on the 12 public practice snapshots
# (log1p of 30-day future visits). Order:
# bias, log_level, ts, fav, sess, log_days, run_ratio, spike_flag,
# ts*log_level, ts*min(k,7), r2, mom
COEF = [2.587601, 1.008192, -3.359570, 2.489144, 0.009974, -0.034912,
        -0.730595, -0.611626, 0.186265, 1.965565, -0.328931, 0.721801]

ELIGIBLE_MAX_VISITS = 25000
BREAKOUT_TARGET = 100000
DAYS_AHEAD = 30

# Platform-drift cutoffs (median log growth of ineligible games).
DRIFT_EMPTY_BELOW = -0.11   # week where nothing broke out -> empty list
DRIFT_QUIET_BELOW = -0.02    # quiet week -> top 3
DRIFT_VIRAL_AT = 0.08        # viral week -> top 10 (else normal -> top 6)


def median(xs):
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return 0.0
    mid = n // 2
    if n % 2:
        return float(s[mid])
    return (s[mid - 1] + s[mid]) / 2.0


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def theil_sen(xs, ys):
    """Median pairwise slope; robust to one-day spikes and noise."""
    slopes = []
    n = len(xs)
    for i in range(n):
        for j in range(i + 1, n):
            if xs[j] != xs[i]:
                slopes.append((ys[j] - ys[i]) / (xs[j] - xs[i]))
    return median(slopes) if slopes else 0.0


def ols_line(xs, ys):
    """Least-squares line; returns (intercept, slope, r_squared)."""
    n = len(xs)
    if n == 0:
        return 0.0, 0.0, 0.0
    mx = mean(xs)
    my = mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0
    inter = my - slope * mx
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - (inter + slope * x)) ** 2 for x, y in zip(xs, ys))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return inter, slope, r2


def game_features(g):
    """Robust per-game features from the snapshot record."""
    daily = [float(v) for v in g.get("daily_visits", [])]
    n = len(daily)
    visits = int(g.get("visits", 0))
    days = max(1, int(g.get("days_since_release", 1)))
    # Only the days since release carry signal; earlier days are zeros.
    k = min(n, days)
    post = daily[n - k:] if k else []
    if not post:
        post = [0.0]
        k = 1
    # Winsorize one-day spikes away: cap at 3x the median positive day.
    positives = [v for v in post if v > 0]
    med = median(positives) if positives else 0.0
    cap = med * 3.0 if med > 0 else max(post)
    wpost = [min(v, cap) for v in post]
    log_w = [math.log(v + 1.0) for v in wpost]
    ts = theil_sen(list(range(k)), log_w)
    ts = max(-0.05, min(0.25, ts))
    last3 = mean(wpost[-3:])
    last7 = wpost[-min(7, k):]
    level = median(last7)
    need = max(1.0, (BREAKOUT_TARGET - visits) / float(DAYS_AHEAD))
    fav = (float(g.get("favorites", 0)) / visits) if visits else 0.0
    sess = min(float(g.get("avg_session_min", 0.0)), 30.0)
    h = k // 2
    m1 = mean(post[:h]) if h else mean(post)
    m2 = mean(post[h:]) if h else mean(post)
    growth2 = math.log((m2 + 1.0) / (m1 + 1.0))
    spike_flag = 1.0 if (med > 0 and any(v > 3.0 * med for v in post)) else 0.0
    _inter, _slope, r2 = ols_line(list(range(k)), log_w)
    last3_raw = mean(post[-3:])
    mom = (post[-1] / last3_raw) if last3_raw > 0 else 1.0
    return {
        "visits": visits,
        "k": k,
        "level": level,
        "log_level": math.log(level + 1.0),
        "ts": ts,
        "fav": fav,
        "sess": sess,
        "log_days": math.log(days),
        "run_ratio": min(last3 / need, 3.0),
        "spike_flag": spike_flag,
        "growth2": growth2,
        "r2": r2,
        "mom": mom,
    }


def predicted_total(f):
    """Predicted visits at the end of the 30 days after the snapshot."""
    x = [1.0, f["log_level"], f["ts"], f["fav"], f["sess"], f["log_days"],
         f["run_ratio"], f["spike_flag"], f["ts"] * f["log_level"],
         f["ts"] * min(f["k"], 7), f["r2"], f["mom"]]
    z = sum(c * v for c, v in zip(COEF, x))
    future = math.expm1(z)
    return f["visits"] + max(0.0, future)


def rank_snapshot(snapshot):
    """Return the ranked shortlist of game ids for one snapshot."""
    games = snapshot.get("games", []) if isinstance(snapshot, dict) else []
    feats = []
    ineligible_growth = []
    for g in games:
        if not isinstance(g, dict) or "id" not in g:
            continue
        f = game_features(g)
        f["id"] = str(g["id"])
        if f["visits"] < ELIGIBLE_MAX_VISITS:
            feats.append(f)
        else:
            ineligible_growth.append(f["growth2"])
    if not feats:
        return []
    drift = median(ineligible_growth) if ineligible_growth else 0.0
    if drift < DRIFT_EMPTY_BELOW:
        return []
    if drift < DRIFT_QUIET_BELOW:
        limit = 3
    elif drift < DRIFT_VIRAL_AT:
        limit = 6
    else:
        limit = 10
    ranked = sorted(feats, key=lambda f: (-predicted_total(f), f["id"]))
    return [f["id"] for f in ranked[:limit]]


def process_text(text):
    try:
        snapshot = json.loads(text)
    except Exception:
        return {"ranked": []}
    if not isinstance(snapshot, dict):
        return {"ranked": []}
    return {"ranked": rank_snapshot(snapshot)}


def main():
    # The server (docker sandbox) mounts the case at /input and /output.
    # grade-local --driver process runs unisolated and passes the same
    # mounts as environment variables instead (harness MOUNT_POINTS):
    # /input -> MAKEFUN_INPUT_DIR, /output -> MAKEFUN_OUTPUT_DIR.
    # Prefer the env vars when set, else the literal mount points.
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR") or "/input"
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    inputs = sorted(glob.glob(os.path.join(in_dir, "*.in")))
    if inputs:
        # Grader mode: one file per case; never delete /output itself.
        os.makedirs(out_dir, exist_ok=True)
        for path in inputs:
            case = os.path.splitext(os.path.basename(path))[0]
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    text = fh.read()
            except Exception:
                text = ""
            answer = process_text(text)
            with open(os.path.join(out_dir, case + ".out"), "w",
                      encoding="utf-8") as fh:
                fh.write(json.dumps(answer) + "\n")
    else:
        # Fallback: snapshot on stdin, answer on stdout.
        text = sys.stdin.read()
        sys.stdout.write(json.dumps(process_text(text)) + "\n")


if __name__ == "__main__":
    main()
