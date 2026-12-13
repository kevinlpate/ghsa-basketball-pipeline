"""TWICE-WEEKLY UPDATE (Wednesday after Tuesday games, Saturday after Friday games).

  python3 src/run_update.py              fetch GHSA + rebuild everything
  python3 src/run_update.py --no-fetch   reuse the raw pages already downloaded

Steps: fetch -> parse (+ data-quality report) -> per gender: power rating, Colley, offense/defense, WBHF Résumé,
GHSA PSR (official + replica), trend, predictions, projected PSR -> save predictions to the archive (before tip-off)
-> score older predictions against results (live scorecard) -> workbook -> dashboard data files.
"""
import sys, json, pathlib, datetime, warnings, shutil
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd
SRC = pathlib.Path(__file__).resolve().parent; sys.path.insert(0, str(SRC))
import model as M, config as C, season as S, workbook as WB

ROOT = SRC.parent; OUT = ROOT / "output"; ARCH = OUT / "archive"; DASHD = OUT / "dashboard"
for p in (OUT, ARCH, DASHD):
    p.mkdir(parents=True, exist_ok=True)
GLAB = {"M": "Boys", "F": "Girls"}


def step(m):
    print(f"\n=== {m}", flush=True)


def today_et():
    from zoneinfo import ZoneInfo
    return datetime.datetime.now(ZoneInfo("America/New_York")).date()


def stale_guard(asof):
    """Stop the run if GHSA scores look stale: most games from 2-6 days ago still unscored.
    (Dec 2026: cloud runs reused Dec 5 pages for a week because a git clone made them look new.)"""
    import pandas as pd
    g = pd.read_csv(ROOT / "data" / "clean" / "games.csv", low_memory=False)
    lo, hi = str(asof - datetime.timedelta(days=6)), str(asof - datetime.timedelta(days=2))
    w = g[(g.date >= lo) & (g.date <= hi) & (g.stage == "regular") & ~g.placeholder.astype(bool)]
    if len(w) >= 40 and (~w.played.astype(bool)).mean() > 0.5:
        raise SystemExit(f"STALE DATA: {(~w.played.astype(bool)).sum()} of {len(w)} games from {lo} to {hi} have no "
                         "score. GHSA pages were probably not re-downloaded (or GHSA stopped posting). Not publishing.")


def main(argv):
    if "--no-fetch" not in argv:
        step("fetch GHSA")
        import fetch
        try:
            fetch.main([a for a in argv if a in ("--force", "--explain")])
        except Exception as e:  # noqa
            print("!! fetch failed, continuing with the pages already downloaded:", e)
    step("parse"); import parse; parse.main()
    asof = today_et()
    if "--allow-stale" not in argv:
        stale_guard(asof)
    hp_path = OUT / "hyperparams.json"
    hp_json = json.loads(hp_path.read_text()) if hp_path.exists() else {}
    R = {}
    for g in "MF":
        step(f"{GLAB[g]}: ratings, predictions, projected PSR")
        R[g] = S.run(g, hp_json, asof)
        B = R[g]["B"]
        print(f"  {GLAB[g]}: {B.n_games} rated games | sigma {B.sigma:.1f} pts, home court {B.h:+.2f}, "
              f"prior rho {R[g]['hp']['rho']:.2f}, tau {R[g]['hp']['tau']:.1f}")
    hp_path.write_text(json.dumps(hp_json, indent=1))
    cur = R["M"]["cur"]

    # ------------------------------------------------ ratings table (both genders)
    T = pd.concat([R[g]["T"] for g in "MF"]).reset_index()
    T.round(5).to_csv(OUT / "ratings_latest.csv", index=False, encoding="utf-8-sig")

    # ------------------------------------------------ predictions + archive (saved before tip-off)
    P = pd.concat([R[g]["up"] for g in "MF"])
    keep = ["gender", "date", "status", "team1", "team2", "home1", "neutral", "pred_margin", "pred_sd", "p_team1",
            "pred_pts1", "pred_pts2", "favorite", "p_favorite", "spread", "made_on"]
    P = P[keep].sort_values(["gender", "date", "team1"])
    P["date"] = P.date.dt.date
    P.round(4).to_csv(OUT / "predictions_latest.csv", index=False, encoding="utf-8-sig")
    stamp = f"{asof.isoformat()}_{datetime.datetime.now():%H%M}"
    # saved before tip-off; gzipped so a season of daily runs stays small in git
    P[P.status == "upcoming"].round(4).to_csv(ARCH / f"predictions_{stamp}.csv.gz", index=False, compression="gzip")

    # ------------------------------------------------ live scorecard: archived predictions vs results
    step("live scorecard")
    res = pd.concat([R[g]["played"].assign(gender=g) for g in "MF"])
    res = res[res.rated][["gender", "date", "team1", "team2", "pts1", "pts2", "winner", "home1"]].copy()
    res["date"] = res.date.dt.date.astype(str)
    L = []
    for f in sorted(list(ARCH.glob("predictions_*.csv")) + list(ARCH.glob("predictions_*.csv.gz"))):
        p = pd.read_csv(f, encoding="utf-8-sig") if f.suffix == ".csv" else pd.read_csv(f, compression="gzip")
        p["date"] = p.date.astype(str)
        L.append(p)
    LC = pd.DataFrame()
    if L:
        A = pd.concat(L)
        A = A[A.made_on.astype(str) < A.date]                        # made before game day (strict: no same-day predictions)
        A = A.sort_values("made_on").drop_duplicates(["gender", "date", "team1", "team2"], keep="last")
        LC = A.merge(res, on=["gender", "date", "team1", "team2"], how="inner")
        LC["correct"] = LC.favorite == LC.winner
        LC["y"] = (LC.winner == LC.team1).astype(int)
        p_ = LC.p_team1.clip(1e-6, 1 - 1e-6)
        LC["logloss"] = -(LC.y * np.log(p_) + (1 - LC.y) * np.log(1 - p_))
        LC["actual_margin"] = LC.pts1 - LC.pts2
        LC.to_csv(OUT / "live_scorecard.csv", index=False, encoding="utf-8-sig")
        for g in "MF":
            d = LC[LC.gender == g]
            if len(d):
                print(f"  {GLAB[g]}: {len(d)} games scored  {d.correct.mean():.1%} correct  log-loss {d.logloss.mean():.3f}")
    if LC.empty:
        print("  no archived predictions have been played yet")

    # ------------------------------------------------ workbook
    step("workbook")
    Ti = T.set_index(["gender", "team"])
    def tv(g, t, c):
        try:
            return Ti.at[(g, t), c]
        except KeyError:
            return None
    wk = P[(P.status == "upcoming") & (pd.to_datetime(P.date) < pd.Timestamp(asof) + pd.Timedelta(days=7))].copy()
    rows = []
    for x in wk.itertuples():
        away_is_1 = x.home1 <= 0
        A_, H_ = (x.team1, x.team2) if away_is_1 else (x.team2, x.team1)
        pa, ph = (x.pred_pts1, x.pred_pts2) if away_is_1 else (x.pred_pts2, x.pred_pts1)
        fav = x.favorite; dog = x.team2 if fav == x.team1 else x.team1
        rows.append({"Gender": GLAB[x.gender], "Date": x.date, "Away": A_, "Away Record": tv(x.gender, A_, "record"),
                     "Away Class": tv(x.gender, A_, "bracket"), "Away Résumé Rank": tv(x.gender, A_, "resume_rank_class"),
                     "Away Power Rank": tv(x.gender, A_, "power_rank_class"),
                     "Home": H_, "Home Record": tv(x.gender, H_, "record"), "Home Class": tv(x.gender, H_, "bracket"),
                     "Home Résumé Rank": tv(x.gender, H_, "resume_rank_class"), "Home Power Rank": tv(x.gender, H_, "power_rank_class"),
                     "Neutral": "Yes" if x.home1 == 0 else "",
                     "Predicted Score": f"{fav} {max(pa, ph)}, {dog} {min(pa, ph)}",
                     "Favorite": fav, "Spread": round(x.spread, 1), "Win Prob": round(x.p_favorite, 3)})
    games = pd.DataFrame(rows)
    if len(games):
        for c in ("Away Résumé Rank", "Away Power Rank", "Home Résumé Rank", "Home Power Rank"):
            games[c] = pd.to_numeric(games[c], errors="coerce").astype("Int64")
        games = games.sort_values(["Date", "Gender", "Win Prob"])
    # last results: predictions scored in the last 8 days
    lr = pd.DataFrame()
    if not LC.empty:
        d = LC[pd.to_datetime(LC.date) >= pd.Timestamp(asof) - pd.Timedelta(days=8)]
        lr = pd.DataFrame({"Gender": d.gender.map(GLAB), "Date": d.date,
                           "Away": np.where(d.home1_x <= 0, d.team1, d.team2), "Home": np.where(d.home1_x <= 0, d.team2, d.team1),
                           "Final": [f"{t1} {int(a)}, {t2} {int(b)}" for t1, a, t2, b in zip(d.team1, d.pts1, d.team2, d.pts2)],
                           "Predicted": [f"{t1} {a}, {t2} {b}" for t1, a, t2, b in zip(d.team1, d.pred_pts1, d.team2, d.pred_pts2)],
                           "Favorite": d.favorite, "Pregame Win Prob": d.p_favorite.round(3),
                           "Result": np.where(d.correct, "Favorite won", "UPSET")}).sort_values(["Date", "Gender"])
    if lr.empty:
        lr = pd.DataFrame({"Note": ["No saved pregame predictions have been played yet. This fills in from the next update on."]})
    rk = pd.DataFrame({
        "Gender": T.gender.map(GLAB), "Class": T.bracket, "Résumé Rank": T.resume_rank_class, "Team": T.team,
        "Record": T.record, "Region": T.region, "WBHF Résumé": T.resume_score, "H2H": T.h2h_note,
        "Power": T.power, "Power ± (80%)": T.power_80, "Power Class Rank": T.power_rank_class, "Power Overall Rank": T.power_rank,
        "Colley": T.colley, "Colley Class Rank": T.colley_rank_class, "WAPT": T.wapt,
        "Playoff Team Match": T.p_match, "Elite Team Match": T.p_match_elite,
        "Schedule Rank": T.sched_rank_class, "Schedule Strength": T.sos, "Best Win": T.best_win, "Losses To": T.losses_to,
        "Offense": T.off_rating, "Defense": T.def_rating, "PPG": T.ppg, "Opp PPG": T.papg,
        "GHSA PSR": T.psr, "GHSA PSR Class Rank": T.psr_rank_class, "Rating vs Résumé": T.rating_vs_resume,
        "Trend": T.trend, "Trend (pts)": T.trend_pts})
    rk = rk[T.rated.to_numpy()]
    for c in ("Résumé Rank", "Region", "Power Class Rank", "Power Overall Rank", "Colley Class Rank", "Schedule Rank",
              "GHSA PSR Class Rank", "Rating vs Résumé"):
        rk[c] = pd.to_numeric(rk[c], errors="coerce").astype("Int64")
    rk["_c"] = rk.Class.map({c: i for i, c in enumerate(C.CLASS_ORDER)})
    rk = rk.sort_values(["Gender", "_c", "Résumé Rank"]).drop(columns="_c")
    O = pd.concat([R[g]["odds"] for g in "MF"]).reset_index()
    od = pd.DataFrame({"Gender": O.gender.map(GLAB), "Class": O.bracket, "Team": O.team,
                       "PSR Now": O.psr_now, "Projected PSR": O.proj_psr,
                       "Projected PSR Rank": O.proj_rank_med.round().astype("Int64"),
                       "Likely Range (80%)": [f"{int(a)}{S.DASH}{int(b)}" for a, b in zip(O.proj_rank_lo, O.proj_rank_hi)],
                       "Top 32 (in field)": O.p_top32, "Top 16 (host Rd 1)": O.p_top16, "Top 8": O.p_top8, "No. 1": O.p_no1,
                       "Games Left": O.games_left})
    od["Record"] = [Ti.at[(g, t), "record"] if (g, t) in Ti.index else "" for g, t in zip(O.gender, O.team)]
    od = od[[(g, t) in Ti.index and bool(Ti.at[(g, t), "rated"]) for g, t in zip(O.gender, O.team)]]
    od["_m"] = ~od.Team.isin(C.MY_TEAMS); od["_c"] = od.Class.map({c: i for i, c in enumerate(C.CLASS_ORDER)})
    od = od.sort_values(["_m", "Gender", "_c", "Projected PSR Rank"]).drop(columns=["_m", "_c"])
    fa = (ROOT / "data/raw/fetched_at.txt").read_text().strip() if (ROOT / "data/raw/fetched_at.txt").exists() else "?"
    bt = pd.read_csv(OUT / "backtest_summary.csv") if (OUT / "backtest_summary.csv").exists() else None
    btl = ""
    if bt is not None:
        b0 = bt[bt.variant == "base"].set_index("gender")
        btl = (f" Backtest on 2025-26 (walk-forward, settings tuned on the other gender): boys {b0.at['M', 'acc']:.1%} of winners, "
               f"log-loss {b0.at['M', 'logloss']:.3f}; girls {b0.at['F', 'acc']:.1%}, log-loss {b0.at['F', 'logloss']:.3f}.")
    notes = [
        ("Workbook", f"GHSA basketball ratings and predictions, built {datetime.datetime.now():%a %b %d %Y %I:%M %p}. "
                     f"GHSA data fetched {fa} UTC. Season {cur}."),
        ("Games This Week", f"GHSA-vs-GHSA games in the next 7 days ({len(games)}). Away team first. Highlighted rows involve our teams."),
        ("WBHF Résumé", "Our résumé ranking: 70% Wins Above Playoff Team + 30% Colley, standardized within the class, then the head-to-head rule "
                        "(winner moves directly above a team it beat when it has no more losses, the scores are within 0.40 SD and the move is "
                        "6 spots or fewer; never above a team that beat it; split series and 3-team cycles move nobody)."),
        ("Power", "How good a team is, in points vs an average GHSA team on a neutral floor, regardless of record. Bayesian: last season's "
                  "rating is the starting point and this season's margins take over as games come in. ± (80%) = range the true rating is "
                  "80% likely to be in."),
        ("Win Prob / Spread", f"From the power ratings plus home court ({R['M']['B'].h:+.1f} boys, {R['F']['B'].h:+.1f} girls) with game-to-game "
                              f"noise of {R['M']['B'].sigma:.1f} / {R['F']['B'].sigma:.1f} points." + btl),
        ("Predicted Score", "Margin from the power ratings; total from the offense/defense model shrunk 26% toward the league-average total. "
                            "Typical miss is about 8 points per team."),
        ("Colley", "Wins and losses only, solved statewide over every GHSA-vs-GHSA game. No margins, no prior."),
        ("WAPT", "Wins Above Playoff Team: GHSA wins minus the wins the last team into the bracket (32nd-best power) would expect "
                 "against the same schedule and sites."),
        ("Playoff/Elite Team Match", "Chance a playoff-caliber team (32nd) / an elite team (the class's No. 4) would win at least as many games "
                                     "against this schedule."),
        ("Offense / Defense", "Points scored above / kept off the board vs what an average GHSA team would, adjusted for opponents. Raw PPG beside it."),
        ("Trend", "Last 4 games' opponent-adjusted performance minus the power rating. Fire >= +8, Up >= +4, Down <= -4, Ice <= -8. "
                  "Descriptive only: it did not improve predictions in testing."),
        ("GHSA PSR", "GHSA's official Post Season Ranking as published (0.35 WP + 0.35 OWP + 0.30 OOWP). Shown for comparison only."),
        ("Projected PSR", f"{C.PSR_SIMS:,} simulations of the rest of the regular season with GHSA's formula recomputed each time."),
        ("Score overrides", "data/manual/score_overrides.csv fills scores GHSA hasn't posted; ignored once GHSA posts the game."),
        ("Data quality", "output/data_quality_report.txt lists missing scores, mismatches and unmatched names."),
        ("Not betting advice", "Projections, not betting advice."),
    ]
    xl = OUT / "GHSA_Basketball_Update.xlsx"
    WB.build(xl, games, lr, rk, od, notes, C.MY_TEAMS)
    shutil.copy(xl, ARCH / f"GHSA_Basketball_Update_{asof.isoformat()}.xlsx")
    print(f"  {xl.name}: {len(games)} games this week, {len(rk)} ranked teams")

    # ------------------------------------------------ dashboard data
    step("in-game model parameters")
    import inplay
    inplay.main([])
    step("dashboard files")
    import dashboard_export
    dashboard_export.write(R, T, P, LC, O, asof)
    step("site")
    import subprocess
    subprocess.run([sys.executable, str(ROOT / "site_src/build_site.py")], check=False)
    subprocess.run([sys.executable, str(ROOT / "site_src/build_site.py"), "--single",
                    str(OUT / "GHSA_Basketball_Dashboard.html")], check=False)
    print("\nDone. Open output/GHSA_Basketball_Update.xlsx (workbook) or output/GHSA_Basketball_Dashboard.html (dashboard).")
    print("To publish the public site: ./publish.sh")


if __name__ == "__main__":
    main(sys.argv[1:])
