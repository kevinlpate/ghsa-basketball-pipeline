#!/bin/bash
# Cloud refresh (used by the scheduled task; also works on the Mac with git credentials).
#   ./cloud_run.sh <path to a clone of kevinlpate/ghsa-basketball>
# 1) rebuild everything from GHSA, 2) copy the site into the public repo clone, 3) commit both repos.
set -eo pipefail
cd "$(dirname "$0")"
SITE="${1:?usage: ./cloud_run.sh <ghsa-basketball clone>}"
pip install -q --break-system-packages pandas numpy scipy openpyxl >/dev/null 2>&1 || true
python3 -u src/run_update.py 2>&1 | grep -v "^\[" | tail -40
python3 site_src/build_site.py --out "$SITE"
NOW="$(TZ=America/New_York date '+%Y-%m-%d %H:%M') ET"
for R in "$SITE" .; do
  git -C "$R" add -A
  git -C "$R" -c user.name="Kevin Pate" -c user.email="kevinlpate@users.noreply.github.com" commit -q -m "Data refresh $NOW" || echo "nothing to commit in $R"
done
