"""Build the dashboard page and the public GitHub Pages site.

  python3 site_src/build_site.py                      -> site/ (index.html, js/dash.js, data/*.csv, data/meta.json)
  python3 site_src/build_site.py --out <repo clone>   -> same, written into your ghsa-basketball clone
  python3 site_src/build_site.py --single <file.html> -> one self-contained page with the data inlined (Claude artifact)

Sources (site_src/): _style.css + _extra.css (look, same as the football site), _body.html (tabs and panels),
_script.js (drawings), js/dash.js (small runtime that reads data/<name>.csv), site_template.html (header/footer).
Data comes from output/dashboard/*.csv, written by run_update.py. A weekly refresh only replaces data/.
"""
import sys, json, shutil, pathlib, datetime, hashlib

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "output" / "dashboard"
FILES = ["teams", "schedule", "games", "odds", "params", "scorecard", "calibration", "backtest"]


def page():
    css = (HERE / "_style.css").read_text() + "\n" + (HERE / "_extra.css").read_text()
    return ("<meta name=\"dash-one-writer\">\n<style>\n" + css + "</style>\n" + (HERE / "_body.html").read_text()
            + "\n<script>\n" + (HERE / "_script.js").read_text() + "\n</script>\n")


def main(argv):
    (HERE / "dashboard_page.html").write_text(page())
    tpl = (HERE / "site_template.html").read_text()
    body = page().replace('<meta name="dash-one-writer">', "").strip()
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    h = hashlib.sha1()
    blobs = {}
    for f in FILES:
        b = (DATA / f"{f}.csv").read_bytes(); h.update(b); blobs[f] = b
    if "--single" in argv:
        out = pathlib.Path(argv[argv.index("--single") + 1])
        inline = "<script>window.__DATA=" + json.dumps({k: v.decode("utf-8") for k, v in blobs.items()}) + ";</script>"
        dash_js = (HERE / "js/dash.js").read_text()
        html = tpl.replace('<script src="js/dash.js"></script>', inline + "\n<script>\n" + dash_js + "\n</script>")
        boot = ("<script>document.getElementById('site-asof').textContent = 'Data updated ' + new Date(" + json.dumps(stamp)
                + ").toLocaleString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'America/New_York' }); dash._start();</script>")
        html = html.replace("{{PAGE}}", body).replace("{{BOOT}}", boot)
        out.write_text(html)
        print("wrote", out, f"{len(html):,} bytes")
        return
    out = pathlib.Path(argv[argv.index("--out") + 1]) if "--out" in argv else ROOT / "site"
    (out / "data").mkdir(parents=True, exist_ok=True); (out / "js").mkdir(exist_ok=True)
    boot = """<script>
fetch('data/meta.json', { cache: 'no-cache' }).then((r) => r.json()).then((m) => {
  if (m.updated) document.getElementById('site-asof').textContent = 'Data updated ' + new Date(m.updated).toLocaleString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'America/New_York' });
  dash._start(m.v);
}).catch(() => dash._start());
</script>"""
    (out / "index.html").write_text(tpl.replace("{{PAGE}}", body).replace("{{BOOT}}", boot))
    shutil.copy(HERE / "js/dash.js", out / "js/dash.js")
    for f, b in blobs.items():
        (out / "data" / f"{f}.csv").write_bytes(b)
    (out / "data/meta.json").write_text(json.dumps({"updated": stamp, "v": h.hexdigest()[:10]}))
    if not (out / "README.md").exists():
        shutil.copy(HERE / "site_README.md", out / "README.md")
    print("built", out)


if __name__ == "__main__":
    main(sys.argv[1:])
