"""Build the neofetch-style profile card (dark_mode.svg + light_mode.svg).

Run locally:   ACCESS_TOKEN=ghp_xxx python generate.py
Without a token it still builds the cards, with "-" in place of the live stats.
The GitHub Action in .github/workflows/ runs this every day.
"""
import datetime as dt
import os
import sys
from xml.sax.saxutils import escape

import requests

# ───────────────────────── edit your card here ─────────────────────────
USER = os.environ.get("USER_NAME", "pmsilvazz")
HEADER = "pedro@silva"
BIRTHDAY = None  # e.g. "2005-03-14" to add an "Uptime" line, or None to hide it

INFO = [
    ("OS", "macOS"),
    ("Host", "ISEP - Instituto Superior de Engenharia do Porto"),
    ("Kernel", "Computer Engineering (Class of 2028)"),
    ("Founder", "Nalqivo (nalqivosoftware.com)"),
    ("IDE", "IntelliJ IDEA, VS Code"),
    None,  # blank line
    ("Languages.Code", "TypeScript, Java, C, Python, SQL"),
    ("Stack", "React, Cloudflare Workers, D1, Stripe"),
    ("Languages.Real", "Portuguese, English"),
    ("Focus", "SaaS Systems & Applied Machine Learning"),
    ("Location", "Porto, Portugal"),
]
CONTACT = [
    ("Website", "nalqivosoftware.com"),
    ("LinkedIn", "in/pmsilvaa"),
    ("GitHub", "pmsilvazz"),
]
# ────────────────────────────────────────────────────────────────────────

TOKEN = os.environ.get("ACCESS_TOKEN")
API = "https://api.github.com/graphql"
TW = 60  # width of the info column, in characters

THEMES = {
    "dark": dict(bg="#161b22", border="#30363d", text="#c9d1d9", key="#ffa657",
                 value="#a5d6ff", dots="#616e7f", add="#3fb950", dele="#f85149"),
    "light": dict(bg="#f6f8fa", border="#d0d7de", text="#24292f", key="#953800",
                  value="#0a3069", dots="#a0acb9", add="#1a7f37", dele="#cf222e"),
}


# ───────────────────────────── GitHub stats ─────────────────────────────
def gql(query, **variables):
    r = requests.post(API, json={"query": query, "variables": variables},
                      headers={"Authorization": f"bearer {TOKEN}"}, timeout=60)
    r.raise_for_status()
    body = r.json()
    if body.get("errors"):
        print("GraphQL warning:", body["errors"][0].get("message"), file=sys.stderr)
    return body.get("data") or {}


USER_Q = """
query($login: String!) {
  user(login: $login) {
    id
    contributionsCollection {
      contributionCalendar { totalContributions }
    }
  }
}"""

REPOS_Q = """
query($login: String!, $cursor: String, $aff: [RepositoryAffiliation]) {
  user(login: $login) {
    repositories(first: 100, after: $cursor, ownerAffiliations: $aff) {
      pageInfo { hasNextPage endCursor }
      nodes { name owner { login } isFork }
    }
  }
}"""

HISTORY_Q = """
query($owner: String!, $name: String!, $id: ID!) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef { target { ... on Commit {
      history(first: 1, author: { id: $id }) { totalCount }
    } } }
  }
}"""


def list_repos(affiliations):
    repos, cursor = [], None
    while True:
        data = gql(REPOS_Q, login=USER, cursor=cursor, aff=affiliations)
        conn = data["user"]["repositories"]
        repos += conn["nodes"]
        if not conn["pageInfo"]["hasNextPage"]:
            return repos
        cursor = conn["pageInfo"]["endCursor"]


def repo_commits(owner, name, user_id):
    data = gql(HISTORY_Q, owner=owner, name=name, id=user_id)
    try:
        return data["repository"]["defaultBranchRef"]["target"]["history"]["totalCount"]
    except (KeyError, TypeError):
        return 0  # empty repo or no access


def fetch_stats():
    if not TOKEN:
        print("No ACCESS_TOKEN set: building the card without live stats.")
        return None
    user = gql(USER_Q, login=USER)["user"]
    owned = list_repos(["OWNER"])
    everything = list_repos(["OWNER", "COLLABORATOR", "ORGANIZATION_MEMBER"])
    commits = sum(repo_commits(r["owner"]["login"], r["name"], user["id"])
                  for r in everything if not r["isFork"])
    contributions = (
        user.get("contributionsCollection", {})
        .get("contributionCalendar", {})
        .get("totalContributions", 0)
    )
    return dict(
        repos=len(owned),
        contributed=len(everything),
        commits=commits,
        contributions=contributions,
    )


# ───────────────────────────── card layout ─────────────────────────────
def uptime(birthday):
    born, today = dt.date.fromisoformat(birthday), dt.date.today()
    y, m, d = today.year - born.year, today.month - born.month, today.day - born.day
    if d < 0:
        m -= 1
        prev_month = today.replace(day=1) - dt.timedelta(days=1)
        d += prev_month.day
    if m < 0:
        y, m = y - 1, m + 12
    plural = lambda n, w: f"{n} {w}{'' if n == 1 else 's'}"
    return f"{plural(y, 'year')}, {plural(m, 'month')}, {plural(d, 'day')}"


def kv(key, value, width):
    """'. Key: ........ value' padded to exactly `width` characters."""
    if isinstance(value, str):
        value = [(value, "value")]
    vlen = sum(len(t) for t, _ in value)
    left = f"{key}:"
    dots = max(1, width - 2 - len(left) - vlen - 2)
    return [(". ", "dots"), (left, "key"), (" " + "." * dots + " ", "dots"), *value]


def section(title):
    return [("- ", "dots"), (title, "text"), (" " + "—" * (TW - len(title) - 3), "dots")]


def info_lines(stats):
    fmt = lambda n: "-" if stats is None else f"{stats[n]:,}"
    lines = [[(HEADER, "text"), (" " + "—" * (TW - len(HEADER) - 1), "dots")]]
    info = list(INFO)
    if BIRTHDAY:
        info.insert(1, ("Uptime", uptime(BIRTHDAY)))
    lines += [kv(*item, TW) if item else [] for item in info]
    lines += [[], section("Contact")] + [kv(k, v, TW) for k, v in CONTACT]
    lines += [[], section("GitHub Stats")]
    lines.append(
        kv("Repos", [(fmt("repos"), "value"), (" {", "text"), ("Contributed", "key"),
                     (": ", "text"), (fmt("contributed"), "value"), ("}", "text")], TW)
    )
    half = 31
    lines.append(
        kv("Commits", fmt("commits"), half)
        + [(" | ", "text")] + kv("Contributions", fmt("contributions"), TW - half - 1)[1:]
    )
    return lines


def build_svg(theme, ascii_lines, lines):
    c = THEMES[theme]
    fs, cw, lh, pad, gap = 16, 9.6, 20, 24, 3  # font size, char width, line height
    art_cols = max(len(l) for l in ascii_lines)
    tx = pad + (art_cols + gap) * cw
    width = round(tx + TW * cw + pad)
    rows = max(len(ascii_lines), len(lines))
    height = round(pad * 2 + rows * lh)
    top = pad + lh * 0.8
    offset = max(0, (len(ascii_lines) - len(lines)) // 2)

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="ConsolasFallback,Consolas,Menlo,\'DejaVu Sans Mono\',monospace" '
        f'font-size="{fs}px">',
        "<style>",
        "@font-face{font-family:ConsolasFallback;src:local('Consolas'),local('Menlo'),local('DejaVu Sans Mono');}",
        f"text{{fill:{c['text']};white-space:pre;}}",
        *(f".{k}{{fill:{c[k]};}}" for k in ("key", "value", "dots", "add", "dele", "text")),
        f".art{{fill:{c['text']};}}",
        "</style>",
        f'<rect width="{width}" height="{height}" rx="12" fill="{c["bg"]}" stroke="{c["border"]}"/>',
        '<text class="art" xml:space="preserve">',
    ]
    for i, line in enumerate(ascii_lines):
        if line.strip():
            out.append(f'<tspan x="{pad}" y="{top + i * lh:.1f}" textLength="{len(line) * cw:.1f}" '
                       f'lengthAdjust="spacingAndGlyphs">{escape(line)}</tspan>')
    out.append("</text>")
    for i, segs in enumerate(lines):
        if not segs:
            continue
        n = sum(len(t) for t, _ in segs)
        spans = "".join(f'<tspan class="{cls}">{escape(t)}</tspan>' for t, cls in segs)
        out.append(f'<text x="{tx:.1f}" y="{top + (i + offset) * lh:.1f}" textLength="{n * cw:.1f}" '
                   f'lengthAdjust="spacingAndGlyphs" xml:space="preserve">{spans}</text>')
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    stats = fetch_stats()
    if stats:
        print("Stats:", stats)
    lines = info_lines(stats)
    for theme in ("dark", "light"):
        with open(os.path.join(here, "ascii", f"{theme}.txt"), encoding="utf-8") as f:
            art = f.read().rstrip("\n").split("\n")
        with open(os.path.join(here, f"{theme}_mode.svg"), "w", encoding="utf-8") as f:
            f.write(build_svg(theme, art, lines))
    print("Wrote dark_mode.svg and light_mode.svg")


if __name__ == "__main__":
    main()
