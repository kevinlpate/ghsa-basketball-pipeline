# GHSA Basketball — WBHF Analytics ratings and predictions (boys and girls)

One pipeline for both genders (every table has a `gender` column: `M` boys, `F` girls). Built on the same ideas as
the GHSA Football project: Colley, a Bayesian power rating that drives every prediction, offense/defense,
the WBHF Résumé, GHSA's PSR shown for comparison, and a booth-ready live win probability tool.
How every number is built and tested: **METHODOLOGY.md**.

## Twice-weekly update (Wednesday after Tuesday games, Saturday after Friday games)
```
cd ~/Desktop/"GHSA Basketball"
python3 src/run_update.py          # ~1-2 minutes: fetch GHSA, rebuild everything
./publish.sh                       # push the public site (GitHub Pages)
```
Needs Python 3.9+ with pandas, numpy, scipy, openpyxl (Anaconda has them all). No paid data.
`python3 src/run_update.py --no-fetch` rebuilds from the pages already downloaded.

| file (output/) | what it is |
|---|---|
| **`GHSA_Basketball_Update.xlsx`** | **the file to open.** Games This Week (both genders, our teams highlighted), Last Results, Boys Rankings, Girls Rankings, Projected PSR, Notes. Dated copy in `archive/`. Records are text with an en dash, so Excel never turns 5–2 into a date. |
| **`GHSA_Basketball_Dashboard.html`** | the dashboard as one self-contained page (open it in any browser, works offline except fonts/d3) |
| `ratings_latest.csv` | every team, both genders: power ± uncertainty, Colley, offense/defense, WAPT, résumé, GHSA PSR (official + our replica), trend |
| `predictions_latest.csv` | every GHSA-vs-GHSA game not yet played: projected score, spread, win probability |
| `archive/predictions_<date>_<time>.csv` | predictions saved **before tip-off** each run — the live scorecard scores these |
| `live_scorecard.csv` | saved predictions vs. results (honest out-of-sample record) |
| `data_quality_report.txt` | missing scores, one-sided results, score mismatches, unmatched names, forfeits, placeholders |
| `backtest_summary.csv`, `calibration_backtest.csv`, `test_scores.csv`, `test_trend.csv`, `inplay_sanity.csv` | validation |
| `dashboard/*.csv` | the dashboard's data files (also copied to `site/data/`) |

## Our teams
Cartersville, Cass, Adairsville, Woodland (Cartersville) — boys and girls. Change the list in `src/config.py`
(`MY_TEAMS`) and the quick buttons in `site_src/_body.html`.

## When GHSA is missing a score
Coaches enter scores; some lag. The workbook's Notes tab and `output/data_quality_report.txt` list them.
- `data/manual/score_overrides.csv` — `gender,season,date,team1,team2,pts1,pts2,source`
  (gender `M`/`F`, season like `2026-2027`, date `2026-12-05`, names spelled as GHSA spells them).
  An override only fills a game GHSA has no score for; once GHSA posts it, the override is ignored and the report says so.
- `data/manual/cancelled_games.csv` — games that won't be played (removes them from "missing").
- `data/manual/name_aliases.csv` — bracket names GHSA abbreviates ("GACS" → Greater Atlanta Christian).

## Re-running the validation
```
python3 src/backtest.py              # walk-forward 2025-26, every variant (~1 min)
python3 src/test_scores_trend.py     # projected totals (additive vs pace model) + trend
python3 src/inplay.py --score-logs   # live model vs. logged booth games (data/manual/booth_logs/*.csv)
```

## Code map
- `src/fetch.py` — downloads GHSA pages (`--all` once for past seasons; `--explain` forces the explain-page crawl)
- `src/parse.py` — pages → `data/clean/games.csv`, `teams.csv`, `psr_official.csv` + data-quality report
- `src/model.py` — Colley, Bayesian power rating + marginal-likelihood fit, offense/defense, GHSA PSR replica
- `src/season.py` — one gender's season: ratings table, résumé, predictions, projected PSR simulation
- `src/config.py` — every backtest-selected setting, in one place
- `src/inplay.py` — the live (in-game) model and its parameters
- `src/workbook.py`, `src/dashboard_export.py`, `site_src/` — outputs
- `src/run_update.py` — the twice-weekly pipeline

## Public site
`./publish.sh` clones `kevinlpate/ghsa-basketball` into `site_repo/` the first time, rebuilds the page from the
latest data and pushes. GitHub Pages: Settings → Pages → Deploy from branch `main`, folder `/`.
Live at https://kevinlpate.github.io/ghsa-basketball/ — branded "WBHF Analytics · GHSA Basketball",
footer "Projections, not betting advice." Updates only replace `data/`. The page is built from
`site_src/_body.html` + `_script.js` + `_style.css`; change those, then rerun.

## When the state tournament starts (late February)
GHSA's score pages don't list state playoff games (same as football). The bracket export
(`/bracket-exporter?sport=basketball&season=…`) is already downloaded every run and parsed into games.csv
(`stage = state`), so results flow into the ratings. Playoff odds from the actual bracket (completed games fixed,
ratings redrawn from their uncertainty) are the next piece to build once GHSA posts the 2027 brackets.

## If something breaks
- SSL error with a python.org Python on macOS: run "Install Certificates.command" in /Applications/Python 3.x/,
  or use Anaconda's `python3`.
- GHSA changes its layout: `parse.py` reports zero teams. The parser keys on `schedule-head` / `schedule-detail` rows.
- New season: nothing to change. Seasons come from the date; last season's final ratings become the prior and
  the hyperparameters are re-learned on last season automatically (cached in `output/hyperparams.json`).
