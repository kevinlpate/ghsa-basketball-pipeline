"""Write the dashboard's data files (output/dashboard/*.csv). Every file carries a gender column (M/F); the page's
Boys/Girls switch filters on it. Called at the end of run_update.py.
  teams.csv        one row per team: ratings, ranks, résumé pieces, trend, projected PSR
  schedule.csv     one row per team-game: results, walk-forward pregame win chance, projected score for upcoming
  games.csv        GHSA-vs-GHSA games in the next 7 days, with predictions
  odds.csv         projected PSR (and bracket odds once the state tournament is set)
  params.csv       per gender: sigma, home court, points-model constants, in-game model constants
  scorecard.csv    live accuracy by update block; calibration.csv: live + 2025-26 backtest calibration
"""
import json, numpy as np, pandas as pd
import model as M, config as C

OUT = M.ROOT / "output"; D = OUT / "dashboard"; D.mkdir(parents=True, exist_ok=True)


def write(R, T, P, LC, O, asof):
    # ---------------- teams
    t = T[T.rated].copy()
    od = O.set_index(["gender", "team"])
    keyz = list(zip(t.gender, t.team))
    for c in ("proj_rank_med", "proj_rank_lo", "proj_rank_hi", "p_top32", "p_top16", "p_top8", "p_no1", "proj_psr", "games_left"):
        t[c] = [od[c].get(k, np.nan) for k in keyz]
    cols = ["gender", "team", "cls", "bracket", "region", "private", "record", "wins", "losses", "ghsa_wins", "ghsa_losses",
            "power", "power_sd", "power_80", "power_rank", "power_rank_class", "colley", "colley_rank", "colley_rank_class",
            "psr", "psr_rank_class", "psr_mine", "off_rating", "def_rating", "off_rank_class", "def_rank_class", "ppg", "papg",
            "lastn", "trend_pts", "trend", "wapt", "wapt_rank_class", "bubble_power", "elite_power", "p_match", "p_match_elite",
            "sched_losses", "sched_rank_class", "sos", "sos_rank_class", "best_win", "losses_to", "resume_score",
            "resume_rank_class", "resume_base_rank", "resume_rank", "h2h_note", "rating_vs_resume",
            "proj_rank_med", "proj_rank_lo", "proj_rank_hi", "p_top32", "p_top16", "p_top8", "p_no1", "proj_psr", "games_left"]
    t = t[cols].rename(columns={"cls": "class"})
    for c in t.columns:
        if c.endswith("rank") or c.endswith("rank_class") or c in ("region", "resume_base_rank", "rating_vs_resume",
                                                                       "proj_rank_med", "proj_rank_lo", "proj_rank_hi", "games_left"):
            t[c] = pd.to_numeric(t[c], errors="coerce").round().astype("Int64")
    t["record"] = t.record.str.replace("–", "-")
    t.round(4).to_csv(D / "teams.csv", index=False)

    # ---------------- schedule (both perspectives)
    rows = []
    for g in "MF":
        r = R[g]; gs = r["gs"]; pre = r["pre"]; up = r["up"].set_index(["date", "team1", "team2"])
        for x in gs[~gs.placeholder | gs.played].itertuples():
            if x.status == "cancelled":
                continue
            for me, op, pf, pa, s_, first in ((x.team1, x.team2, x.pts1, x.pts2, x.home1, True),
                                              (x.team2, x.team1, x.pts2, x.pts1, -x.home1, False)):
                if not first and not x.team2_ghsa:
                    continue
                res = ""
                if x.played and isinstance(x.winner, str):
                    res = "W" if x.winner == me else "L"
                    if x.forfeit: res += " (forfeit)"
                p = pre.get(x.Index); pw = pm = None
                if p is not None:
                    pw = p[0] if first else 1 - p[0]; pm = p[1] if first else -p[1]
                status = "final" if x.played else ("upcoming" if x.date.date() >= asof else "awaiting score")
                ppf = ppa = None
                if not x.played and (x.date, x.team1, x.team2) in up.index:
                    u = up.loc[(x.date, x.team1, x.team2)]
                    if isinstance(u, pd.DataFrame): u = u.iloc[0]
                    pw = u.p_team1 if first else 1 - u.p_team1; pm = u.pred_margin if first else -u.pred_margin
                    ppf, ppa = (u.pred_pts1, u.pred_pts2) if first else (u.pred_pts2, u.pred_pts1)
                rows.append(dict(gender=g, team=me, date=x.date.date().isoformat(),
                                 round="State " + x.round if x.stage == "state" else "Regular season",
                                 opponent=op, opp_ghsa=bool(x.team2_ghsa) or not first,
                                 site={1: "Home", -1: "Away", 0: "Neutral"}[int(s_)], result=res,
                                 pts_for=pf if x.played else ppf, pts_against=pa if x.played else ppa,
                                 pregame_win_prob=None if pw is None or pd.isna(pw) else round(float(pw), 3),
                                 pregame_margin=None if pm is None or pd.isna(pm) else round(float(pm), 1), status=status))
    SC = pd.DataFrame(rows).sort_values(["gender", "team", "date"])
    for c in ("pts_for", "pts_against"):
        SC[c] = pd.to_numeric(SC[c], errors="coerce").round().astype("Int64")
    SC.to_csv(D / "schedule.csv", index=False)

    # ---------------- this week's games (home team first; neutral: team1 as "home")
    Ti = T.set_index(["gender", "team"])
    wk = P[(P.status == "upcoming") & (pd.to_datetime(P.date) < pd.Timestamp(asof) + pd.Timedelta(days=7))].copy()
    gr = []
    for x in wk.itertuples():
        h1 = x.home1 >= 0
        H, A = (x.team1, x.team2) if h1 else (x.team2, x.team1)
        ph = x.p_team1 if h1 else 1 - x.p_team1
        sh, sa = (x.pred_pts1, x.pred_pts2) if h1 else (x.pred_pts2, x.pred_pts1)
        g = x.gender
        gv = lambda tm, c: Ti[c].get((g, tm), None)
        gr.append(dict(gender=g, date=str(x.date), round="Regular season", neutral=bool(x.home1 == 0),
                       home=H, home_class=gv(H, "bracket"), home_record=str(gv(H, "record") or "").replace("–", "-"),
                       home_power=round(float(gv(H, "power")), 1), home_resume_rank=gv(H, "resume_rank_class"),
                       away=A, away_class=gv(A, "bracket"), away_record=str(gv(A, "record") or "").replace("–", "-"),
                       away_power=round(float(gv(A, "power")), 1), away_resume_rank=gv(A, "resume_rank_class"),
                       home_pts=int(sh), away_pts=int(sa), favorite=x.favorite, p_favorite=round(x.p_favorite, 3),
                       p_home=round(float(ph), 3), spread=round(x.spread, 1)))
    GW = pd.DataFrame(gr)
    if len(GW):
        for c in ("home_resume_rank", "away_resume_rank"):
            GW[c] = pd.to_numeric(GW[c], errors="coerce").round().astype("Int64")
        GW = GW.sort_values(["gender", "date", "p_favorite"])
    GW.to_csv(D / "games.csv", index=False)

    # ---------------- odds
    o = O.copy()
    o = o[[k in Ti.index and bool(Ti.at[k, "rated"]) for k in zip(o.gender, o.team)]]
    for c in ("proj_rank_med", "proj_rank_lo", "proj_rank_hi", "games_left"):
        o[c] = o[c].round().astype("Int64")
    o.round(4).to_csv(D / "odds.csv", index=False)

    # ---------------- params (per gender) incl. in-game model
    wp = json.loads((OUT / "inplay_params.json").read_text()) if (OUT / "inplay_params.json").exists() else {}
    pr = []
    for g in "MF":
        r = R[g]; w = wp.get(g, {})
        pr.append(dict(gender=g, sigma=round(r["B"].sigma, 3), hfa=round(r["B"].h, 3), mu=round(r["mu_pts"], 3),
                       h_pts=round(r["h_pts"], 3), league_total=round(r["league"], 2), shrink=C.SCORE_TOTAL_SHRINK,
                       q_minutes=8, ot_minutes=4, inplay=json.dumps(w, separators=(",", ":")), asof=asof.isoformat()))
    pd.DataFrame(pr).to_csv(D / "params.csv", index=False)

    # ---------------- live scorecard by update block + calibration
    if LC is not None and len(LC):
        L = LC.copy(); L["blk"] = M.update_block(pd.to_datetime(L.date))
        S = L.groupby(["gender", "blk"]).agg(first_date=("date", "min"), last_date=("date", "max"), games=("correct", "size"),
                                             correct=("correct", "sum"), log_loss=("logloss", "mean")).reset_index()
        S["accuracy"] = (S.correct / S.games).round(4); S["log_loss"] = S.log_loss.round(4)
        S["label"] = [f"{pd.Timestamp(a):%b %-d}–{pd.Timestamp(b):%b %-d}" for a, b in zip(S.first_date, S.last_date)]
        S = S[S.games >= 3]
    else:
        S = pd.DataFrame(columns=["gender", "blk", "first_date", "last_date", "games", "correct", "log_loss", "accuracy", "label"])
    S.to_csv(D / "scorecard.csv", index=False)
    cal = []
    bins = [.5, .6, .7, .8, .9, .95, 1.0001]; lab = ["50-60%", "60-70%", "70-80%", "80-90%", "90-95%", "95-100%"]
    if LC is not None and len(LC):
        for g, d in LC.groupby("gender"):
            b = pd.cut(d.p_favorite, bins, labels=lab, right=False)
            c = d.groupby(b, observed=True).agg(games=("correct", "size"), predicted=("p_favorite", "mean"), actual=("correct", "mean")).reset_index()
            cal.append(c.rename(columns={"p_favorite": "bin"}).assign(gender=g, source="live"))
    bc = OUT / "calibration_backtest.csv"
    if bc.exists():
        cal.append(pd.read_csv(bc).assign(source="backtest 2025-26"))
    CA = pd.concat(cal) if cal else pd.DataFrame(columns=["bin", "games", "predicted", "actual", "gender", "source"])
    CA.round(4).to_csv(D / "calibration.csv", index=False)
    bs = OUT / "backtest_summary.csv"
    if bs.exists():
        b = pd.read_csv(bs); b = b[b.variant == "base"][["gender", "n", "acc", "logloss", "brier", "mae"]]
        b.round(4).to_csv(D / "backtest.csv", index=False)
    print({f.name: sum(1 for _ in open(f)) - 1 for f in sorted(D.glob("*.csv"))})
