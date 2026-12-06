[![make.fun · u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/sidodadi-dev/undervisited-radar/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/sidodadi-dev/undervisited-radar/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4?utm_source=github&utm_medium=readme&utm_campaign=u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar

A forecaster that ranks the next Roblox breakout from a snapshot of small
games. An entry for the make.fun bounty
[Undervisited Radar: Rank the Next Roblox Breakout](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4).

https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4

## How it works

`main.py` (Python 3.13, stdlib only, one file) reads the snapshot from
`/input/<id>.in` and writes `{"ranked": [...]}` — at most 10 eligible game
ids (under 25,000 visits) — to `/output/<id>.out`. It is fully
deterministic: no clock, no randomness, no network.

1. **Week-kind classification from platform drift.** The median relative
   daily slope of established games (≥ 25,000 visits) plus half the median
   relative slope of eligible games separates the four week kinds: a
   no-breakout week drifts down hard, a quiet week drifts down slightly, a
   normal week is flat, a viral week drifts up. The kind sets the
   shortlist length: **0 / 2 / 5 / 10**. In a no-breakout week the answer
   is the empty list, which is the only passing answer there.
2. **Per-game forecaster.** A log-linear growth slope fitted over the
   game's **nonzero** daily counts only — leading zeros are pre-release
   days, not flat days — winsorized against single-day spikes. A
   recent-vs-early growth term, a robust level (median of the last 5
   nonzero days, so a one-day spike cannot inflate it), a strong penalty
   for one-day-spike games (they fade within days), and a persistence
   multiplier from the favorites share and the average session length,
   which carry the game's staying power. New launches with fewer than 7
   nonzero days have no measurable slope, so they are scored on their
   launch-run slope only, damped. The 30-day total is projected by
   exponentiating the damped slope from the robust level, and games are
   ranked by the log margin of that projection over the 100,000-visit
   breakout line.

Two traps the practice data taught us, and how the forecaster handles them:

- **The launch-decay trap.** Games a few days past launch often show a
  huge first day (2,000–3,000 visits) that decays day by day. A slope
  fitted over all 14 days reads the 0 → 2,000 jump as explosive growth.
  Fitting only over nonzero days exposes the decay.
- **The one-day spike trap.** Flat games with a single 5,000–10,000-visit
  day at the end of the window never break out — the spike is gone the
  next day. The median-of-last-5 level plus the spike penalty demotes
  them.

## Validation on the 12 public practice snapshots

Scores are the checker's NDCG-like score; the dev bar is 0.4 per snapshot.

| snapshot | week kind | breakouts | score | bar 0.4 |
|----------|-----------|-----------|-------|---------|
| p01 | quiet | 2 | 0.613 | pass |
| p02 | quiet | 2 | 0.613 | pass |
| p03 | quiet | 3 | 0.765 | pass |
| p04 | normal | 5 | 0.640 | pass |
| p05 | normal | 4 | 0.553 | pass |
| p06 | normal | 7 | 0.448 | pass |
| p07 | viral | 15 | 0.714 | pass |
| p08 | viral | 14 | 0.858 | pass |
| p09 | viral | 16 | 0.518 | pass |
| p10 | no breakout | 0 | 1.000 | pass |
| p11 | no breakout | 0 | 1.000 | pass |
| p12 | no breakout | 0 | 1.000 | pass |

**12 of 12 pass the 0.4 bar; total in-sample score 8.72 / 12.** The
sponsor example (`ex1`, Tiny Tycoon 2) also scores 1. The quiet weeks are
the hardest: only 2–3 breakouts exist, so a single missed pick costs a
lot. The known blind spots are games that are flat at the snapshot and
start rising only inside the 30 days after it — nothing in the snapshot
shows that — and single-day new launches, which are a lottery even with a
good favorites/session signal.

## Run it

```sh
python3 -P -s main.py            # grader mode: reads /input/<id>.in, writes /output/<id>.out
python3 -P -s main.py in.json out.json   # local test with explicit paths
```

Wall time is well under the 2-second cap per test (about 0.1 s on the
practice snapshots). Two runs over the same input produce byte-identical
output.

## License

MIT — see [LICENSE](LICENSE).
