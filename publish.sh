#!/bin/bash
# Publish the dashboard to GitHub Pages (kevinlpate/ghsa-basketball).
#   ./publish.sh            rebuild the site from output/dashboard/*.csv and push it
# First time only: create the repo on GitHub (public, empty), then run this; it clones into ./site_repo.
# In the repo's Settings -> Pages, set "Deploy from a branch", branch main, folder / (root).
set -e
cd "$(dirname "$0")"
REPO="https://github.com/kevinlpate/ghsa-basketball.git"
if [ ! -d site_repo/.git ]; then
  git clone "$REPO" site_repo
fi
cd site_repo && git pull --ff-only || true && cd ..
python3 site_src/build_site.py --out site_repo
cd site_repo
touch .nojekyll
git add -A
if git diff --cached --quiet; then
  echo "Nothing changed."
else
  git commit -m "Data update $(date '+%Y-%m-%d %H:%M')"
  git push origin HEAD:main
  echo "Pushed. Live in a minute or two at https://kevinlpate.github.io/ghsa-basketball/"
fi
