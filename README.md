# Undervisited Radar — Rank the Next Roblox Breakout

[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/lusiana27/undervisited-radar-20261204/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/lusiana27/undervisited-radar-20261204/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

An offline forecaster that reads one JSON snapshot of Roblox game records
and writes a ranked shortlist of the games most likely to pass 100,000
total visits within the following 30 days.

Entry for the make.fun bounty
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
($500, top 15).

## How it works

`main.py` (Python 3.13, standard library only, deterministic) scores every
eligible game (under 25,000 total visits) with an OLS model fitted on the
12 public practice snapshots (R² = 0.86 on log 30-day future visits):

- **Robust growth signal** — Theil-Sen slope of log daily visits over the
  days since release, with one-day spikes winsorized away at 3× the median
  day, so a single viral day cannot fake sustained growth.
- **Staying power** — favorites share and average session length, the two
  signals the rules say reveal whether growth lasts.
- **Level vs. need** — recent daily level against the daily rate the game
  still needs to reach 100,000 visits in 30 days.
- **Platform drift gate** — the median growth of the established games
  (25,000+ visits) tells which kind of week this is: a strongly negative
  drift means a week where nothing breaks out, so the answer is an empty
  list (an empty list scores 1 there, any pick scores 0); a quiet week
  returns the top 3, a normal week the top 6, a viral week the top 10.
  Short lists matter: the score divides by the list length, so naming
  only the surest picks beats a full list of 10 on quiet weeks.

## Run it

Grader mode (one snapshot per case):

```sh
python3 main.py            # reads /input/<id>.in, writes /output/<id>.out
```

Local check (snapshot on stdin, answer on stdout):

```sh
python3 main.py < snapshot.json
```

## Dev results (official checker, 13 public examples)

| case | score | bar | result |
|------|-------|-----|--------|
| ex1 | 1.00 | 1.0 | pass |
| p01 | 0.30 | 0.4 | fail |
| p02 | 0.70 | 0.4 | pass |
| p03 | 0.77 | 0.4 | pass |
| p04 | 0.61 | 0.4 | pass |
| p05 | 0.49 | 0.4 | pass |
| p06 | 0.55 | 0.4 | pass |
| p07 | 0.55 | 0.4 | pass |
| p08 | 0.68 | 0.4 | pass |
| p09 | 0.65 | 0.4 | pass |
| p10–p12 (no breakouts) | 1.00 | 0.4 | 3/3 pass |

12 of 13 dev examples pass — 92 of 100 dev points. Leave-one-snapshot-out
cross-validation on the practice set gives the same picture (mean DCG
0.70, 11/12 passed at the 0.4 bar), so the model is not overfit to one
week. The one miss (p01, 0.30) is a quiet week whose second breakout is
a game that was flat at the snapshot and only started rising afterwards —
the rules say nothing in the snapshot shows that.

Runs in ~40 ms per 300-game snapshot (cap is 2 s), uses no network, and
is fully deterministic — two runs write identical bytes.

## Files

- `main.py` — the whole entry (stdlib only, no network, no randomness)
- `LICENSE` — MIT
- `.makefun/owner.json` — payout wallet claim

Referral: https://make.fun/r/j11vkafs
