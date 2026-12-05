"""Backtest-selected settings. Change here, nowhere else. Evidence: output/backtest_summary.csv, METHODOLOGY.md."""
# Power rating (Bayesian, conjugate Gaussian). Hyperparameters are re-learned each season by marginal likelihood on
# last season's games (output/hyperparams.json); these switches are the things the backtest tested.
MOV_CAP = 0              # 0 = uncapped. Caps of 15/20/25/30/40 all predicted worse in both genders.
HALF_LIFE_DAYS = None    # None = every game weighted equally. 21/42/84-day decay: no out-of-sample gain.
TAU_MULT = 1.0           # prior strength exactly as fitted; 0.5x-2x all tested worse or no better.
HOME_COURT = True        # estimated from the data each run; dropping it hurt (boys +0.0048 log-loss, girls +0.0022).
HFA_PRIOR_SD = 0.5       # home court starts at last season's estimate (2025-26: boys +1.8, girls +1.5) with this SD.
                         # Out-of-sample gain is tiny (-0.0002 both genders) but it keeps early-season HFA stable.
PACE_VARIANCE_K = 0.0    # constant game variance; scaling it with projected total hurt (k = 0.5, 1, 1.5).
# Projected score: margin from the power rating; total from the additive offense/defense model, shrunk toward the
# league-average total. Shrink fitted cross-gender on 2025-26: 0.70 / 0.77. Multiplicative (pace) model was worse.
SCORE_TOTAL_SHRINK = 0.74
# Trend (descriptive only; out-of-sample log-loss unchanged, so it is NOT in predictions)
TREND_N = 4
TREND_CUTS = (8.0, 4.0)  # Fire >= +8, Up >= +4, Down <= -4, Ice <= -8 points vs rating
# Résumé
RESUME_WAPT_WEIGHT = 0.70
H2H_BAND_SD, H2H_MAX_JUMP = 0.40, 6
BRACKET_SIZE = 32        # playoff teams per bracket (GHSA 2026-27); bubble = last qualifier's power rating
ELITE_RANK = 4           # "elite team" = the bracket's No. 4 power team
# Teams we cover (boys and girls)
MY_TEAMS = ["Cartersville", "Cass", "Adairsville", "Woodland, Cartersville"]
PSR_SIMS = 2000          # simulations of the rest of the regular season for projected PSR
CLASS_ORDER = ["7A", "6A", "5A", "4A", "3A", "2A", "A", "Private"]
