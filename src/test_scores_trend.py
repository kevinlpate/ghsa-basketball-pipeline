"""Two walk-forward tests on 2025-26 (cross-gender: anything fitted is fitted on the other gender).

1) Projected totals. Margin comes from the power rating; the total comes from the offense/defense points model,
   shrunk toward the league-average total by beta:  total = league + beta * (model_total - league).
   Compared: additive points model vs a multiplicative ("pace") model, log(pts) = m + o_a - d_b + h, which lets a
   fast team inflate both teams' scores. Metric: MAE / RMSE of the total and of each team's points.
2) Trend. Feature = (last-4-game opponent-adjusted performance - rating), team1 minus team2. If it carried signal,
   residual margin = beta * feature with beta > 0 out of sample, and log-loss would improve.
Outputs: output/test_scores.csv, output/test_trend.csv
"""
import sys, pathlib, warnings
import numpy as np, pandas as pd
from scipy.stats import norm
warnings.filterwarnings("ignore")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import model as M, backtest as BT

OUT = M.ROOT / "output"


def logpts(g, teams, lam=8.0):
    """Multiplicative points model on log points (ridge). Returns predictor of (pts_a, pts_b)."""
    g = g[g.rated & g.team1.isin(teams) & g.team2.isin(teams) & (g.pts1 > 0) & (g.pts2 > 0)]
    ix = {t: i for i, t in enumerate(teams)}; n = len(teams)
    a = g.team1.map(ix).to_numpy(); b = g.team2.map(ix).to_numpy(); h = g.home1.to_numpy(float); R = len(g); r = np.arange(R)
    A = np.zeros((2 * R, 2 * n + 2)); y = np.log(np.concatenate([g.pts1, g.pts2]).astype(float))
    A[r, a] = 1; A[r, n + b] = -1; A[r, 2 * n] = 1; A[r, 2 * n + 1] = h
    A[R + r, b] = 1; A[R + r, n + a] = -1; A[R + r, 2 * n] = 1; A[R + r, 2 * n + 1] = -h
    L = np.full(2 * n + 2, lam); L[2 * n:] = 1e-6
    s = np.linalg.solve(A.T @ A + np.diag(L), A.T @ y)
    o = pd.Series(s[:n], index=teams); d = pd.Series(s[n:2 * n], index=teams)
    def f(t1, t2, h1):
        p1 = np.exp(s[2 * n] + t1.map(o).fillna(0).to_numpy() - t2.map(d).fillna(0).to_numpy() + s[2 * n + 1] * h1)
        p2 = np.exp(s[2 * n] + t2.map(o).fillna(0).to_numpy() - t1.map(d).fillna(0).to_numpy() - s[2 * n + 1] * h1)
        return p1, p2
    return f


def run(gender, hp, ctx):
    G = ctx["G"]; g = G[G.season == BT.TEST]; teams = ctx["t_test"]
    gp_ = G[(G.season == BT.PREV)]
    prior_od = M.offdef(gp_, BT.season_teams(G, BT.PREV))[0]
    rows = []
    for k in sorted(g.blk.unique()):
        te = g[(g.blk == k) & g.rated]; tr = g[g.blk < k]
        if not len(te) or tr.rated.sum() < 100:
            continue
        B = M.BayesRating(tr, teams, ctx["prior"], hp)
        m, sd, p = B.predict(te.team1, te.team2, te.home1)
        od, mu, hpts = M.offdef(tr, teams, prior=prior_od)
        o1, d1 = te.team1.map(od["off"]).fillna(0), te.team1.map(od["def"]).fillna(0)
        o2, d2 = te.team2.map(od["off"]).fillna(0), te.team2.map(od["def"]).fillna(0)
        tot_add = (2 * mu + o1 - d2 + o2 - d1).to_numpy()
        f = logpts(tr, teams); q1, q2 = f(te.team1, te.team2, te.home1.to_numpy(float))
        league = float((tr[tr.rated].pts1 + tr[tr.rated].pts2).mean())
        tf = BT.trend_feature(tr, B)
        rows.append(pd.DataFrame({"blk": k, "m": m, "sd": sd, "p": p, "margin": te.margin.to_numpy(),
                                  "total": (te.pts1 + te.pts2).to_numpy(), "pts1": te.pts1.to_numpy(), "pts2": te.pts2.to_numpy(),
                                  "tot_add": tot_add, "tot_mult": q1 + q2, "m_mult": q1 - q2, "league": league,
                                  "trend": (te.team1.map(tf) - te.team2.map(tf)).to_numpy()}))
    return pd.concat(rows).assign(gender=gender)


def main():
    ctx = {g: BT.prepare(g) for g in "MF"}
    R = pd.concat([run(g, ctx["F" if g == "M" else "M"]["hp1"], ctx[g]) for g in "MF"])
    # ---- totals: beta fitted on the other gender
    out = []
    for g in "MF":
        tr, te = R[R.gender != g], R[R.gender == g]
        for name, col in (("additive", "tot_add"), ("multiplicative", "tot_mult")):
            x = tr[col] - tr.league; yv = tr.total - tr.league
            beta = float((x * yv).sum() / (x * x).sum())
            pred = te.league + beta * (te[col] - te.league)
            pr1 = (pred + te.m) / 2; pr2 = (pred - te.m) / 2
            out.append(dict(gender=g, model=name, beta=round(beta, 3), total_mae=np.mean(np.abs(pred - te.total)),
                            total_rmse=np.sqrt(np.mean((pred - te.total) ** 2)),
                            team_pts_mae=np.mean(np.abs(np.r_[pr1 - te.pts1, pr2 - te.pts2])),
                            league_only_total_mae=np.mean(np.abs(te.league - te.total))))
        # margin from the multiplicative model vs the power rating
        out.append(dict(gender=g, model="margin: power rating", total_mae=np.mean(np.abs(te.m - te.margin))))
        out.append(dict(gender=g, model="margin: multiplicative pts model", total_mae=np.mean(np.abs(te.m_mult - te.margin))))
    S = pd.DataFrame(out); S.to_csv(OUT / "test_scores.csv", index=False); print(S.round(3).to_string(index=False))
    # ---- trend
    tt = []
    for g in "MF":
        tr, te = R[(R.gender != g) & R.trend.notna()], R[(R.gender == g) & R.trend.notna()]
        x = tr.trend; res = tr.margin - tr.m
        beta = float((x * res).sum() / (x * x).sum()); se = float(np.sqrt(((res - beta * x) ** 2).mean() / (x * x).sum()))
        p0 = np.clip(te.p, 1e-6, 1 - 1e-6); p1 = np.clip(norm.cdf((te.m + beta * te.trend) / te.sd), 1e-6, 1 - 1e-6)
        y = (te.margin > 0).astype(int)
        ll = lambda p: float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean())
        tt.append(dict(gender=g, n=len(te), beta_from_other_gender=round(beta, 4), beta_se=round(se, 4),
                       logloss_without=round(ll(p0), 4), logloss_with=round(ll(p1), 4)))
    T = pd.DataFrame(tt); T.to_csv(OUT / "test_trend.csv", index=False); print(T.to_string(index=False))


if __name__ == "__main__":
    main()
