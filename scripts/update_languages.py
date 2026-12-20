#!/usr/bin/env python3
"""Rebuild the language usage table in README.md.

Sums the bytes GitHub's linguist reports for every repo the token's owner
owns (public and private, forks and archived repos skipped by default) and
draws them as languages.svg, linked between the LANGUAGES markers in README.md.

Environment:
  GH_TOKEN          token with read access to all your repos (required)
  TOP_N             languages to list before grouping the rest as "Other" (default 8)
  EXCLUDE_LANGS     comma-separated languages to ignore, e.g. "HTML,CSS"
  EXCLUDE_REPOS     comma-separated repo names to ignore
  INCLUDE_FORKS     "true" to count forks (default false)
  INCLUDE_ARCHIVED  "true" to count archived repos (default false)
"""
import json
import os
import re
import sys
import urllib.request

API = "https://api.github.com"
README = os.path.join(os.path.dirname(__file__), "..", "README.md")
START = "<!-- LANGUAGES:START -->"
END = "<!-- LANGUAGES:END -->"


def env_list(name):
    return {s.strip().lower() for s in os.environ.get(name, "").split(",") if s.strip()}


def get(url, token):
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urllib.request.urlopen(req) as resp:
        return json.load(resp), resp.headers.get("Link", "")


def list_repos(token):
    url = f"{API}/user/repos?affiliation=owner&visibility=all&per_page=100"
    repos = []
    while url:
        page, link = get(url, token)
        repos.extend(page)
        m = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = m.group(1) if m else None
    return repos


# GitHub linguist colors for common languages; anything else falls back to gray.
COLORS = {
    "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Python": "#3572A5",
    "C#": "#178600", "Java": "#b07219", "HTML": "#e34c26", "CSS": "#663399",
    "SCSS": "#c6538c", "PowerShell": "#012456", "Shell": "#89e051",
    "C": "#555555", "C++": "#f34b7d", "Go": "#00ADD8", "Rust": "#dea584",
    "Kotlin": "#A97BFF", "Swift": "#F05138", "PHP": "#4F5D95", "Ruby": "#701516",
    "Dart": "#00B4AB", "Vue": "#41b883", "Svelte": "#ff3e00", "Lua": "#000080",
    "Dockerfile": "#384d54", "Jupyter Notebook": "#DA5B0B", "TSQL": "#e38c00",
    "Batchfile": "#C1F12E", "Makefile": "#427819", "Other": "#8b949e",
}
SVG = os.path.join(os.path.dirname(__file__), "..", "languages.svg")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def rank(totals, top_n):
    grand = sum(totals.values())
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    top, rest = ranked[:top_n], ranked[top_n:]
    if rest:
        top.append(("Other", sum(b for _, b in rest)))
    return [(lang, b / grand * 100) for lang, b in top]


def build_svg(rows, repo_count):
    width, pad, bar_y, bar_h = 480, 20, 20, 10
    inner = width - 2 * pad
    cols, row_h, list_y = 2, 26, bar_y + bar_h + 30
    nrows = (len(rows) + cols - 1) // cols
    height = list_y + nrows * row_h + 22
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        "<style>text{font:13px -apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif;fill:#1f2328}"
        ".pct{fill:#59636e}.note{font-size:11px;fill:#59636e}"
        "@media (prefers-color-scheme:dark){text{fill:#e6edf3}.pct,.note{fill:#9198a1}}</style>",
        f'<clipPath id="r"><rect x="{pad}" y="{bar_y}" width="{inner}" height="{bar_h}" rx="5"/></clipPath>',
        '<g clip-path="url(#r)">',
    ]
    x = pad
    for i, (lang, pct) in enumerate(rows):
        w = inner - (x - pad) if i == len(rows) - 1 else inner * pct / 100
        parts.append(f'<rect x="{x:.2f}" y="{bar_y}" width="{w + 1:.2f}" height="{bar_h}" fill="{COLORS.get(lang, "#8b949e")}"/>')
        x += w
    parts.append("</g>")
    col_w = inner / cols
    for i, (lang, pct) in enumerate(rows):
        cx = pad + (i // nrows) * col_w
        cy = list_y + (i % nrows) * row_h
        parts.append(f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{COLORS.get(lang, "#8b949e")}"/>')
        parts.append(f'<text x="{cx + 18}" y="{cy}">{esc(lang)} <tspan class="pct">{pct:.1f}%</tspan></text>')
    parts.append(f'<text class="note" x="{pad}" y="{height - 10}">By bytes of code across {repo_count} repositories, public and private</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def main():
    token = os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("GH_TOKEN is not set")
    top_n = int(os.environ.get("TOP_N", "8"))
    skip_langs = env_list("EXCLUDE_LANGS")
    skip_repos = env_list("EXCLUDE_REPOS")
    forks = os.environ.get("INCLUDE_FORKS", "").lower() == "true"
    archived = os.environ.get("INCLUDE_ARCHIVED", "").lower() == "true"

    totals, counted = {}, 0
    for repo in list_repos(token):
        if repo["name"].lower() in skip_repos:
            continue
        if repo["fork"] and not forks:
            continue
        if repo["archived"] and not archived:
            continue
        langs, _ = get(repo["languages_url"], token)
        if langs:
            counted += 1
        for lang, b in langs.items():
            if lang.lower() not in skip_langs:
                totals[lang] = totals.get(lang, 0) + b

    if not totals:
        sys.exit("No language data found; check the token's repo access")

    with open(SVG, "w", encoding="utf-8") as f:
        f.write(build_svg(rank(totals, top_n), counted))
    table = '<img src="languages.svg" alt="Language usage across my repositories" />'
    with open(README, encoding="utf-8") as f:
        text = f.read()
    if START not in text or END not in text:
        sys.exit(f"README.md needs {START} and {END} markers")
    new = re.sub(
        re.escape(START) + r".*?" + re.escape(END),
        lambda _: f"{START}\n{table}\n{END}",
        text,
        flags=re.S,
    )
    with open(README, "w", encoding="utf-8") as f:
        f.write(new)
    print(table)


if __name__ == "__main__":
    main()
