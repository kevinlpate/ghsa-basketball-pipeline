"""Everything for one gender's current season: ratings table, predictions, résumé, projected PSR.
Called by run_update.py; returns DataFrames (no file writing here except the hyperparameter cache)."""
import json, datetime
import numpy as np, pandas as pd
from scipy.stats import norm
import model as M, config as C

OUT = M.ROOT / "output"
DASH = "–"   # en dash: Excel won't turn "5–2" into a date


def rec_str(w, l):
    return f"{int(w)}{DASH}{int(l)}"


# ------------------------------------------------------------------ prior + hyperparameters (cached per season)
def final_rating(G, season, cache):
    """Final posterior mean of a finished season (state playoffs included). Its prior is the season before it."""
    if season in cache["final"]:
        return cache["final"][season]
    seasons = sorted(G.season.unique())
    i = seasons.index(season)
    prev = final_rating(G, seasons[i - 1], cache) if i > 0 else None
    hp = hyper(G, season, cache, prev)
    d = G[G.season == season]; teams = sorted(set(d[d.rated].team1) | set(d[d.rated].team2))
    Bf = M.BayesRating(d, teams, prev, hp, cap=C.MOV_CAP)
    cache["final"][season] = Bf.mean
    cache.setdefault("h", {})[season] = Bf.h
    return Bf.mean


def hyper(G, season, cache, prev):
    key = f"{cache['gender']}|{season}"
    hpj = cache["hp_json"]
    if key not in hpj:
        d = G[G.season == season]; teams = sorted(set(d[d.rated].team1) | set(d[d.rated].team2))
        hpj[key] = M.fit_hyper(d, teams, prev, C.MOV_CAP)
        hpj[key]["fitted_on"] = f"{season} ({'with' if prev is not None else 'no'} prior)"
    return hpj[key]


# ------------------------------------------------------------------ résumé pieces
def series_winners(played):
    """Season-series results: beat[a] = teams a has a winning series against (2-1, 1-0, 2-0...). Splits count for
    nobody. Every GHSA meeting counts (regular season, region tournament, state)."""
    d = played[played.team2_ghsa & ~played.placeholder & played.winner.notna()]
    cnt = {}
    for x in d.itertuples():
        l = x.team2 if x.winner == x.team1 else x.team1
        cnt[(x.winner, l)] = cnt.get((x.winner, l), 0) + 1
    beat = {}
    for (w, l), n in cnt.items():
        if n > cnt.get((l, w), 0):
            beat.setdefault(w, set()).add(l)
    return beat, cnt


def h2h_order(order, base, losses, beat):
    """WBHF head-to-head rule. Winner moves directly above the team it beat when: it has no more losses, the two
    base scores are within H2H_BAND_SD, and the move is <= H2H_MAX_JUMP spots; never above a team that beat it;
    3-team cycles (A>B>C>A) move nobody (split series are already 'no winner')."""
    order = list(order); teamset = set(order)
    W = {t: beat.get(t, set()) & teamset for t in order}
    cyc = set()
    for a in order:
        for c in W[a]:
            for e in W[c]:
                if a in W[e]:
                    cyc |= {(a, c), (c, e), (e, a)}
    notes = {}
    for _ in range(60):
        moved = False
        for w in list(order):
            for l in sorted(W[w], key=order.index):
                pos = {t: i for i, t in enumerate(order)}
                if (w, l) in cyc or pos[w] < pos[l]:
                    continue
                if losses[w] > losses[l] or base[l] - base[w] > C.H2H_BAND_SD or pos[w] - pos[l] > C.H2H_MAX_JUMP:
                    continue
                if any(w in W[t] for t in order[pos[l]:pos[w]]):
                    continue
                order.remove(w); order.insert(pos[l], w); moved = True
                notes[w] = f"beat {l} head-to-head"
        if not moved:
            break
    return order, notes


def at_least(ps, k):
    dist = np.zeros(len(ps) + 1); dist[0] = 1.0
    for q in ps:
        dist[1:] = dist[1:] * (1 - q) + dist[:-1] * q; dist[0] *= (1 - q)
    return float(dist[int(np.ceil(k - 1e-9)):].sum())


# ------------------------------------------------------------------ main
def run(gender, hp_json, asof):
    G = M.load(gender)
    seasons = sorted(G.season.unique()); cur = seasons[-1]; prev_s = seasons[-2]
    cache = {"final": {}, "hp_json": hp_json, "gender": gender}
    prior = final_rating(G, prev_s, cache)
    HP = hyper(G, prev_s, cache, final_rating(G, seasons[-3], cache) if len(seasons) > 2 else None)
    gs = G[G.season == cur].copy()
    played = gs[gs.played]
    TT = M.teams_for(gender, cur)
    teams = sorted(set(TT.index) | set(played[played.rated].team1) | set(played[played.rated].team2))
    hp = dict(HP); hp["tau"] *= C.TAU_MULT
    if C.HFA_PRIOR_SD:      # home court starts from last season's estimate
        hp["h_mu"], hp["h_sd"] = cache["h"][prev_s], C.HFA_PRIOR_SD
    if not C.HOME_COURT:
        hp["h_mu"], hp["h_sd"] = 0.0, 1e-4
    B = M.BayesRating(played, teams, prior, hp, cap=C.MOV_CAP)

    # ---------------- team table
    T = pd.DataFrame(index=pd.Index(teams, name="team"))
    T["gender"] = gender
    T["cls"] = TT.cls.reindex(teams); T["region"] = TT.region.reindex(teams)
    T["private"] = TT.private.reindex(teams).fillna(False).astype(bool)
    T["bracket"] = TT.bracket.reindex(teams).fillna(T.cls)
    # records: every game GHSA lists (non-GHSA and tournament games included), forfeits by winner
    long = pd.concat([pd.DataFrame({"team": played.team1, "w": played.winner == played.team1}),
                      pd.DataFrame({"team": played.team2[played.team2_ghsa], "w": (played.winner == played.team2)[played.team2_ghsa]})])
    T["wins"] = long[long.w].groupby("team").size().reindex(teams).fillna(0).astype(int)
    T["losses"] = long[~long.w].groupby("team").size().reindex(teams).fillna(0).astype(int)
    T["record"] = [rec_str(w, l) for w, l in zip(T.wins, T.losses)]
    gh = played[played.team2_ghsa & ~played.placeholder]
    lg = pd.concat([pd.DataFrame({"team": gh.team1, "w": gh.winner == gh.team1}),
                    pd.DataFrame({"team": gh.team2, "w": gh.winner == gh.team2})])
    T["ghsa_wins"] = lg[lg.w].groupby("team").size().reindex(teams).fillna(0).astype(int)
    T["ghsa_losses"] = lg[~lg.w].groupby("team").size().reindex(teams).fillna(0).astype(int)
    T["games"] = T.wins + T.losses
    # power
    T["power"] = B.mean - B.mean.mean()
    T["power_sd"] = B.sd
    T["power_80"] = 1.2816 * B.sd
    T["power_prior"] = (prior.reindex(teams) * hp["rho"] - B.mean.mean())
    # colley
    col = M.colley(played)
    T["colley"] = col.reindex(teams)
    # PSR official + replica
    O = pd.read_csv(M.CLEAN / "psr_official.csv")
    O = O[(O.gender == gender) & (O.season == cur)].drop_duplicates("team").set_index("team")
    T["psr"] = O.psr.reindex(teams)
    rep = M.PSR(gs, teams).compute()
    T["psr_mine"] = rep.psr
    # offense / defense
    prev_g = G[G.season == prev_s]
    prior_od = M.offdef(prev_g, sorted(set(prev_g[prev_g.rated].team1) | set(prev_g[prev_g.rated].team2)))[0]
    od, mu_pts, h_pts = M.offdef(played, teams, prior=prior_od)
    T["off_rating"] = od["off"]; T["def_rating"] = od["def"]
    sc = played[~played.forfeit & played.pts1.notna() & ~played.placeholder]
    lp = pd.concat([pd.DataFrame({"team": sc.team1, "pf": sc.pts1, "pa": sc.pts2}),
                    pd.DataFrame({"team": sc.team2[sc.team2_ghsa], "pf": sc.pts2[sc.team2_ghsa], "pa": sc.pts1[sc.team2_ghsa]})])
    T["ppg"] = lp.groupby("team").pf.mean().reindex(teams)
    T["papg"] = lp.groupby("team").pa.mean().reindex(teams)
    # trend (descriptive)
    import backtest as BT
    d = played[played.rated]
    a = pd.DataFrame({"team": d.team1, "date": d.date, "gs": d.margin + d.team2.map(B.mean) - B.h * d.home1})
    b = pd.DataFrame({"team": d.team2, "date": d.date, "gs": -d.margin + d.team1.map(B.mean) + B.h * d.home1})
    Lg = pd.concat([a, b]).sort_values("date")
    lastn = Lg.groupby("team").tail(C.TREND_N).groupby("team").gs.mean()
    cnt = Lg.groupby("team").size()
    T["lastn"] = (lastn - B.mean.mean()).reindex(teams)
    T["trend_pts"] = (lastn - B.mean.reindex(lastn.index)).where(cnt.reindex(lastn.index) >= C.TREND_N).reindex(teams)
    hi, lo = C.TREND_CUTS
    T["trend"] = np.select([T.trend_pts >= hi, T.trend_pts >= lo, T.trend_pts <= -hi, T.trend_pts <= -lo,
                            T.trend_pts.notna()], ["Fire", "Up", "Ice", "Down", "Steady"], "")

    # ---------------- ranks
    act = T.games > 0                                         # résumé measures need games
    known = act | prior.reindex(teams).notna()                # power/off/def: games or last season's rating
    T["rated"] = known
    for col_, lab, m in (("power", "power", known), ("colley", "colley", act), ("psr", "psr", act),
                         ("off_rating", "off", known), ("def_rating", "def", known)):
        T[f"{lab}_rank"] = T[col_].where(m).rank(ascending=False, method="min")
        T[f"{lab}_rank_class"] = T[col_].where(m).groupby(T.bracket).rank(ascending=False, method="min")

    # ---------------- WAPT + résumé (current ratings, retrospective; GHSA games, no forfeits)
    sig, hfa = B.sigma, B.h
    pw = T.power
    bub = {br: dd.power[known].sort_values(ascending=False).iloc[min(known[dd.index].sum(), C.BRACKET_SIZE) - 1]
           if known[dd.index].sum() else np.nan for br, dd in T.groupby("bracket")}
    eli = {br: dd.power[known].sort_values(ascending=False).iloc[min(known[dd.index].sum(), C.ELITE_RANK) - 1]
           if known[dd.index].sum() else np.nan for br, dd in T.groupby("bracket")}
    T["bubble_power"] = T.bracket.map(bub); T["elite_power"] = T.bracket.map(eli)
    gr = played[played.rated]
    rows = []
    for x in gr.itertuples():
        for me, op, s_ in ((x.team1, x.team2, x.home1), (x.team2, x.team1, -x.home1)):
            rows.append((me, op, s_, float(x.winner == me)))
    WA = pd.DataFrame(rows, columns=["team", "opp", "site", "w"])
    WA["pb"] = norm.cdf((WA.team.map(T.bubble_power) - WA.opp.map(pw) + hfa * WA.site) / sig)
    WA["pe"] = norm.cdf((WA.team.map(T.elite_power) - WA.opp.map(pw) + hfa * WA.site) / sig)
    agg = WA.groupby("team").agg(rw=("w", "sum"), bw=("pb", "sum"), sl=("pb", lambda p: (1 - p).sum()),
                                 sos=("opp", lambda o: pw.reindex(o).mean()))
    T["wapt"] = (agg.rw - agg.bw).reindex(teams)
    T["bubble_wins"] = agg.bw.reindex(teams)
    T["sos"] = agg.sos.reindex(teams)
    T["sched_losses"] = agg.sl.reindex(teams)
    pm, pe_, bw_, ls_ = {}, {}, {}, {}
    rk = lambda o: f"{o} ({T.at[o, 'bracket']} No. {int(T.at[o, 'power_rank_class'])})" if o in T.index and pd.notna(T.at[o, 'power_rank_class']) else o
    for t, dd in WA.groupby("team"):
        pm[t] = at_least(dd.pb.to_numpy(), dd.w.sum()); pe_[t] = at_least(dd.pe.to_numpy(), dd.w.sum())
        wl = dd[dd.w == 1].opp; ll_ = dd[dd.w == 0].opp
        bw_[t] = rk(max(wl, key=lambda o: pw.get(o, -99))) if len(wl) else ""
        ls_[t] = ", ".join(rk(o) for o in sorted(ll_, key=lambda o: -pw.get(o, -99)))
    T["p_match"] = pd.Series(pm).reindex(teams); T["p_match_elite"] = pd.Series(pe_).reindex(teams)
    T["best_win"] = pd.Series(bw_).reindex(teams).fillna(""); T["losses_to"] = pd.Series(ls_).reindex(teams).fillna("")
    beat, series = series_winners(played)
    T["resume_score"] = np.nan; T["resume_rank_class"] = np.nan; T["resume_base_rank"] = np.nan; T["h2h_note"] = ""
    for br, dd in T[act].groupby("bracket"):
        if len(dd) < 3:
            continue
        z = lambda c: (dd[c] - dd[c].mean()) / dd[c].std()
        base = C.RESUME_WAPT_WEIGHT * z("wapt").fillna(z("wapt").min()) + (1 - C.RESUME_WAPT_WEIGHT) * z("colley").fillna(0)
        base = base / base.std()
        T.loc[dd.index, "resume_score"] = base
        o0 = list(base.sort_values(ascending=False).index)
        order, notes = h2h_order(o0, base.to_dict(), (dd.losses).to_dict(), beat)
        for i, t in enumerate(order):
            T.at[t, "resume_rank_class"] = i + 1; T.at[t, "resume_base_rank"] = o0.index(t) + 1
            if t in notes:
                T.at[t, "h2h_note"] = notes[t]
    T["resume_rank"] = T.resume_score.where(act).rank(ascending=False, method="min")
    T["wapt_rank_class"] = T.wapt.where(act).groupby(T.bracket).rank(ascending=False, method="min")
    T["sched_rank_class"] = T.sched_losses.where(act).groupby(T.bracket).rank(ascending=False, method="min")
    T["sos_rank_class"] = T.sos.where(act).groupby(T.bracket).rank(ascending=False, method="min")
    T["rating_vs_resume"] = T.power_rank_class - T.resume_rank_class

    # ---------------- predictions: every GHSA-vs-GHSA game not yet played
    up = gs[~gs.played & gs.team2_ghsa & ~gs.placeholder & (gs.status != "cancelled") &
            gs.team1.isin(teams) & gs.team2.isin(teams)].copy()
    done = set(zip(played.date, played.team1, played.team2)) | set(zip(played.date, played.team2, played.team1))
    up = up[[k not in done for k in zip(up.date, up.team1, up.team2)]]      # duplicate listing of a game already played
    up["status"] = np.where(up.date.dt.date < asof, "awaiting score", "upcoming")
    m, sd, p = B.predict(up.team1, up.team2, up.home1)
    up["pred_margin"] = m; up["pred_sd"] = sd; up["p_team1"] = p
    o1, d1 = up.team1.map(od["off"]).fillna(0), up.team1.map(od["def"]).fillna(0)
    o2, d2 = up.team2.map(od["off"]).fillna(0), up.team2.map(od["def"]).fillna(0)
    league = float((played[played.rated].pts1 + played[played.rated].pts2).mean()) if played.rated.sum() > 50 else 2 * mu_pts
    model_tot = (2 * mu_pts + o1 - d2 + o2 - d1).to_numpy()
    tot = league + C.SCORE_TOTAL_SHRINK * (model_tot - league)
    tot = np.maximum(tot, np.abs(m) + 20)
    s1 = np.round((tot + m) / 2); s2 = np.round((tot - m) / 2)
    fav1 = p >= .5
    s1 = np.where(fav1 & (s1 <= s2), s2 + 1, s1); s2 = np.where(~fav1 & (s2 <= s1), s1 + 1, s2)
    up["pred_pts1"] = s1.astype(int); up["pred_pts2"] = s2.astype(int)
    up["favorite"] = np.where(fav1, up.team1, up.team2); up["p_favorite"] = np.maximum(p, 1 - p)
    up["spread"] = np.abs(m)
    up["made_on"] = asof.isoformat(); up["gender"] = gender

    # ---------------- walk-forward pregame probabilities for games already played (Teams-tab schedule)
    pre = {}
    for k in sorted(played.blk.unique()):
        te = played[(played.blk == k) & played.team2_ghsa & ~played.placeholder & played.team1.isin(teams) & played.team2.isin(teams)]
        if not len(te):
            continue
        Bk = M.BayesRating(played[played.blk < k], teams, prior, hp, cap=C.MOV_CAP)
        mk, _, pk = Bk.predict(te.team1, te.team2, te.home1)
        for idx, a_, b_ in zip(te.index, pk, mk):
            pre[idx] = (a_, b_)

    # ---------------- projected PSR: simulate the rest of the regular season from the posterior
    odds = project_psr(gs, teams, T, B, gender)
    return dict(T=T, up=up, played=played, pre=pre, B=B, hp=hp, od=od, mu_pts=mu_pts, h_pts=h_pts, league=league,
                odds=odds, cur=cur, gs=gs, series=series)


def project_psr(gs, teams, T, B, gender, n=None, seed=7):
    """Draw every team's true rating from the posterior once per simulation, play out every remaining scheduled
    game (GHSA-vs-GHSA: rating difference + home court + game noise; vs non-GHSA: the team's rating vs an average
    GHSA team), recompute GHSA's PSR exactly, rank within each bracket. Region-tournament and 'TBD' tournament
    slots are not simulated (opponents unknown), so this is the PSR picture through the regular season."""
    n = n or C.PSR_SIMS
    rng = np.random.default_rng(seed)
    P = M.PSR(gs, teams)
    ix = P.ix
    rem = gs[~gs.played & ~gs.placeholder & (gs.status != "cancelled")]
    rg = rem[rem.team2_ghsa & rem.team1.isin(teams) & rem.team2.isin(teams)]
    rn = rem[~rem.team2_ghsa & rem.team1.isin(teams)]
    a = rg.team1.map(ix).to_numpy(); b = rg.team2.map(ix).to_numpy(); h = rg.home1.to_numpy(float)
    an = rn.team1.map(ix).to_numpy()
    R = B.draw(n, rng)                                  # n x teams, in B.teams order (== teams)
    R = R - R.mean(1, keepdims=True)
    sig = B.sigma
    br = T.bracket.reindex(teams).to_numpy()
    groups = {k: np.where(br == k)[0] for k in pd.unique(br)}
    ranks = np.zeros((n, len(teams))); psrs = np.zeros((n, len(teams)))
    N0, W0, ngw0, ngg0 = P.N.copy(), P.W.copy(), P.ng_wins.copy(), P.ng_games.copy()
    for s in range(n):
        r = R[s]
        win1 = (r[a] - r[b] + B.h * h + sig * rng.standard_normal(len(a))) > 0
        N = N0.copy(); W = W0.copy()
        np.add.at(N, (a, b), 1); np.add.at(N, (b, a), 1)
        np.add.at(W, (a[win1], b[win1]), 1); np.add.at(W, (b[~win1], a[~win1]), 1)
        wn = (r[an] + sig * rng.standard_normal(len(an))) > 0
        P.ng_games = ngg0 + np.bincount(an, minlength=len(teams))
        P.ng_wins = ngw0 + np.bincount(an[wn], minlength=len(teams))
        res = P.compute(N, W)
        v = res.psr.to_numpy(); psrs[s] = v
        for k, idx in groups.items():
            order = np.argsort(-np.nan_to_num(v[idx], nan=-1))
            rr = np.empty(len(idx)); rr[order] = np.arange(1, len(idx) + 1)
            ranks[s, idx] = rr
    P.ng_games, P.ng_wins = ngg0, ngw0
    out = pd.DataFrame(index=pd.Index(teams, name="team"))
    out["gender"] = gender
    out["bracket"] = br
    out["psr_now"] = T.psr_mine.reindex(teams).to_numpy()
    out["proj_psr"] = np.median(psrs, 0)
    out["proj_rank_med"] = np.median(ranks, 0)
    out["proj_rank_lo"] = np.percentile(ranks, 10, 0)
    out["proj_rank_hi"] = np.percentile(ranks, 90, 0)
    out["p_top32"] = (ranks <= 32).mean(0)
    out["p_top16"] = (ranks <= 16).mean(0)
    out["p_top8"] = (ranks <= 8).mean(0)
    out["p_no1"] = (ranks <= 1).mean(0)
    out["games_left"] = (np.bincount(a, minlength=len(teams)) + np.bincount(b, minlength=len(teams)) +
                         np.bincount(an, minlength=len(teams)))
    return out
