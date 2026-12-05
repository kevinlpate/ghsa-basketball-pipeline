"""Walk-forward backtest of the Bayesian power rating, 2025-26 (the one finished season with a prior season).

  python3 src/backtest.py            all variants, both genders  (~1-2 min)
  python3 src/backtest.py quick      base model only

Honest out-of-sample design
  * Walk-forward: for every update block (Wed-Fri, Sat-Tue), ratings are fit on games BEFORE the block and used
    to predict the block's games. Block 0 = opening week, predicted from the prior alone.
  * Hyperparameters (sigma, tau, tau_new, rho) are learned by marginal likelihood on the OTHER gender's 2025-26
    season. So the boys backtest uses settings tuned on girls and vice versa - nothing is tuned on the games scored.
  * Prior = last season's final rating (2024-25, which itself had no prior).
  * Every game GHSA-vs-GHSA with a score counts, state playoffs included. Forfeits and non-GHSA games are out.
Variants are compared on log-loss; a change ships only if it beats the base in BOTH genders.
Outputs: output/backtest_summary.csv, output/backtest_rows.csv, output/calibration_backtest.csv, output/hyperparams.json
"""
import sys, json, pathlib, warnings
import numpy as np, pandas as pd
warnings.filterwarnings("ignore")
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import model as M

OUT = M.ROOT / "output"; OUT.mkdir(exist_ok=True)
TEST, PREV = "2025-2026", "2024-2025"


def season_teams(G, s):
    d = G[(G.season == s) & G.rated]
    return sorted(set(d.team1) | set(d.team2))


def prepare(gender, cap=0):
    G = M.load(gender)
    t_prev, t_test = season_teams(G, PREV), season_teams(G, TEST)
    hp0 = M.fit_hyper(G[G.season == PREV], t_prev, None, cap)
    B0 = M.BayesRating(G[G.season == PREV], t_prev, None, hp0, cap=cap)
    prior = B0.mean
    hp1 = M.fit_hyper(G[G.season == TEST], t_test, prior, cap)
    return dict(G=G, t_test=t_test, hp0=hp0, hp1=hp1, prior=prior, h_prev=B0.h)


def walk(ctx, hp, cap=0, half_life=None, tau_mult=1.0, rho_override=None, pace_k=0.0, no_hfa=False, trend_beta=0.0,
         h_prior_sd=None):
    G = ctx["G"]; g = G[G.season == TEST]; teams = ctx["t_test"]
    hp = dict(hp); hp["tau"] *= tau_mult
    if h_prior_sd:
        hp["h_mu"], hp["h_sd"] = ctx["h_prev"], h_prior_sd
    if rho_override is not None:
        hp["rho"] = rho_override
    if no_hfa:
        hp["h_sd"] = 1e-4
    rows = []
    for k in sorted(g.blk.unique()):
        te = g[(g.blk == k) & g.rated]
        if not len(te):
            continue
        tr = g[g.blk < k]
        cut = te.date.min()
        w = None if not half_life else 0.5 ** ((cut - tr[tr.rated].date).dt.days.to_numpy() / half_life)
        s_tr = s_te = None
        if pace_k:
            od, mu, hpts = M.offdef(tr, teams) if tr.rated.sum() > 50 else (None, None, None)
            if od is not None:
                def tot(d):
                    o1, d1 = d.team1.map(od["off"]).fillna(0), d.team1.map(od["def"]).fillna(0)
                    o2, d2 = d.team2.map(od["off"]).fillna(0), d.team2.map(od["def"]).fillna(0)
                    return (2 * mu + o1 - d2 + o2 - d1).to_numpy()
                lg = 2 * mu
                s_tr = np.clip(tot(tr[tr.rated]) / lg, 0.6, 1.5) ** pace_k
                s_te = np.clip(tot(te) / lg, 0.6, 1.5) ** pace_k
        B = M.BayesRating(tr, teams, ctx["prior"], hp, cap=cap, weights=w, scale=s_tr)
        m, sd, p = B.predict(te.team1, te.team2, te.home1, scale=s_te)
        if trend_beta:
            tf = trend_feature(tr, B)
            adj = trend_beta * (te.team1.map(tf).fillna(0).to_numpy() - te.team2.map(tf).fillna(0).to_numpy())
            from scipy.stats import norm
            m = m + adj; p = norm.cdf(m / sd)
        gp = pd.concat([tr[tr.rated].team1, tr[tr.rated].team2]).value_counts()
        rows.append(pd.DataFrame({"blk": k, "date": te.date.to_numpy(), "team1": te.team1.to_numpy(),
                                  "team2": te.team2.to_numpy(), "home1": te.home1.to_numpy(), "stage": te.stage.to_numpy(),
                                  "margin": te.margin.to_numpy(), "pred": m, "sd": sd, "p": p,
                                  "gp_min": np.minimum(te.team1.map(gp).fillna(0), te.team2.map(gp).fillna(0)).to_numpy()}))
    R = pd.concat(rows)
    R["y"] = (R.margin > 0).astype(int)
    return R


def trend_feature(tr, B, n=4):
    """Average opponent-adjusted game score over a team's last n games minus its current rating."""
    d = tr[tr.rated]
    a = pd.DataFrame({"team": d.team1, "date": d.date, "gs": d.margin + d.team2.map(B.mean) - B.h * d.home1})
    b = pd.DataFrame({"team": d.team2, "date": d.date, "gs": -d.margin + d.team1.map(B.mean) + B.h * d.home1})
    L = pd.concat([a, b]).sort_values("date")
    last = L.groupby("team").tail(n).groupby("team").gs.mean()
    cnt = L.groupby("team").size()
    return (last - B.mean.reindex(last.index)).where(cnt.reindex(last.index) >= n)


def metrics(R):
    p = np.clip(R.p.to_numpy(), 1e-6, 1 - 1e-6); y = R.y.to_numpy()
    ll = -(y * np.log(p) + (1 - y) * np.log(1 - p))
    return dict(n=len(R), logloss=ll.mean(), brier=np.mean((p - y) ** 2), acc=np.mean((p > .5) == y),
                mae=np.mean(np.abs(R.pred - R.margin)), early_ll=ll[R.blk.to_numpy() <= 3].mean(),
                late_ll=ll[R.blk.to_numpy() > 3].mean())


def paired(R, B0):
    def ll(R):
        p = np.clip(R.p.to_numpy(), 1e-6, 1 - 1e-6); y = R.y.to_numpy()
        return -(y * np.log(p) + (1 - y) * np.log(1 - p))
    d = ll(R) - ll(B0)
    return d.mean(), 1.96 * d.std() / np.sqrt(len(d))


def calibration(R):
    pf = np.maximum(R.p, 1 - R.p); fav_won = np.where(R.p >= .5, R.y, 1 - R.y)
    bins = [.5, .6, .7, .8, .9, .95, 1.0001]; lab = ["50-60%", "60-70%", "70-80%", "80-90%", "90-95%", "95-100%"]
    c = pd.cut(pf, bins, labels=lab, right=False)
    return pd.DataFrame({"bin": c, "p": pf, "won": fav_won}).groupby("bin", observed=True).agg(
        games=("won", "size"), predicted=("p", "mean"), actual=("won", "mean")).reset_index()


def main(argv):
    quick = "quick" in argv
    ctx = {g: prepare(g) for g in "MF"}
    other = {"M": "F", "F": "M"}
    hp = {g: ctx[other[g]]["hp1"] for g in "MF"}          # cross-gender hyperparameters
    M.save_json({g: dict(no_prior_2024_25=ctx[g]["hp0"], with_prior_2025_26=ctx[g]["hp1"]) for g in "MF"},
                OUT / "hyperparams_backtest.json")
    for g in "MF":
        print(g, "hp (own, 2025-26):", {k: round(v, 3) for k, v in ctx[g]["hp1"].items()})
    variants = {"base": {}}
    if not quick:
        variants.update({
            "own-gender hyperparams (in-sample)": dict(own=True),
            "no home court": dict(no_hfa=True),
            "home court prior = last season (sd 0.5)": dict(h_prior_sd=0.5),
            "home court prior = last season (sd 1.0)": dict(h_prior_sd=1.0),
            **{f"MOV cap {c}": dict(cap=c) for c in (15, 20, 25, 30, 40)},
            **{f"recency half-life {h}d": dict(half_life=h) for h in (21, 42, 84)},
            **{f"prior tau x{m}": dict(tau_mult=m) for m in (0.5, 0.75, 1.5, 2.0)},
            "prior rho = 1.0": dict(rho_override=1.0), "prior rho = 0.5": dict(rho_override=0.5),
            "no prior (rho = 0)": dict(rho_override=0.0),
            **{f"pace variance k={k}": dict(pace_k=k) for k in (0.5, 1.0, 1.5)},
        })
    res, rows_base = [], {}
    capctx = {}
    for name, kw in variants.items():
        kw = dict(kw)
        own = kw.pop("own", False)
        for g in "MF":
            if kw.get("cap"):
                key = (g, kw["cap"])
                if key not in capctx:
                    capctx[key] = prepare(g, kw["cap"])
                    capctx[(other[g], kw["cap"])] = capctx.get((other[g], kw["cap"])) or prepare(other[g], kw["cap"])
                c = capctx[key]; h = capctx[(other[g], kw["cap"])]["hp1"]
            else:
                c = ctx[g]; h = ctx[g]["hp1"] if own else hp[g]
            R = walk(c if not kw.get("cap") else c, h, **kw)
            if name == "base":
                rows_base[g] = R
            m = metrics(R); m.update(variant=name, gender=g)
            if name != "base":
                m["dll_vs_base"], m["dll_ci95"] = paired(R, rows_base[g])
            res.append(m)
            print(f"  {name:38s} {g}  n={m['n']}  ll={m['logloss']:.4f}  acc={m['acc']:.3f}  mae={m['mae']:.2f}"
                  + (f"  d={m['dll_vs_base']:+.4f}±{m['dll_ci95']:.4f}" if name != "base" else ""))
    S = pd.DataFrame(res)
    S.to_csv(OUT / "backtest_summary.csv", index=False)
    B = pd.concat([r.assign(gender=g) for g, r in rows_base.items()])
    B.to_csv(OUT / "backtest_rows.csv", index=False)
    C = pd.concat([calibration(r).assign(gender=g) for g, r in rows_base.items()])
    C.to_csv(OUT / "calibration_backtest.csv", index=False)
    print(C.to_string(index=False))


if __name__ == "__main__":
    main(sys.argv[1:])
