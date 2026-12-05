# Methodology — GHSA Basketball (WBHF Analytics)

Everything here applies to boys and girls separately: same code, separate data, separate fitted parameters.
Numbers below are from the build on Nov 21, 2026; rerun the scripts named in each section to refresh them.

## 1. Data

**Source: GHSA.net only** (no paid data). Codes are `M-BB` (boys) and `F-BB` (girls); seasons are spelled
`2026-2027`. Per gender and season the pipeline reads:

| page | what we use it for |
|---|---|
| `/schedule-view/{M,F}-BB.{season}/scores` | every game with a score, grouped by class and region. Each game appears twice (once per team), mirrored. |
| `/schedule-view/…/schedule` | the same games with "At X" marking away games |
| `/schedule-ranking-view/{boys,girls}-basketball/rankings/export` | GHSA's official PSR (CSV: School, Class, Record, WP, OWP, OOWP, PSR). Current season only — GHSA doesn't keep old ones. |
| `/bracket-exporter?sport=basketball&season=…&group=…` | state tournament brackets with scores (state games are not on the score pages) |
| `/schedule-view/…/rankings/<id>` ("Explain Ranking") | tags every game "At" / "(Neutral)" / "(Non-GHSA)" |

Seasons available: 2024-25, 2025-26, 2026-27 (2023-24 returns 404). Per gender and finished season that's
about 5,000 GHSA-vs-GHSA games plus ~210–235 state playoff games.

**Site (home/away/neutral).** The score pages don't mark sites. The explain pages do, but cost ~50 requests
per finished season and ~180 early in a season. On 19,743 past games, the schedule-page rule (one side "At" =
away; both "home" or both "away" = a third site, i.e. neutral) agreed with the explain pages **99.93%** of the
time (and 705/705 this season). So finished seasons use explain pages (downloaded once) and the routine run uses
the schedule rule. `fetch.py --explain` forces the crawl.

**Cleaning rules (all reported in `output/data_quality_report.txt`).**
- Mirrored duplicates are merged; if the two sides disagree on the score, the first team's entry is used and flagged.
- A game on only one side ("one-sided") is kept and flagged.
- A few GHSA schools (e.g. boys Norcross this season) have **no block on their own score page**. A name counts as
  GHSA if it's on the other gender's page, in the current PSR export, or on the previous/next season's page; those
  schools' games come from their opponents' pages.
- 1–0 / 2–0 results are forfeits (count as W/L for records, Colley and PSR; never for margins). 0–0 = no score.
- Unnamed opponents ("Tournament TBD", "Region Tourney") are placeholders: counted in GHSA records, never rated.
- Same-day repeats (doubleheader lines) are paired in order. Self-games and ties are dropped.
- Bracket names are abbreviated ("Banks Co", "E Laurens"); a normalizer + prefix + fuzzy matcher handles most,
  `data/manual/name_aliases.csv` the rest. Bracket games have no seeds in the export, so past state games are
  treated as neutral-site (a ~2-point error on ~4% of games).
- **Non-GHSA games are left out of every rating** (not just Colley): most of those opponents play nothing else in
  the data, so they add noise, not information. They do count in records and in the PSR replica, as GHSA does.

## 2. GHSA's PSR and how the 2026-27 tournament is seeded

PSR = 0.35·WP + 0.35·OWP + 0.30·OOWP. GHSA's documents contradict each other on WP weights (one says home 0.9 /
away 1.1). Recomputing GHSA's published numbers settles it: **every win counts 1.0 except a win over a non-GHSA
team, 0.9**; non-GHSA wins beyond 20% of scheduled contests are no-contests; OWP excludes games against the team
itself; OOWP averages opponents' OWP; both are per game (repeat opponents count each time). The replica
(`model.PSR`) matches GHSA's export exactly (to 1e-4) for 97.6% of girls teams and 82% of boys teams on Nov 21;
WP matched for every team but three, each missing one game GHSA has in its ranking system but not yet on its score
pages (the difference then ripples into OWP/OOWP). Recheck with the snippet in §9.

**2026-27 seeding (GHSA):** every class (7A, 6A, 5A, 4A, 3A, 2A, A) and a Private bracket (private schools in
2A–4A) are seeded 1–32 by PSR. Region finish matters only one way: region champions are guaranteed a top-16
seed and a home first-round game. Last season only 3A, 2A, A-DI and Private used PSR (with region-finish
preference); 7A–4A used region finish. Region tournaments still decide region champions, and their formats vary
by region, so — per Kevin's call — the dashboard shows **projected PSR** (where a team's PSR finishes after the
regular season) rather than full playoff odds. Bracket odds come once GHSA posts the brackets.

## 3. Colley Matrix
Wins and losses only, GHSA-vs-GHSA, solved statewide, reported by class:
(2 + nᵢ) rᵢ − Σⱼ nᵢⱼ rⱼ = 1 + (wᵢ − lᵢ)/2. Repeat meetings count each time, so a 1–1 split contributes nothing.
No margins, no sites, no prior.

## 4. Bayesian power rating (drives every prediction)

marginᵍ ~ N(r_home − r_away + h·site, σ²)
rᵢ ~ N(ρ · rᵢ(last season final), τ²) for returning programs; N(0, τ_new²) for programs with no prior;
h ~ N(h_last season, 0.5²).

Conjugate Gaussian, so the posterior is exact: mean and full covariance. Each team's "±" is the 80% interval
(1.2816 × posterior SD). Win probability integrates game noise **and** rating uncertainty:
P(A) = Φ(m / √(σ² + Var(r_A − r_B))).

**Hyperparameters** (σ, τ, τ_new, ρ) are learned by type-II maximum likelihood (marginal likelihood, ratings
and HFA integrated out) on last season, with the season before as its prior. Woodbury identities make each
evaluation O(teams³) using only A′A, A′y and y′y. Fitted on 2025-26:

| | σ (game noise) | τ (returning) | τ_new | ρ (carry-over) |
|---|---|---|---|---|
| boys | 11.6 | 10.0 | 36.0 | 0.85 |
| girls | 12.1 | 12.7 | 55.6 | 0.90 |

ρ ≈ 0.85–0.90 says programs carry over more than I expected for basketball; τ ≈ 10–13 points says a lot still
changes. Home court, full seasons: boys +1.97 (2024-25) / +1.78 (2025-26); girls +1.88 / +1.51 (SE ≈ 0.2).

## 5. Validation (walk-forward, 2025-26) — `src/backtest.py`

Design, so nothing is graded on games it was tuned on:
- Ratings are refit at every update block (Wed–Fri games, then Sat–Tue — the Tuesday/Friday cadence) using only
  earlier games; opening-week games are predicted from the prior alone.
- Hyperparameters for the boys test are fitted on the **girls'** 2025-26 season and vice versa.
- Prior = 2024-25 final rating. All GHSA-vs-GHSA games with a score, state playoffs included.
- A change ships only if out-of-sample log-loss improves in **both** genders.

**Base model:** boys 5,355 games, **79.7% of winners, log-loss 0.413**, margin MAE 10.4;
girls 5,168 games, **84.5%, log-loss 0.333**, MAE 10.9. Tuning hyperparameters on the same gender instead
(in-sample) changed log-loss by under 0.0005 — the cross-gender setup costs nothing.

| variant (Δ log-loss vs base; − = better) | boys | girls | decision |
|---|---|---|---|
| no home court | +0.0048 ± 0.0017 | +0.0022 ± 0.0018 | keep HFA |
| HFA prior = last season (SD 0.5) | −0.0002 | −0.0002 | **shipped** (gain within noise; stabilizes early-season HFA) |
| MOV cap 15 / 20 / 25 / 30 / 40 | +0.023 / +0.016 / +0.011 / +0.008 / +0.003 | +0.041 / +0.029 / +0.020 / +0.013 / +0.005 | no cap |
| recency half-life 21 / 42 / 84 days | +0.005 / +0.001 / −0.0001 | +0.003 / −0.0002 / −0.0007 | not shipped (noise) |
| prior τ × 0.5 / 0.75 / 1.5 / 2 | +0.010 / +0.002 / +0.001 / +0.003 | +0.019 / +0.004 / +0.000 / +0.003 | fitted τ |
| ρ = 1.0 / 0.5 / 0 (no prior) | −0.0005 / +0.006 / **+0.026** | +0.0005 / +0.007 / **+0.040** | fitted ρ; the prior matters a lot |
| pace-scaled game variance k = 0.5 / 1 / 1.5 | +0.000 / +0.001 / +0.003 | +0.001 / +0.003 / +0.007 | constant variance |

(± = 95% paired interval.)

**Calibration (backtest, favorites by predicted chance):**

| bin | boys predicted → won | girls predicted → won |
|---|---|---|
| 50–60% | 55.2% → 52.8% (909) | 55.2% → 53.3% (627) |
| 60–70% | 64.9% → 66.7% (877) | 65.1% → 68.3% (587) |
| 70–80% | 75.3% → 74.9% (841) | 75.0% → 77.2% (670) |
| 80–90% | 85.1% → 88.8% (992) | 85.4% → 86.4% (806) |
| 90–95% | 92.6% → 95.6% (547) | 92.7% → 94.0% (535) |
| 95–100% | 98.3% → 98.4% (1,189) | 98.8% → 98.7% (1,943) |

Slightly underconfident at 80–95% for boys; no recalibration is applied (a fitted temper would be tuned on the
same season). Blunt read: about 4 in 5 boys games and 5 in 6 girls games go to the favorite; a 60% favorite
loses about 4 times in 10, as it should.

**Pace.** GHSA publishes final scores only, no possessions, so pace can't be separated from efficiency. Two
tests: (a) let game variance scale with the projected total (table above — worse); (b) a multiplicative
points model, log(pts) = m + o_a − d_b + h, in which fast teams inflate both scores. Out of sample it was worse
than the additive model for totals (boys MAE 13.1 vs 12.8, girls 12.7 vs 11.6) and much worse for margins.
Verdict: pace doesn't need its own model here.

## 6. Offense, defense, projected score
Points model, two rows per game: pts(a vs b) = μ + off_a − def_b + h_pts·site, ridge toward last season's
off/def. **Offense** = points scored above an average GHSA offense vs the same defenses; **Defense** = points
kept off the board vs an average defense (positive = better). Raw PPG / allowed are shown beside them.
**Projected score:** margin from the power rating; total = league average + 0.74 × (points-model total −
league average). 0.74 was fitted cross-gender (0.70 / 0.77). Typical miss ≈ 8 points per team, ≈ 12–13 on the total.

## 7. WBHF Résumé (default résumé ranking)
- **WAPT** = GHSA wins − Σ P(bubble team wins each game), bubble = the 32nd-best power rating in the bracket,
  same opponents and sites, current ratings (retrospective, like college basketball's Wins Above Bubble).
- **Blend** = 0.70·z(WAPT) + 0.30·z(Colley) within the class, rescaled to SD units.
- **Head-to-head**: the series winner (more wins in the season series, every GHSA meeting counted — regular
  season, region tournament, state) moves directly above the team it beat when it has no more losses, the two
  blended scores are within 0.40 SD and the move is ≤ 6 spots; never above a team that beat it. A 1–1 split has
  no winner; 3-team cycles move nobody.
- **Playoff team matches / Elite team matches** = chance a bubble team / the class's No. 4 team would win at least
  as many games against the same schedule (Poisson-binomial). **Schedule rank** = losses the bubble team would
  expect. **Rating vs résumé** = power rank − résumé rank. Best win / losses use opponents' power rank in class.

## 8. Trend (descriptive only)
Last 4 games' opponent-adjusted performance (margin + opponent rating − home court) minus the current rating.
Fire ≥ +8, Up ≥ +4, Down ≤ −4, Ice ≤ −8. Walk-forward test (`test_scores_trend.py`), coefficient fitted on the
other gender: log-loss 0.3873 → 0.3875 (boys), 0.3081 → 0.3076 (girls). No signal worth shipping, so it isn't in
predictions.

## 9. Projected PSR
2,000 simulations of the rest of the regular season: draw every team's rating jointly from the posterior, play
every remaining GHSA game (rating gap + home court + N(0, σ²)), play remaining non-GHSA games as the team vs an
average GHSA team, recompute GHSA's PSR exactly (vectorised replica), rank within each bracket. Outputs: median
rank, 80% range, P(top 32), P(top 16), P(top 8), P(No. 1). Not modeled: region tournaments (unknown opponents)
and the region-champion top-16 guarantee. Recheck the replica against GHSA:
```
python3 -c "import sys;sys.path.insert(0,'src');import model as M,pandas as pd
for g in 'MF':
  G=M.load(g);s=G.season.max();d=G[G.season==s];t=sorted(set(d.team1)|set(d.team2[d.team2_ghsa]))
  o=pd.read_csv('data/clean/psr_official.csv');o=o[o.gender==g].set_index('team').join(M.PSR(d,t).compute(),rsuffix='_m',how='inner')
  print(g,((o.psr-o.psr_m).abs()<1e-4).mean())"
```

## 10. Live (in-game) win probability — `src/inplay.py`
Basketball-specific; nothing from football's drive simulation.
P(home wins) = Φ(z), z = (lead + b_pre·pre·f + b_pos·poss + b0) / (σ·√(f + f0)), f = share of the 32 minutes
left, pre = pregame expected home margin, poss = ±1 / 0. In the last 2:00 of regulation or an overtime an
end-game formula is phased in (2:00 → 1:00); a tie at 0:00 is priced as a 4-minute overtime; tails get an
isotonic tail calibration.
- **Shape** (b_pre, b_pos, f0, end-game layer, tails) comes from Kevin's college model
  (`~/College Basketball/Bayesian ELO/v2_2027/win_prob`), fit on 2019–24 NCAA play-by-play and tested on 2024-25
  and 2025-26 held out: log-loss 0.377 vs ESPN's 0.400. Copied to `data/manual/cbb_wp_params.json`.
- **Scale**: σ is set so that at tip-off the in-game model reproduces our backtested pregame probability exactly
  (checked: within 1 point at spreads 0/5/12, `output/inplay_sanity.csv`); the end-game σ is scaled by the same
  ratio. 40 → 32 minutes is a change of units for the random-walk part; the floor and end-game fade constants are
  kept in seconds. b0 = 0 because our pregame margin already includes home court.
- **Not validated on Georgia play-by-play** — none is published. The Live tab's "Download log" writes the logged
  moments; save them in `data/manual/booth_logs/`, fill in `home_won`, and `python3 src/inplay.py --score-logs`
  scores them. Until a few dozen games are logged, treat late-game numbers in close games as the least certain part.

## 11. Live accuracy record
Every run saves the predictions for games not yet played to `output/archive/predictions_<date>_<time>.csv` before
tip-off. Each run scores every archived prediction whose game now has a result, keeping the latest prediction made
before game day (same-day predictions don't count, so nothing made after a tip-off sneaks in) (`output/live_scorecard.csv`; the dashboard's Matchups tab shows it by update with
calibration next to the backtest).

## 12. What isn't modeled (yet)
Region tournament formats and the region-champion seeding guarantee; state-bracket playoff odds (next build, once
GHSA posts brackets — the bracket export is already parsed); injuries/roster changes beyond what the prior's τ
allows; non-GHSA opponents' strength.
