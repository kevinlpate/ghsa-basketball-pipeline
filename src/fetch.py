"""Download raw GHSA basketball pages into data/raw/ (stdlib only).

  python3 src/fetch.py            current season, both genders (what the twice-weekly run needs)
  python3 src/fetch.py --all      every season GHSA still hosts (2024-2025 onward) - run once
  python3 src/fetch.py --refresh  re-download finished seasons too
  python3 src/fetch.py --force    ignore copies downloaded in the last 6 hours

What is fetched, per gender (M = boys, F = girls) and season:
  scores.html      /schedule-view/{G}-BB.{season}/scores    every game with scores, grouped by class/region
  schedule.html    /schedule-view/{G}-BB.{season}/schedule  same games, "At X" marks away games
  explain/<id>.html  per-team "Explain Ranking" pages. Each one lists the team's games AND every GHSA opponent's
                   full schedule, tagged "At", "(Neutral)", "(Non-GHSA)". That's the only GHSA source that marks
                   neutral sites, so we crawl a covering set (greedy: next page = a team not yet seen), ~35-45 pages.
  psr_export.csv   GHSA's official PSR (current season only; GHSA doesn't keep old ones online)
  brackets.csv     state playoff brackets with scores (bracket-exporter; playoff games are not on the score pages)
Finished seasons are skipped unless --refresh.
"""
import sys, re, time, json, pathlib, datetime, functools, urllib.request, html as H
print = functools.partial(print, flush=True)

ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
BASE = "https://www.ghsa.net"
UA = {"User-Agent": "Mozilla/5.0 (personal GHSA ratings project for WBHF radio; twice weekly, low volume)"}
GENDERS = {"M": "boys", "F": "girls"}
FIRST_SEASON = 2024
FRESH_HOURS = 6   # a raw file downloaded within this many hours is reused (lets an interrupted run resume)


STAMPS = RAW / "fetch_stamps.json"   # download time per raw file, committed with the data


def _stamps():
    try:
        return json.loads(STAMPS.read_text())
    except Exception:  # noqa
        return {}


def stamp(f):
    """Record that f was just downloaded. File mtimes can't be trusted: a git clone stamps every file 'now'."""
    st = _stamps(); st[str(f.relative_to(RAW))] = time.time()
    STAMPS.write_text(json.dumps(st, indent=0, sort_keys=True))


def fresh(f):
    t = _stamps().get(str(f.relative_to(RAW))) if f.is_relative_to(RAW) else None
    return f.exists() and t is not None and (time.time() - t) < FRESH_HOURS * 3600


def season_for(d):
    y = d.year if d.month >= 7 else d.year - 1
    return f"{y}-{y + 1}"


def get(path, tries=3, pause=1.2):
    for i in range(tries):
        try:
            req = urllib.request.Request(BASE + path, headers=UA)
            with urllib.request.urlopen(req, timeout=90) as r:
                body = r.read().decode("utf-8", "replace")
            time.sleep(pause)
            return body
        except Exception as e:  # noqa
            if "404" in str(e):
                raise
            print(f"    retry {i + 1}/{tries} {path}: {e}")
            time.sleep(4 * (i + 1))
    raise RuntimeError(f"could not fetch {path}")


def team_blocks_explain(page):
    """Team names that have a full schedule block on an explain page (team + its GHSA opponents)."""
    names = re.findall(r'<tr class="schedule-head"><td colspan="5"><strong>([^<]+)<span', page)
    return {H.unescape(n).strip() for n in names}


def ids_on(page):
    """id -> school name, from opponent links (<a ...rankings/ID>Name</a>) and rankings-table rows
    (<td>rank</td><td>Name</td> ... <a ...rankings/ID>explain</a>)."""
    out = {}
    for href, name in re.findall(r'href="[^"]*/rankings/(\d+)"[^>]*>([^<]+)<', page):
        if name.strip().lower() != "explain":
            out[int(href)] = H.unescape(name).strip()
    for name, href in re.findall(r'<tr><td>\d+</td><td>([^<]+)</td>.*?/rankings/(\d+)"', page):
        out.setdefault(int(href), H.unescape(name).strip())
    return out


def crawl_explain(g, season, d, id_seed, all_names, resume=True):
    """Greedy cover of every team on the score page with as few explain pages as possible."""
    ed = d / "explain"; ed.mkdir(exist_ok=True)
    known = dict(id_seed)  # id -> name
    covered, fetched = set(), set()
    for f in [f for f in ed.glob("*.html") if resume or fresh(f)]:  # finished season, or fetched in this run
        p = f.read_text(); fetched.add(int(f.stem)); covered |= team_blocks_explain(p); known.update(ids_on(p))
    name2id = lambda: {v: k for k, v in known.items()}
    for _ in range(400):
        todo = [n for n in sorted(all_names) if n not in covered and n in name2id() and name2id()[n] not in fetched]
        if not todo:
            break
        tid = name2id()[todo[0]]
        try:
            p = get(f"/schedule-view/{g}-BB.{season}/rankings/{tid}")
        except Exception as e:  # noqa
            print("    !! explain", tid, e); fetched.add(tid); continue
        (ed / f"{tid}.html").write_text(p); stamp(ed / f"{tid}.html"); fetched.add(tid)
        new = team_blocks_explain(p) - covered
        covered |= team_blocks_explain(p); known.update(ids_on(p))
        if not new:  # page lists nothing new (team with no games) - still mark it
            covered.add(todo[0])
    missing = sorted(set(all_names) - covered)
    (d / "explain_ids.json").write_text(json.dumps({"pages": sorted(fetched), "ids": {str(k): v for k, v in known.items()},
                                                    "uncovered": missing}, indent=0))
    print(f"    explain pages: {len(fetched)}  teams covered {len(covered & set(all_names))}/{len(all_names)}"
          + (f"  (no explain page found for {len(missing)})" if missing else ""))


def main(argv):
    today = datetime.date.today()
    cur = season_for(today)
    y = int(cur[:4])
    seasons = [f"{s}-{s + 1}" for s in range(FIRST_SEASON, y + 1)] if "--all" in argv else [cur]
    if "--all" not in argv:  # make sure last season exists (prior + hyperparameters)
        prev = f"{y - 1}-{y}"
        if not (RAW / "M" / prev / "scores.html").exists():
            seasons = [prev, cur]
    refresh = "--refresh" in argv
    # school ids from the current rankings pages (ids are school-level and stable across seasons)
    id_seed = {}
    for g, word in GENDERS.items():
        try:
            id_seed.update(ids_on(get(f"/schedule-ranking-view/{word}-basketball/rankings")))
        except Exception as e:  # noqa
            print("  !! rankings list", word, e)
    only = [a.split("=", 1)[1] for a in argv if a.startswith("--only=")]   # e.g. --only=M:2024-2025
    for g, word in GENDERS.items():
        for s in seasons:
            if only and f"{g}:{s}" not in only:
                continue
            d = RAW / g / s; d.mkdir(parents=True, exist_ok=True)
            ex = d / "explain_ids.json"
            crawl_ok = ex.exists() and len(json.loads(ex.read_text())["uncovered"]) < 25
            done = (d / "scores.html").exists() and crawl_ok and s != cur and not refresh
            print(f"[{word} {s}]" + ("  finished season already downloaded - skipping" if done else ""))
            if done:
                continue
            for tab in ("scores", "schedule"):
                if fresh(d / f"{tab}.html") and "--force" not in argv:
                    print(f"    {tab}: fresh copy reused"); continue
                p = get(f"/schedule-view/{g}-BB.{s}/{tab}")
                (d / f"{tab}.html").write_text(p); stamp(d / f"{tab}.html"); print(f"    {tab}: {len(p):,} bytes")
            names = set(re.findall(r'<tr class="schedule-head"><td colspan="5"><strong>(.*?)</strong>',
                                   (d / "scores.html").read_text()))
            names = {H.unescape(re.sub(r"<[^>]+>", "", n)).strip() for n in names}
            # Explain pages mark neutral sites explicitly. On 19,743 past GHSA games the schedule-page rule
            # (one side "At" = away; both home/both away = neutral) agreed with them 99.93% of the time, so the
            # routine run skips them for the current season (saves ~180 requests). --explain forces the crawl.
            if s != cur or "--explain" in argv:
                crawl_explain(g, s, d, id_seed, names, resume=(s != cur))
            if fresh(d / "brackets.csv") and "--force" not in argv:
                continue
            try:
                b = get(f"/bracket-exporter?sport=basketball&season={s}&group={word}&fname=b.csv")
                (d / "brackets.csv").write_text(b); stamp(d / "brackets.csv"); print(f"    brackets: {len(b):,} bytes")
            except Exception as e:  # noqa
                print("    !! brackets", e)
        if only and not any(o.startswith(g) for o in only):
            continue
        try:
            p = get(f"/schedule-ranking-view/{word}-basketball/rankings/export")
            (RAW / g / cur / "psr_export.csv").write_text(p); print(f"[{word}] PSR export: {p.count(chr(10))} rows")
        except Exception as e:  # noqa
            print("  !! PSR export", word, e)
    (RAW / "fetched_at.txt").write_text(datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"))
    print("done")


if __name__ == "__main__":
    main(sys.argv[1:])
