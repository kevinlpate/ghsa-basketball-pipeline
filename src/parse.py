"""Raw GHSA pages -> clean game data + data-quality report. Boys and girls in one table (gender = M/F).

Inputs (data/raw/<G>/<season>/): scores.html, schedule.html, explain/*.html, brackets.csv, psr_export.csv
Outputs (data/clean/):
  games.csv        one row per game: gender, season, date, team1, team2, pts1, pts2, winner, home, neutral,
                   team2_ghsa, forfeit, status, source, stage (regular / state), round
  teams.csv        gender, season, team, cls, region, private, bracket
  psr_official.csv GHSA's published PSR, current season (gender, team, cls, record, wp, owp, oowp, psr, private)
output/data_quality_report.txt  everything that didn't reconcile

Site (home/away/neutral) resolution, best source first:
  1. Explain pages: each game line is tagged "At X" (away), "X (Neutral)", or plain (home). Both teams' lines are
     checked against each other.
  2. Schedule page "At X": if one side says home and the other away, that's the site; both "home" or both "away"
     is a tournament at a third site -> neutral.
  3. Score page only (no site info anywhere): neutral, and flagged.
State playoff games come from the bracket export (they are not on the score pages). Bracket names are abbreviated
("Banks Co", "E Laurens") and are matched to GHSA names (data/manual/name_aliases.csv for anything the matcher misses).
Playoff site: rounds 1-4 are hosted by the higher seed and seeds are not in the export, so past playoff games are
treated as neutral (a ~1.5-point HFA error on ~3% of games).
"""
import re, io, csv, json, html, pathlib, datetime, difflib
from collections import defaultdict
import pandas as pd

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"; CLEAN.mkdir(parents=True, exist_ok=True)
MAN = ROOT / "data" / "manual"; MAN.mkdir(parents=True, exist_ok=True)
OUT = ROOT / "output"; OUT.mkdir(exist_ok=True)

CLASS_MAP = {"AAAAAAA": "7A", "AAAAAA": "6A", "AAAAA": "5A", "AAAA": "4A", "AAA": "3A", "AA": "2A", "A": "A",
             "A Division I": "A-DI", "A Division II": "A-DII", "Private": "Private"}
PLACEHOLDER = re.compile(r"\b(TBD|tourn(ament|ey)|invitational opponent|classic|showcase|shootout|opponent)\b", re.I)


def txt(x):
    return html.unescape(re.sub(r"<[^>]+>", "", x)).replace("\xa0", " ").strip()


def blocks(page):
    """Score / schedule pages -> (region label, team, [cells])."""
    parts = re.split(r'<tr><td colspan="5" align="center"><strong>([^<]+)</strong></td></tr>', page)
    for k in range(1, len(parts), 2):
        region, body = parts[k].strip(), parts[k + 1]
        for tb in re.split(r'<tr class="schedule-head"><td colspan="5"><strong>', body)[1:]:
            team = txt(tb.split("</strong>")[0])
            tb = tb.split("</table>")[0]
            rows = [[txt(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
                    for tr in re.findall(r'<tr class="schedule-detail[^>]*>(.*?)</tr>', tb, flags=re.S)]
            yield region, team, rows


def explain_blocks(page):
    """Explain page -> (team, [(date, opponent text, 'x - y', W/L)])."""
    for tb in re.split(r'<tr class="schedule-head"><td colspan="5"><strong>', page)[1:]:
        team = txt(tb.split("<span")[0])
        tb = tb.split("</table>")[0]
        rows = []
        for tr in re.findall(r'<tr class="schedule-detail[^>]*>(.*?)</tr>', tb, flags=re.S):
            c = [txt(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
            if len(c) == 4:
                rows.append(c)
        yield team, rows


def region_class(label):
    m = re.match(r"(\d+)-(.+)", label)
    return int(m.group(1)), CLASS_MAP.get(m.group(2).strip(), m.group(2).strip())


def to_date(md, season):
    m, d = map(int, md.split("/"))
    return datetime.date(int(season[:4]) + (1 if m < 7 else 0), m, d)


def norm(s):
    s = s.lower().replace("&", "and")
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9 ]", " ", s)
    rep = {"co": "county", "cnty": "county", "e": "east", "w": "west", "n": "north", "s": "south", "ne": "northeast",
           "nw": "northwest", "se": "southeast", "sw": "southwest", "acad": "academy", "char": "charter", "chr": "christian",
           "christ": "christian", "sch": "school", "st": "st", "mt": "mount", "hs": "", "high": "", "the": "",
           "cent": "central", "ctr": "central", "prep": "preparatory", "inst": "institute", "epis": "episcopal",
           "presby": "presbyterian", "cath": "catholic", "comp": "comprehensive", "tech": "technology"}
    return " ".join(rep.get(w, w) for w in s.split() if rep.get(w, w))


class NameMatcher:
    """Map bracket short names to GHSA names. Exact normalized match, then alias file, then fuzzy (>= 0.72)."""

    def __init__(self, names):
        self.names = sorted(names)
        self.by_norm = defaultdict(list)
        for n in self.names:
            self.by_norm[norm(n)].append(n)
        self.alias = {}
        ap = MAN / "name_aliases.csv"
        if ap.exists():
            for r in csv.DictReader(open(ap)):
                self.alias[r["alias"].strip()] = r["ghsa_name"].strip()
        self.misses = []

    def __call__(self, raw, pool=None):
        raw = raw.strip()
        if raw in self.alias:
            return self.alias[raw]
        pool = sorted(pool) if pool else self.names
        k = norm(raw)
        hits = [n for n in self.by_norm.get(k, []) if n in pool]
        if len(hits) == 1:
            return hits[0]
        # prefix logic: "Chatt Co" -> "Chattahoochee County", "Woodville-Tomp" -> "Woodville-Tompkins"
        kw = k.split()
        cand = [n for n in pool if len(norm(n).split()) >= len(kw) and
                all(a.startswith(b) for a, b in zip(norm(n).split(), kw))]
        if len(cand) == 1:
            return cand[0]
        best = difflib.get_close_matches(k, [norm(n) for n in pool], n=2, cutoff=0.72)
        if best:
            m = [n for n in pool if norm(n) == best[0]]
            if len(m) == 1:
                return m[0]
        self.misses.append(raw)
        return None


def parse_brackets(text):
    """bracket-exporter CSV -> list of (title, round, (nameA, ptsA), (nameB, ptsB))."""
    out = []
    text = html.unescape(text)
    for chunk in re.split(r"\n(?=\d{4}-\d{4} GHSA )", "\n" + text.strip()):
        chunk = chunk.strip()
        if not chunk:
            continue
        title = chunk.splitlines()[0].strip()
        parts = re.split(r"^(Round 1|Round 2|Quarter-Finals|Semi-Finals|Finals|Results)\s*$", chunk, flags=re.M)
        for i in range(1, len(parts) - 1, 2):
            rnd, body = parts[i], parts[i + 1]
            if rnd == "Results":
                continue
            for r in csv.reader(io.StringIO(body.strip()), skipinitialspace=True):
                if len(r) != 2:
                    continue
                side = []
                for x in r:
                    m = re.match(r"^(.*?):\s*(\d*)\s*$", x.strip())
                    side.append((m.group(1).strip(), int(m.group(2)) if m.group(2) else None) if m else (x.strip(), None))
                if side[0][0] and side[1][0] and "BYE" not in (side[0][0].upper(), side[1][0].upper()):
                    out.append((title, rnd, side[0], side[1]))
    return out


BRACKET_CLASS = [("Class AAAAAAA", "7A"), ("Class AAAAAA", "6A"), ("Class AAAAA", "5A"), ("Class AAAA", "4A"),
                 ("Class AAA", "3A"), ("Class AA ", "2A"), ("Class A Division II", "A-DII"),
                 ("Class A Division I", "A-DI"), ("Class A ", "A"), ("Private", "Private")]
ROUND_NAME = {"Round 1": "Round 1", "Round 2": "Round 2", "Quarter-Finals": "Quarterfinal",
              "Semi-Finals": "Semifinal", "Finals": "Final"}


def season_list():
    return sorted({p.name for g in ("M", "F") for p in (RAW / g).glob("*-*") if (p / "scores.html").exists()})


def main():
    fetched = datetime.date.today()
    fa = RAW / "fetched_at.txt"
    if fa.exists():
        from zoneinfo import ZoneInfo     # Georgia time, so Friday games aren't "missing" on Friday night UTC
        fetched = datetime.datetime.fromisoformat(fa.read_text().strip()).astimezone(ZoneInfo("America/New_York")).date()
    seasons = season_list(); cur = seasons[-1]
    report = [f"GHSA basketball data quality report  (raw fetched {fa.read_text().strip() if fa.exists() else '?'} UTC)", ""]
    issues = defaultdict(list)
    games_all, teams_all, psr_all = [], [], []

    # ---------------- official PSR (current season): private flags + comparison numbers
    private = {}
    for g in ("M", "F"):
        p = RAW / g / cur / "psr_export.csv"
        if not p.exists():
            continue
        ps = pd.read_csv(p)
        ps["Record"] = ps.Record.astype(str).str.replace("=", "").str.replace('"', "").str.strip()
        priv = set(ps.loc[ps.Class == "Private", "School"])
        private[g] = priv
        pc = ps[ps.Class != "Private"].drop_duplicates("School").copy()
        missing_cls = priv - set(pc.School)  # private school listed only in the Private block
        pc = pd.concat([pc, ps[(ps.Class == "Private") & ps.School.isin(missing_cls)]])
        pc["private"] = pc.School.isin(priv)
        pc = pc.rename(columns={"School": "team", "Class": "cls_raw", "Record": "record", "WP": "wp", "OWP": "owp",
                                "OOWP": "oowp", "PSR": "psr"})
        pc["cls"] = pc.cls_raw.map(CLASS_MAP).fillna(pc.cls_raw)
        pc.insert(0, "gender", g); pc.insert(1, "season", cur)
        psr_all.append(pc)
    all_private = set().union(*private.values()) if private else set()
    # Schools on each score page. Some GHSA schools have no block on their own score page (no schedule entered),
    # but appear on the other gender's page, in the PSR export, or last season - their games still count.
    page_teams = {}
    for g in ("M", "F"):
        for season in seasons:
            f = RAW / g / season / "scores.html"
            if f.exists():
                page_teams[(g, season)] = {t: region_class(r) for r, t, _ in blocks(f.read_text())}
    psr_names = {g: dict(zip(x.team, x.cls)) for g, x in ((x.gender.iloc[0], x) for x in psr_all)}

    for g in ("M", "F"):
        for season in seasons:
            d = RAW / g / season
            if not (d / "scores.html").exists():
                continue
            tag = f"{'boys' if g == 'M' else 'girls'} {season}"
            # ---------- score page
            tg, teams = [], {}
            for region, team, rows in blocks((d / "scores.html").read_text()):
                rnum, cls = region_class(region)
                teams[team] = (cls, rnum)
                for c in rows:
                    if len(c) != 5:
                        continue
                    pf, opp, pa, res, md = c
                    tg.append(dict(team=team, date=to_date(md, season), opp=opp,
                                   pf=int(pf) if pf.isdigit() else None, pa=int(pa) if pa.isdigit() else None,
                                   res=res.strip() or None))
            for t, (cls, r) in teams.items():
                pv = t in all_private
                bracket = ("Private" if pv and cls in ("2A", "3A", "4A") else cls) if season >= "2026-2027" else \
                          ("Private" if pv and cls in ("3A", "2A", "A-DI", "A-DII") else cls)
                teams_all.append(dict(gender=g, season=season, team=t, cls=cls, region=r, private=pv, bracket=bracket))
            other = page_teams.get(("F" if g == "M" else "M", season), {})
            prevs = f"{int(season[:4]) - 1}-{season[:4]}"
            nexts = f"{int(season[:4]) + 1}-{int(season[:4]) + 2}"
            extra = (set(other) | (set(psr_names.get(g, {})) if season == cur else set()) |
                     set(page_teams.get((g, prevs), {})) | set(page_teams.get((g, nexts), {}))) - set(teams)
            ghsa = set(teams) | extra
            # ---------- schedule page: "At X" = away
            sched = defaultdict(list)
            for _, team, rows in blocks((d / "schedule.html").read_text()):
                for c in rows:
                    if len(c) == 2 and re.match(r"\d+/\d+$", c[0]):
                        sched[(team, to_date(c[0], season))].append(c[1])
            # ---------- explain pages: explicit site tags
            site_tag = {}   # (team, date, opp) -> 'H' / 'A' / 'N'
            nonghsa_tag = set()
            ex_ids = d / "explain_ids.json"
            # current season: only use explain pages fetched after the score page (else they're stale)
            use_ex = ex_ids.exists() and (season != cur or ex_ids.stat().st_mtime >= (d / "scores.html").stat().st_mtime - 600)
            pages = json.loads(ex_ids.read_text()).get("pages", []) if use_ex else []
            for pid in pages:
                f = d / "explain" / f"{pid}.html"
                if not f.exists():
                    continue
                for team, rows in explain_blocks(f.read_text()):
                    for md, otext, sc, wl in rows:
                        if not re.match(r"\d+/\d+$", md):
                            continue
                        dt = to_date(md, season)
                        o = otext
                        away = o.startswith("At ")
                        if away:
                            o = o[3:]
                        neutral = "(Neutral)" in o
                        ng = "(Non-GHSA)" in o
                        o = re.sub(r"\s*\((Neutral|Non-GHSA)\)", "", o).strip()
                        site_tag[(team, dt, o)] = "N" if neutral else ("A" if away else "H")
                        if ng:
                            nonghsa_tag.add((team, dt, o))
            have_explain = {k[0] for k in site_tag}

            # ---------- per team-game cleaning
            T = pd.DataFrame(tg)
            if T.empty:
                continue
            used_extra = sorted(set(T.opp) & extra)
            for t in used_extra:
                src = other.get(t) or page_teams.get((g, prevs), {}).get(t) or page_teams.get((g, nexts), {}).get(t)
                cls = (psr_names.get(g, {}).get(t) if season == cur else None) or (src[1] if src else "?")
                pv = t in all_private
                teams_all.append(dict(gender=g, season=season, team=t, cls=cls, region=None, private=pv,
                                      bracket=("Private" if pv and cls in ("2A", "3A", "4A") else cls), no_page=True))
                issues["school_without_page"].append(f"{tag} {t}: not on its own score page; games taken from opponents' pages (class {cls})")
            bad_self = T.team == T.opp
            for r in T[bad_self].itertuples():
                issues["self_game"].append(f"{tag} {r.date} {r.team} listed as playing itself ({r.pf}-{r.pa}) - dropped")
            T = T[~bad_self]
            ph = T.opp.str.contains(PLACEHOLDER) & ~T.opp.isin(ghsa)
            for r in T[ph & T.pf.notna()].itertuples():
                issues["placeholder_opponent"].append(f"{tag} {r.date} {r.team} vs '{r.opp}' {r.pf}-{r.pa} (no real opponent name; not rated)")
            T["placeholder"] = ph
            T["opp_ghsa"] = T.opp.isin(ghsa)
            # name mismatch check: explain page says it's a GHSA game but the name isn't a GHSA team on the score page
            for r in T[~T.opp_ghsa & ~T.placeholder].itertuples():
                if r.team in have_explain and (r.team, r.date, r.opp) in site_tag and (r.team, r.date, r.opp) not in nonghsa_tag:
                    issues["unmatched_ghsa_name"].append(f"{tag} {r.date} {r.team} vs '{r.opp}' (GHSA game, name not on score page)")

            def site_of(team, dt, opp):
                s = site_tag.get((team, dt, opp))
                if s:
                    return s, "explain"
                lst = sched.get((team, dt), [])
                if lst:
                    pick = next((x for x in lst if opp.lower()[:10] in x.lower()), lst[0])
                    return ("A" if pick.startswith("At ") else "H"), "schedule"
                return None, "none"
            T[["site", "site_src"]] = [site_of(r.team, r.date, r.opp) for r in T.itertuples()]

            # ---------- unique games
            T = T.sort_values(["date", "team"]).reset_index(drop=True)
            gm = {}
            for r in T.itertuples():
                key = (r.date,) + tuple(sorted([r.team, r.opp])) if r.opp_ghsa else (r.date, r.team, "~" + r.opp)
                gm.setdefault(key, []).append(r)
            for key in [k for k, v in gm.items() if len(v) > 2]:
                # same-day doubleheader (or a game entered twice): pair each team's k-th line
                sides = gm.pop(key); t0 = sides[0].team
                mine = [x for x in sides if x.team == t0]; theirs = [x for x in sides if x.team != t0]
                n = max(len(mine), len(theirs))
                for k2 in range(n):
                    pair = ([mine[k2]] if k2 < len(mine) else []) + ([theirs[k2]] if k2 < len(theirs) else [])
                    if k2 == 0 or any(pd.notna(x.pf) for x in pair):
                        gm[key + ((k2,) if k2 else ())] = pair
                if any(pd.notna(x.pf) for x in sides):
                    issues["same_day_repeat"].append(f"{tag} {key[0]} {t0} vs {sides[0].opp}: {len(sides)} lines, paired in order")
            for key, sides in gm.items():
                dt = key[0]
                a = sides[0]
                b = next((x for x in sides[1:] if x.team != a.team), None)
                s1, s2 = a.pf, a.pa
                s1 = None if pd.isna(s1) else int(s1); s2 = None if pd.isna(s2) else int(s2)
                if b is not None and s1 is None and pd.notna(b.pf):
                    s1, s2 = int(b.pa), int(b.pf)
                if s1 is not None and s2 is not None and s1 == 0 and s2 == 0:
                    s1 = s2 = None          # 0-0 = placeholder, not a result
                status = "ok"
                if b is not None:
                    bpf = None if pd.isna(b.pf) else int(b.pf); bpa = None if pd.isna(b.pa) else int(b.pa)
                    if (bpf, bpa) != (s2, s1):
                        if s1 is None and bpf is not None:
                            s1, s2 = bpa, bpf
                        elif bpf is None and s1 is not None:
                            pass
                        else:
                            status = "score_mismatch"
                            issues["score_mismatch"].append(f"{tag} {dt} {a.team} {s1}-{s2} vs {b.team} {bpf}-{bpa} (using {a.team}'s)")
                elif a.opp_ghsa and a.opp not in extra:   # (schools with no page are always one-sided)
                    status = "one_sided"
                    issues["one_sided"].append(f"{tag} {dt} {a.team} vs {a.opp} (only on {a.team}'s page)")
                forfeit = any(isinstance(x.res, str) and "F" in x.res for x in sides) or \
                    (s1 is not None and s2 is not None and max(s1, s2) <= 2 and s1 != s2)   # 1-0 / 2-0 = forfeit
                if s1 is None or s2 is None:
                    w = None
                    if forfeit:
                        w = a.team if a.res == "W" else a.opp
                    elif dt < fetched - datetime.timedelta(days=1):
                        status = "missing_score"
                        if a.opp_ghsa or not a.placeholder:
                            issues["missing_score"].append(f"{tag} {dt} {a.team} vs {a.opp}")
                else:
                    w = a.team if s1 > s2 else (a.opp if s2 > s1 else "TIE")
                    if s1 == s2:
                        issues["tie_score"].append(f"{tag} {dt} {a.team} {s1}-{s2} {a.opp} (basketball can't tie; not rated)")
                        status = "bad_score"; w = None
                    elif not forfeit and (s1 + s2 < 20 or max(s1, s2) > 150):
                        issues["implausible_score"].append(f"{tag} {dt} {a.team} {s1}-{s2} {a.opp}")
                # site
                l1, src1 = a.site, a.site_src
                l2, src2 = (b.site, b.site_src) if b is not None else (None, "none")
                home, neutral, src = "", False, src1
                if "N" in (l1, l2):
                    neutral = True; src = "explain"
                elif l1 and l2:
                    if {l1, l2} == {"H", "A"}:
                        home = a.team if l1 == "H" else b.team
                    else:
                        neutral = True       # both home or both away -> third site
                        if src1 == "explain" and src2 == "explain":
                            issues["site_conflict"].append(f"{tag} {dt} {a.team} vs {a.opp}: both pages say {l1}")
                elif l1:
                    home = a.team if l1 == "H" else a.opp
                else:
                    neutral = True; src = "none"
                games_all.append(dict(gender=g, season=season, date=dt, team1=a.team, team2=a.opp, pts1=s1, pts2=s2,
                                      res1=a.res or "", res2=(b.res if b is not None and b.res else ""),
                                      winner=w, home=home, neutral=neutral, team2_ghsa=bool(a.opp_ghsa),
                                      placeholder=bool(a.placeholder), forfeit=forfeit, status=status,
                                      site_src=src, source="GHSA", stage="regular", round=""))

            # ---------- state playoffs from the bracket export
            bp = d / "brackets.csv"
            if bp.exists():
                M = NameMatcher(ghsa)
                psd = {"Round 1": 0, "Round 2": 1, "Quarterfinal": 2, "Semifinal": 3, "Final": 4}
                last_reg = max(x["date"] for x in games_all if x["gender"] == g and x["season"] == season)
                for title, rnd, (na, pa), (nb, pb) in parse_brackets(bp.read_text()):
                    bcls = next((c for k, c in BRACKET_CLASS if k in title + " "), None)
                    pool = {t for t, (c, _) in teams.items() if (c == bcls) or (bcls == "Private" and t in all_private)}
                    ta = M(na, pool or None) or M(na); tb = M(nb, pool or None) or M(nb)
                    if ta is None or tb is None:
                        issues["bracket_name_unmatched"].append(f"{tag} {title} {rnd}: '{na if ta is None else nb}' "
                                                                f"(add to data/manual/name_aliases.csv)")
                        continue
                    rname = ROUND_NAME[rnd]
                    dt = last_reg + datetime.timedelta(days=4 + 3 * psd[rname])  # nominal date; order is what matters
                    if pa is None or pb is None:
                        w = None
                    else:
                        w = ta if pa > pb else tb
                    games_all.append(dict(gender=g, season=season, date=dt, team1=ta, team2=tb, pts1=pa, pts2=pb,
                                          res1="", res2="", winner=w, home="", neutral=True, team2_ghsa=True,
                                          placeholder=False, forfeit=False, status="ok" if w else "upcoming",
                                          site_src="bracket", source="GHSA bracket", stage="state", round=rname))

    G = pd.DataFrame(games_all)
    # ---------------- manual overrides: fill games GHSA has no score for; ignored once GHSA posts it
    ov_path = MAN / "score_overrides.csv"
    if not ov_path.exists():
        ov_path.write_text("gender,season,date,team1,team2,pts1,pts2,source\n")
    ov = pd.read_csv(ov_path, parse_dates=["date"])
    for o in ov.itertuples():
        od = o.date.date()
        m = G[(G.gender == o.gender) & (G.season == o.season) &
              (((G.team1 == o.team1) & (G.team2 == o.team2)) | ((G.team1 == o.team2) & (G.team2 == o.team1))) &
              G.date.map(lambda x: abs((x - od).days) <= 3)]
        if len(m) != 1:
            issues["override_skipped"].append(f"{o.gender} {o.season} {od} {o.team1} v {o.team2}: matched {len(m)} games"); continue
        i = m.index[0]
        if pd.notna(G.at[i, "pts1"]) and G.at[i, "source"] != "override":
            issues["override_ignored"].append(f"{o.gender} {od} {o.team1} v {o.team2}: GHSA has posted it - override ignored"); continue
        flip = G.at[i, "team1"] != o.team1
        p1, p2 = (o.pts2, o.pts1) if flip else (o.pts1, o.pts2)
        G.loc[i, ["pts1", "pts2"]] = [p1, p2]
        G.at[i, "winner"] = G.at[i, "team1"] if p1 > p2 else G.at[i, "team2"]
        G.at[i, "status"] = "override"; G.at[i, "source"] = o.source
        issues["override_applied"].append(f"{o.gender} {od} {G.at[i, 'team1']} {p1}-{p2} {G.at[i, 'team2']} [{o.source}]")
    issues["missing_score"] = [x for x in issues["missing_score"] if not any(
        y.split(" [")[0].split(" ", 2)[2].split(" ")[0] in x for y in issues.get("override_applied", []))] \
        if issues.get("override_applied") else issues["missing_score"]
    # cancelled games (data/manual/cancelled_games.csv): never played -> not "missing"
    cx_path = MAN / "cancelled_games.csv"
    if not cx_path.exists():
        cx_path.write_text("gender,season,date,team1,team2,note\n")
    for o in pd.read_csv(cx_path, parse_dates=["date"]).itertuples():
        m = G[(G.gender == o.gender) & (G.season == o.season) & G.winner.isna() &
              (((G.team1 == o.team1) & (G.team2 == o.team2)) | ((G.team1 == o.team2) & (G.team2 == o.team1))) &
              G.date.map(lambda x: abs((x - o.date.date()).days) <= 3)]
        G.loc[m.index, "status"] = "cancelled"
    G["played"] = G.winner.notna()
    G = G.sort_values(["gender", "season", "date", "team1"])
    G.to_csv(CLEAN / "games.csv", index=False)
    pd.DataFrame(teams_all).to_csv(CLEAN / "teams.csv", index=False)
    if psr_all:
        pd.concat(psr_all).to_csv(CLEAN / "psr_official.csv", index=False)

    # ---------------- report
    for (g, s), d in G.groupby(["gender", "season"]):
        pl = d[d.played]; reg = pl[pl.stage == "regular"]
        gg = reg[reg.team2_ghsa]
        report.append(f"[{'boys' if g == 'M' else 'girls'} {s}] teams={sum(1 for t in teams_all if t['gender'] == g and t['season'] == s)}"
                      f"  played={len(pl)} (state playoffs {int((pl.stage == 'state').sum())})  GHSA-vs-GHSA={len(gg)}"
                      f"  vs non-GHSA={int((~reg.team2_ghsa).sum())}  neutral={int(gg.neutral.sum())}"
                      f"  site from explain/schedule/none = {int((gg.site_src == 'explain').sum())}/"
                      f"{int((gg.site_src == 'schedule').sum())}/{int((gg.site_src == 'none').sum())}"
                      f"  forfeits={int(pl.forfeit.sum())}")
    report.append("")
    order = ["missing_score", "one_sided", "score_mismatch", "unmatched_ghsa_name", "bracket_name_unmatched",
             "placeholder_opponent", "self_game", "tie_score", "implausible_score", "site_conflict", "same_day_repeat",
             "override_applied", "override_ignored", "override_skipped"]
    for k in order + [k for k in issues if k not in order]:
        v = issues.get(k, [])
        if not v:
            continue
        cur_v = [x for x in v if cur in x]
        report.append(f"== {k}: {len(v)} total, {len(cur_v)} this season")
        report += ["   " + x for x in (cur_v or v)[:150]]
    (OUT / "data_quality_report.txt").write_text("\n".join(report))
    print("\n".join(report[:9]))
    print({k: len(v) for k, v in issues.items()})


if __name__ == "__main__":
    main()
