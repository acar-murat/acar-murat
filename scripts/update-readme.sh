#!/usr/bin/env bash
# Fills the "Recently merged upstream" list with my latest merged pull requests to other people's public repos.
set -euo pipefail
user="${GITHUB_REPOSITORY_OWNER:-acar-murat}"
list=$(gh api -X GET search/issues \
  -f q="author:${user} is:pr is:merged is:public -user:${user}" \
  -f sort=updated -f per_page=6 \
  --jq '.items[] | "- [\(.title)](\(.html_url)) · `\(.repository_url | sub("https://api.github.com/repos/"; ""))` · \(.closed_at[:10])"')
LIST="$list" python3 - <<'PY'
import os, re
p = "README.md"
s = open(p, encoding="utf-8").read()
body = "<!-- recent_prs starts -->\n" + os.environ["LIST"] + "\n<!-- recent_prs ends -->"
s = re.sub(r"<!-- recent_prs starts -->.*?<!-- recent_prs ends -->", lambda m: body, s, flags=re.S)
open(p, "w", encoding="utf-8").write(s)
PY
