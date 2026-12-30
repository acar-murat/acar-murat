"""Refresh the profile README (and optionally the GitHub bio) from profile.json and live data.

Run: GITHUB_TOKEN=... python scripts/build.py
Optional: PROFILE_TOKEN with the `user` scope also keeps the GitHub bio in sync with profile.json.
A section whose source cannot be reached keeps its previous content.
"""
import json, os, re, sys, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
API = "https://api.github.com"


def fetch(url, token=None, method="GET", body=None, timeout=60):
    accept = "application/vnd.github+json" if url.startswith(API) else "application/json"
    headers = {"Accept": accept, "User-Agent": "profile-readme"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def gh(path, **params):
    q = ("?" + urllib.parse.urlencode(params)) if params else ""
    return fetch(f"{API}{path}{q}", os.environ.get("GITHUB_TOKEN"))


def try_(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as e:  # one dead source must not break the rest
        print(f"warning: {getattr(fn, '__name__', fn)}{args}: {e}", file=sys.stderr)
        return None


def day(ts):
    return ts[:10]


def project_line(p):
    facts = []
    if p.get("health"):
        h = try_(fetch, p["health"], None, "GET", None, 90)  # free hosts can take a while to wake
        if h and h.get("version"):
            facts.append(f"v{h['version']} live")
    if p.get("amo"):
        a = try_(fetch, f"https://addons.mozilla.org/api/v5/addons/addon/{p['amo']}/")
        if a:
            facts.append(f"[v{a['current_version']['version']} on Firefox Add-ons]"
                         f"(https://addons.mozilla.org/firefox/addon/{p['amo']}/)")
    if p.get("repo"):
        r = try_(gh, f"/repos/{p['repo']}")
        if r:
            if r.get("stargazers_count"):
                facts.append(f"★ {r['stargazers_count']}")
            facts.append(f"updated {day(r['pushed_at'])}")
    url = p.get("url") or f"https://github.com/{p['repo']}"
    tail = f" <sub>{' · '.join(facts)}</sub>" if facts else ""
    return f"- **[{p['name']}]({url})**: {p['blurb']}{tail}"


def recent_prs(user, n):
    res = gh("/search/issues", q=f"author:{user} is:pr is:merged is:public -user:{user}",
             sort="updated", per_page=n)
    return [f"- [{i['title']}]({i['html_url']}) · `{i['repository_url'].split('/repos/')[1]}` · {day(i['closed_at'])}"
            for i in res["items"]]


def recent_commits(user, n, hide=()):
    repos = gh(f"/users/{user}/repos", type="owner", sort="pushed", per_page=30)
    commits = []
    for r in repos:
        if r["fork"] or r["private"] or r["name"] == user or r["name"] in hide:
            continue
        # The API's author= filter misses commits made with a noreply address, so filter here.
        for c in try_(gh, f"/repos/{r['full_name']}/commits", per_page=30) or []:
            if (c.get("author") or {}).get("login") == user:
                commits.append((c["commit"]["author"]["date"], r["name"], c))
    commits.sort(key=lambda t: t[0], reverse=True)
    out = []
    for date, repo, c in commits[:n]:
        msg = re.sub(r"\s*[\[(](skip ci|ci skip)[\])]", "", c["commit"]["message"].splitlines()[0])
        msg = msg.replace("[", "(").replace("]", ")")
        if len(msg) > 90:
            msg = msg[:87] + "…"
        out.append(f"- [{msg}]({c['html_url']}) · `{repo}` · {day(date)}")
    return out


def replace(text, marker, lines):
    if lines is None:  # source unavailable: keep what is there
        return text
    block = f"<!-- {marker} starts -->\n" + "\n".join(lines) + f"\n<!-- {marker} ends -->"
    return re.sub(rf"<!-- {marker} starts -->.*?<!-- {marker} ends -->", lambda _: block, text, flags=re.S)


def sync_bio(bio):
    token = os.environ.get("PROFILE_TOKEN")
    if not token:
        return
    me = fetch(f"{API}/user", token)
    if (me.get("bio") or "") != bio:
        fetch(f"{API}/user", token, "PATCH", {"bio": bio})
        print("bio updated")


def main():
    cfg = json.loads((ROOT / "profile.json").read_text(encoding="utf-8"))
    user = cfg["user"]
    text = README.read_text(encoding="utf-8")
    text = replace(text, "projects", [project_line(p) for p in cfg["projects"]])
    text = replace(text, "recent_prs", try_(recent_prs, user, cfg.get("recent_prs", 6)))
    text = replace(text, "recent_commits", try_(recent_commits, user, cfg.get("recent_commits", 5), cfg.get("hide", [])))
    README.write_text(text, encoding="utf-8", newline="\n")
    try_(sync_bio, cfg.get("bio", ""))


if __name__ == "__main__":
    main()
