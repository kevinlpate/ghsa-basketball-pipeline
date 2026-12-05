"""In-game win probability for GHSA basketball (the dashboard's Live tab). Basketball model, not football's drives.

Model (probit, the structure of Kevin's college model in ~/College Basketball/Bayesian ELO/v2_2027/win_prob):
    P(home wins) = Phi(z),  z = (lead + b_pre * pre * f + b_pos * poss + b0) / (sigma * sqrt(f + f0))
    f    = share of regulation left (seconds left / 1920 for 4 x 8-minute quarters; in overtime, OT seconds left / 1920)
    pre  = pregame expected home margin from the power ratings (home court included)
    poss = +1 home ball, -1 away ball, 0 unknown
In the last 2:00 of regulation or an overtime, the end-game formula (z_late) is phased in from 2:00 to 1:00 left;
a tie at 0:00 is priced as the start of a 4-minute overtime. Tails get the college model's isotonic tail calibration.

Where the numbers come from
  * Shape (b_pre, b_pos, f0, the end-game layer, tail calibration): fit on 2019-24 NCAA play-by-play and tested on
    2024-25 and 2025-26 held out (log-loss 0.377 vs ESPN 0.400) - see data/manual/cbb_wp_params.json.
  * Scale: sigma is set so that at tip-off (f = 1, tied) z equals the GHSA pregame z exactly - i.e. the in-game model
    starts from the backtested, calibrated pregame probability. The college sigma is replaced by the GHSA game sd;
    the end-game sigma is scaled by the same ratio.
  * Time: the random-walk part scales with the share of the game left, so 40 -> 32 minutes is a change of units.
    The uncertainty floor (f0) and end-game fade constants are in SECONDS (a few possessions), so they are converted
    to keep the same number of seconds.
  * b0 = 0: our pregame margin already includes home court.
NOT validated on Georgia high school play-by-play (none is published). The booth's logged games (Live tab ->
Download log, saved to data/manual/booth_logs/) are scored by `python3 src/inplay.py --score-logs`.
"""
import sys, json, pathlib, glob
import numpy as np, pandas as pd
from scipy.stats import norm

ROOT = pathlib.Path(__file__).resolve().parents[1]
REG = 1920.0    # 4 x 8:00
OT = 240.0      # 4:00 overtime
CBB = 2400.0


def build(sigma_game):
    base = json.loads((ROOT / "data/manual/cbb_wp_params.json").read_text())
    late = base["late"]
    # z at tip, tied, unknown ball: b_pre*pre / (s*sqrt(1+f0)) must equal pre/sigma_game
    f0 = abs(base["f0"]) * CBB / REG
    s = sigma_game * base["b_pre"] / np.sqrt(1 + f0)
    ratio = s / base["sigma"]
    return dict(sigma=s, b_pre=base["b_pre"], b_pos=base["b_pos"], b0=0.0, f0=f0,
                late=dict(sigma=late["sigma"] * ratio, b_pre=late["b_pre"], b_pos=late["b_pos"], b0=0.0,
                          f0=abs(late["f0"]) * CBB / REG, cg=abs(late["cg"]), ch=abs(late["ch"]),
                          fit_max_s=late["fit_max_s"], blend_from_s=late["blend_from_s"]),
                tail=base["tail"], sigma_game=sigma_game, reg_seconds=REG, ot_seconds=OT)


def _z(P, lead, pre, f, poss):
    return (lead + P["b_pre"] * pre * f + P["b_pos"] * poss + P["b0"]) / (P["sigma"] * np.sqrt(f + P["f0"]))


def _zl(L, lead, pre, f, poss):
    t = f * REG
    g = (t + 1) / (t + 1 + L["cg"]); h = (t + 1) / (t + 1 + L["ch"])
    return (lead + L["b_pre"] * pre * f + (L["b_pos"] * poss + L["b0"]) * h) / (L["sigma"] * np.sqrt(f + L["f0"] * g))


def _tail(P, p):
    s = np.minimum(p, 1 - p); c = np.interp(s, P["tail"]["knots_s"], P["tail"]["knots_c"])
    return np.where(p < 0.5, c, 1 - c)


def wp(P, lead, pre, secs_left, poss, ot=False):
    """Home win probability. secs_left = seconds left in regulation (or in the overtime period if ot)."""
    lead, pre, secs_left, poss = (np.asarray(v, float) for v in (lead, pre, secs_left, poss))
    f = secs_left / REG
    p = _tail(P, norm.cdf(_z(P, lead, pre, f, poss)))
    L = P["late"]; t = np.rint(secs_left)
    pl = _tail(P, norm.cdf(_zl(L, lead, pre, f, poss)))
    w = np.clip((L["fit_max_s"] - t) / (L["fit_max_s"] - L["blend_from_s"]), 0, 1)
    p = np.where(t <= L["fit_max_s"], w * pl + (1 - w) * p, p)
    tie0 = (t == 0) & (lead == 0)
    pot = _tail(P, norm.cdf(_z(P, 0 * lead, pre, np.full_like(f, OT / REG), 0 * poss)))
    p = np.where(tie0, pot, p)
    p = np.where((t == 0) & (lead > 0), 1.0, np.where((t == 0) & (lead < 0), 0.0, p))
    return p


def main(argv):
    OUT = ROOT / "output"
    sd = pd.read_csv(OUT / "predictions_latest.csv")
    res = {}
    for g in "MF":
        d = sd[sd.gender == g]
        sg = float(np.median(d.pred_sd)) if len(d) else 12.0
        res[g] = build(sg)
    js = {g: dict(sigma=r["sigma"], b_pre=r["b_pre"], b_pos=r["b_pos"], b0=r["b0"], f0=r["f0"], late=r["late"],
                  sigma_game=r["sigma_game"], tail_s=r["tail"]["knots_s"], tail_c=r["tail"]["knots_c"],
                  poss_value=r["b_pos"]) for g, r in res.items()}
    (OUT / "inplay_params.json").write_text(json.dumps(js, indent=1))
    # sanity table + consistency check (tip-off must reproduce the pregame probability)
    rows = []
    for g, P in res.items():
        for pre in (0.0, 5.0, 12.0):
            p_pre = norm.cdf(pre / P["sigma_game"])
            p_tip = float(wp(P, 0, pre, REG, 0))
            rows.append(dict(gender=g, state=f"tip-off, pregame home by {pre:g}", pregame=round(p_pre, 3), in_game=round(p_tip, 3)))
        for lead, secs, poss, lab in ((5, 960, 0, "home +5 at half"), (10, 480, 0, "home +10, 8:00 left"),
                                      (3, 60, 1, "home +3, 1:00 left, home ball"), (3, 60, -1, "home +3, 1:00 left, away ball"),
                                      (-2, 10, 1, "home -2, 0:10 left, home ball"), (0, 0, 0, "tied at the horn (to OT)")):
            rows.append(dict(gender=g, state=lab + " (even teams)", pregame=None, in_game=round(float(wp(P, lead, 0, secs, poss)), 3)))
    T = pd.DataFrame(rows); T.to_csv(OUT / "inplay_sanity.csv", index=False); print(T.to_string(index=False))
    if "--score-logs" in argv:
        score_logs(res)


def score_logs(res):
    """Booth logs: data/manual/booth_logs/*.csv (Live tab -> Download log). Columns: gender, home, away, secs_left, ot,
    home_score, away_score, poss, pregame_margin, home_won (fill in after the game)."""
    fs = glob.glob(str(ROOT / "data/manual/booth_logs/*.csv"))
    if not fs:
        print("no booth logs yet"); return
    D = pd.concat(pd.read_csv(f) for f in fs).dropna(subset=["home_won"])
    p = np.concatenate([wp(res[g], d.home_score - d.away_score, d.pregame_margin, d.secs_left, d.poss)
                        for g, d in D.groupby("gender")])
    y = np.concatenate([d.home_won.to_numpy(float) for _, d in D.groupby("gender")])
    p = np.clip(p, 1e-6, 1 - 1e-6)
    print(f"booth logs: {len(fs)} games, {len(D)} moments, log-loss {-(y*np.log(p)+(1-y)*np.log(1-p)).mean():.3f}, "
          f"Brier {np.mean((p-y)**2):.3f}")


if __name__ == "__main__":
    main(sys.argv[1:])
