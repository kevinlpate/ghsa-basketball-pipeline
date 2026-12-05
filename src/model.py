"""Rating engines for GHSA basketball. Every function works on one gender's games (a DataFrame from load()).

  load(gender)          games for one gender with update-block index (Tue/Fri cadence) and helper flags
  colley(g)             Colley Matrix, wins/losses only, GHSA-vs-GHSA, statewide
  BayesRating           conjugate-Gaussian margin model with last-season prior (the predictor)
  fit_hyper(...)        type-II maximum likelihood for sigma, tau, tau_new, rho (Woodbury, fast)
  offdef(g, ...)        opponent-adjusted offense / defense (points above average)
  psr(g, ...)           replica of GHSA's Post Season Ranking (vectorised, also used inside simulations)

Conventions: margins are team1 minus team2; home = +1 team1 at home, -1 team2 at home, 0 neutral.
"""
import json, pathlib
import numpy as np, pandas as pd
from scipy.stats import norm

ROOT = pathlib.Path(__file__).resolve().parents[1]
CLEAN = ROOT / "data" / "clean"


# ------------------------------------------------------------------ data
def update_block(dates):
    """Kevin updates Wednesday morning (after Tuesday games) and Saturday morning (after Friday games).
    Block k = games from one update to the next: Wed-Fri, then Sat-Tue."""
    ref = pd.Timestamp("2020-01-01")            # a Wednesday
    d = (pd.to_datetime(dates) - ref).dt.days
    return (d // 7) * 2 + (d % 7 >= 3).astype(int)


def load(gender, path=None):
    g = pd.read_csv(path or CLEAN / "games.csv", parse_dates=["date"], low_memory=False)
    g = g[g.gender == gender].copy()
    for c in ("neutral", "team2_ghsa", "forfeit", "placeholder", "played"):
        g[c] = g[c].astype(str).str.lower().eq("true")
    g["home1"] = np.where(g.neutral, 0, np.where(g.home == g.team1, 1, -1))
    g["blk"] = update_block(g.date)
    out = []
    for s, d in g.groupby("season"):
        d = d.copy(); d["blk"] -= d.blk.min(); out.append(d)
    g = pd.concat(out)
    g["rated"] = (g.played & g.team2_ghsa & ~g.forfeit & ~g.placeholder & g.pts1.notna() & g.pts2.notna()
                  & ~g.status.isin(["bad_score", "score_mismatch"]))
    g["margin"] = g.pts1 - g.pts2
    return g.sort_values(["season", "date", "team1"]).reset_index(drop=True)


def teams_for(gender, season):
    t = pd.read_csv(CLEAN / "teams.csv")
    return t[(t.gender == gender) & (t.season == season)].drop_duplicates("team").set_index("team")


# ------------------------------------------------------------------ Colley
def colley(g):
    """(2 + n_i) r_i - sum_j n_ij r_j = 1 + (w_i - l_i)/2 over GHSA-vs-GHSA results (forfeits count as W/L,
    like GHSA's own records). Repeat meetings count every time, so a 1-1 split adds nothing to either team."""
    g = g[g.played & g.team2_ghsa & ~g.placeholder & g.winner.notna() & (g.winner != "TIE")]
    teams = sorted(set(g.team1) | set(g.team2)); ix = {t: i for i, t in enumerate(teams)}; n = len(teams)
    a = g.team1.map(ix).to_numpy(); b = g.team2.map(ix).to_numpy()
    s = np.where(g.winner == g.team1, 1.0, -1.0)
    C = 2.0 * np.eye(n); rhs = np.ones(n)
    np.add.at(C, (a, a), 1); np.add.at(C, (b, b), 1); np.add.at(C, (a, b), -1); np.add.at(C, (b, a), -1)
    np.add.at(rhs, a, s / 2); np.add.at(rhs, b, -s / 2)
    return pd.Series(np.linalg.solve(C, rhs), index=teams)


# ------------------------------------------------------------------ Bayesian power rating
def transform(m, cap):
    return m if not cap else np.clip(m, -cap, cap)


def _design(g, ix):
    n = len(ix)
    A = np.zeros((len(g), n + 1))
    r = np.arange(len(g))
    A[r, g.team1.map(ix).to_numpy()] = 1
    A[r, g.team2.map(ix).to_numpy()] = -1
    A[:, n] = g.home1.to_numpy(float)
    return A


def _prior(teams, prev, rho, tau, tau_new, h_sd=5.0, h_mu=0.0):
    pm = (prev.reindex(teams) if prev is not None else pd.Series(np.nan, index=teams))
    mu0 = np.append(np.nan_to_num(pm.to_numpy(float), nan=0.0) * rho, h_mu)
    pv = np.append(np.where(pm.isna(), tau_new ** 2, tau ** 2), h_sd ** 2)
    return mu0, pv


class BayesRating:
    """margin_g ~ N(r_a - r_b + h*home_g, sigma^2 * s_g^2 / w_g)
       r_i ~ N(rho * last_season_i, tau^2)   (returning programs);  N(0, tau_new^2) otherwise;  h ~ N(0, 5^2)
    w_g = recency weight (1 = equal weights), s_g = pace scale (1 = constant variance). Exact Gaussian posterior.
    Ratings are points better than an average GHSA team on a neutral floor (mean is pinned near 0 by the prior)."""

    def __init__(self, g, teams, prev, hp, cap=0, weights=None, scale=None):
        g = g[g.rated & g.team1.isin(teams) & g.team2.isin(teams)]
        self.teams = list(teams); self.ix = {t: i for i, t in enumerate(self.teams)}; n = len(self.teams)
        self.hp = hp; self.sigma = hp["sigma"]
        A = _design(g, self.ix)
        y = transform(g.margin.to_numpy(float), cap)
        w = np.ones(len(g)) if weights is None else np.asarray(weights, float)
        s = np.ones(len(g)) if scale is None else np.asarray(scale, float)
        prec = w / (self.sigma ** 2 * s ** 2)
        mu0, pv = _prior(self.teams, prev, hp["rho"], hp["tau"], hp["tau_new"], hp.get("h_sd", 5.0), hp.get("h_mu", 0.0))
        P = (A.T * prec) @ A + np.diag(1 / pv)
        L = np.linalg.cholesky(P)
        Linv = np.linalg.inv(L)
        self.cov_full = Linv.T @ Linv
        self.mean_full = self.cov_full @ ((A.T * prec) @ y + mu0 / pv)
        self.mean = pd.Series(self.mean_full[:n], index=self.teams)
        self.cov = self.cov_full[:n, :n]
        self.h = float(self.mean_full[n])
        self.sd = pd.Series(np.sqrt(np.diag(self.cov)), index=self.teams)
        self.n_games = len(g)

    def predict(self, t1, t2, home1, scale=None):
        """Vectorised: arrays of team names and home flags -> (mean margin, sd, P(team1 wins))."""
        i = pd.Series(t1).map(self.ix); j = pd.Series(t2).map(self.ix)
        ok = (i.notna() & j.notna()).to_numpy()
        ii = i.fillna(0).astype(int).to_numpy(); jj = j.fillna(0).astype(int).to_numpy()
        m = self.mean_full[ii] - self.mean_full[jj] + self.h * np.asarray(home1, float)
        v = self.cov[ii, ii] + self.cov[jj, jj] - 2 * self.cov[ii, jj]
        s = np.ones(len(ii)) if scale is None else np.asarray(scale, float)
        sd = np.sqrt(self.sigma ** 2 * s ** 2 + v)
        p = norm.cdf(m / sd)
        m[~ok] = np.nan; sd[~ok] = np.nan; p[~ok] = np.nan
        return m, sd, p

    def draw(self, n, rng):
        """n joint draws of every team's rating (n x teams) from the posterior."""
        L = np.linalg.cholesky(self.cov + 1e-9 * np.eye(len(self.teams)))
        return self.mean.to_numpy() + rng.standard_normal((n, len(self.teams))) @ L.T


def _suff(g, teams, cap=0):
    """Sufficient statistics of the margin data: A'A, A'y, y'y, N (A = team design + home column)."""
    g = g[g.rated & g.team1.isin(teams) & g.team2.isin(teams)]
    ix = {t: i for i, t in enumerate(teams)}
    A = _design(g, ix); y = transform(g.margin.to_numpy(float), cap)
    return A.T @ A, A.T @ y, float(y @ y), len(y)


def neg_marglik(theta, stats, teams, prev, fix_rho=None):
    """-log p(y | sigma, tau, tau_new, rho), ratings and HFA integrated out. Woodbury keeps it O(T^3):
      S = s2 I + A V A';  log|S| = N log s2 + log|V| + log|V^-1 + A'A/s2|
      r'S^-1 r = r'r/s2 - b'(V^-1 + A'A/s2)^-1 b,   b = A'r/s2,  r = y - A mu0
    and r'r, A'r come from the sufficient statistics, so the N games never enter the loop."""
    AtA, Aty, yty, N = stats
    sigma, tau, tau_new = np.exp(theta[:3])
    rho = fix_rho if fix_rho is not None else theta[3]
    mu0, pv = _prior(teams, prev, rho, tau, tau_new)
    s2 = sigma ** 2
    Atr = Aty - AtA @ mu0
    rtr = yty - 2 * mu0 @ Aty + mu0 @ AtA @ mu0
    M = np.diag(1 / pv) + AtA / s2
    Lm = np.linalg.cholesky(M)
    z = np.linalg.solve(Lm, Atr / s2)
    quad = rtr / s2 - z @ z
    logdet = N * np.log(s2) + np.log(pv).sum() + 2 * np.log(np.diag(Lm)).sum()
    return 0.5 * (quad + logdet)


def fit_hyper(g, teams, prev, cap=0):
    """Type-II ML. With no prior season, rho/tau are not identified: every team gets tau_new."""
    from scipy.optimize import minimize
    stats = _suff(g, teams, cap)
    has_prior = prev is not None and prev.reindex(teams).notna().any()
    if not has_prior:
        f = lambda th: neg_marglik(np.array([th[0], th[1], th[1]]), stats, teams, None, fix_rho=0.0)
        res = minimize(f, np.array([np.log(12), np.log(10)]), method="Nelder-Mead",
                       options=dict(xatol=1e-4, fatol=1e-4, maxiter=400))
        s, t = np.exp(res.x)
        return dict(sigma=float(s), tau=float(t), tau_new=float(t), rho=0.0, nll=float(res.fun), n=stats[3])
    res = minimize(neg_marglik, np.array([np.log(12), np.log(8), np.log(10), 0.6]), args=(stats, teams, prev),
                   method="Nelder-Mead", options=dict(xatol=1e-4, fatol=1e-4, maxiter=800))
    s, t, tn = np.exp(res.x[:3])
    return dict(sigma=float(s), tau=float(t), tau_new=float(tn), rho=float(res.x[3]), nll=float(res.fun), n=stats[3])


# ------------------------------------------------------------------ offense / defense (points)
def offdef(g, teams, prior=None, prior_weight=1.0, lam=0.5, h_fixed=None):
    """pts_scored(a vs b) = mu + off_a - def_b + h_pts*home_a   (two rows per game, ridge toward prior).
    off_a: points a scores above what an average GHSA offense would vs the same defenses.
    def_b: points b keeps off the board vs an average defense (positive = better defense).
    off + def ~ power rating. prior: DataFrame [off, def] (last season) to shrink toward."""
    g = g[g.rated & g.team1.isin(teams) & g.team2.isin(teams)]
    ix = {t: i for i, t in enumerate(teams)}; n = len(teams)
    a = g.team1.map(ix).to_numpy(); b = g.team2.map(ix).to_numpy(); h = g.home1.to_numpy(float)
    k = 2 * n + 2; R = len(g); r = np.arange(R)
    A = np.zeros((2 * R, k)); y = np.concatenate([g.pts1.to_numpy(float), g.pts2.to_numpy(float)])
    A[r, a] = 1; A[r, n + b] = -1; A[r, 2 * n] = 1; A[r, 2 * n + 1] = h
    A[R + r, b] = 1; A[R + r, n + a] = -1; A[R + r, 2 * n] = 1; A[R + r, 2 * n + 1] = -h
    mu0 = np.zeros(k); L = np.full(k, lam if prior is None else prior_weight); L[2 * n:] = 1e-6
    if prior is not None:
        pr = prior.reindex(teams)
        mu0[:n] = np.nan_to_num(pr["off"].to_numpy(float)); mu0[n:2 * n] = np.nan_to_num(pr["def"].to_numpy(float))
        L[:n] = np.where(pr["off"].isna(), lam, prior_weight); L[n:2 * n] = np.where(pr["def"].isna(), lam, prior_weight)
    sol = np.linalg.solve(A.T @ A + np.diag(L), A.T @ y + L * mu0)
    od = pd.DataFrame({"off": sol[:n], "def": sol[n:2 * n]}, index=teams)
    od["off"] -= od["off"].mean(); od["def"] -= od["def"].mean()
    return od, float(sol[2 * n]), float(sol[2 * n + 1])


# ------------------------------------------------------------------ GHSA PSR replica (vectorised)
class PSR:
    """GHSA Post Season Ranking:  PSR = 0.35 WP + 0.35 OWP + 0.30 OOWP.
      WP   = weighted wins / contests. Win vs GHSA = 1.0, win vs non-GHSA = 0.9 (wins beyond 20% of the team's
             scheduled contests that are vs non-GHSA... see cap below). Losses 0. Forfeits count as W/L.
      OWP  = per-game mean over GHSA opponents of the opponent's WP with games vs this team removed.
      OOWP = per-game mean over GHSA opponents of the opponent's OWP.
    Fixed part (games already played, non-GHSA games) is built once; simulate() adds simulated GHSA results."""

    def __init__(self, g, teams, ng_value=0.9, cap_frac=0.20, scheduled=None):
        self.teams = list(teams); self.ix = {t: i for i, t in enumerate(self.teams)}; n = len(self.teams)
        self.ng_value, self.cap_frac = ng_value, cap_frac
        pl = g[g.played & ~g.placeholder & g.winner.notna() & (g.winner != "TIE")]
        gh = pl[pl.team2_ghsa & pl.team1.isin(self.teams) & pl.team2.isin(self.teams)]
        self.N = np.zeros((n, n)); self.W = np.zeros((n, n))   # N[i,j] games i vs j, W[i,j] wins of i over j
        a = gh.team1.map(self.ix).to_numpy(); b = gh.team2.map(self.ix).to_numpy(); w1 = (gh.winner == gh.team1).to_numpy()
        np.add.at(self.N, (a, b), 1); np.add.at(self.N, (b, a), 1)
        np.add.at(self.W, (a[w1], b[w1]), 1); np.add.at(self.W, (b[~w1], a[~w1]), 1)
        ng = pl[~pl.team2_ghsa & pl.team1.isin(self.teams)]
        self.ng_games = ng.groupby("team1").size().reindex(self.teams).fillna(0).to_numpy()
        self.ng_wins = ng[ng.winner == ng.team1].groupby("team1").size().reindex(self.teams).fillna(0).to_numpy()
        if scheduled is None:
            allg = g[~g.placeholder]
            scheduled = pd.concat([allg.team1, allg.team2[allg.team2_ghsa]]).value_counts()
        self.sched = scheduled.reindex(self.teams).fillna(0).to_numpy()

    def compute(self, N=None, W=None):
        N = self.N if N is None else N; W = self.W if W is None else W
        gw = W.sum(1); gn = N.sum(1)
        cap = np.floor(self.cap_frac * self.sched + 1e-9)
        excess = np.maximum(0, self.ng_wins - cap)
        num = gw + self.ng_value * (self.ng_wins - excess)
        den = gn + self.ng_games - excess
        wp = np.divide(num, den, out=np.full(len(num), np.nan), where=den > 0)
        # opponent o's WP with games vs t removed: (num_o - W[o,t]) / (den_o - N[o,t])
        num_ex = num[None, :] - W.T                    # [t, o]
        den_ex = den[None, :] - N                       # N symmetric
        wpx = np.divide(num_ex, den_ex, out=np.zeros_like(num_ex), where=den_ex > 0)
        owp = np.divide((N * wpx).sum(1), gn, out=np.full(len(gn), np.nan), where=gn > 0)
        oo = np.nan_to_num(owp)
        oowp = np.divide(N @ oo, gn, out=np.full(len(gn), np.nan), where=gn > 0)
        psr = 0.35 * wp + 0.35 * owp + 0.30 * oowp
        return pd.DataFrame({"wp": wp, "owp": owp, "oowp": oowp, "psr": psr, "gp": gn + self.ng_games},
                            index=self.teams)


def site_note(h):
    return {1: "Home", -1: "Away", 0: "Neutral"}[int(h)]


def save_json(obj, path):
    pathlib.Path(path).write_text(json.dumps(obj, indent=1, default=float))
