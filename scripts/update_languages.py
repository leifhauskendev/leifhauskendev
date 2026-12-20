#!/usr/bin/env python3
"""Rebuild the language usage table in README.md.

Sums the bytes GitHub's linguist reports for every repo the token's owner
owns (public and private, forks and archived repos skipped by default) and
writes a markdown table between the LANGUAGES markers in README.md.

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


def bar(pct, width=20):
    filled = round(pct / 100 * width)
    return "█" * filled + "░" * (width - filled)


def build_table(totals, top_n, repo_count):
    grand = sum(totals.values())
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    top, rest = ranked[:top_n], ranked[top_n:]
    if rest:
        top.append(("Other", sum(b for _, b in rest)))
    lines = [
        "| Language | Usage | % |",
        "|:--|:--|--:|",
    ]
    for lang, b in top:
        pct = b / grand * 100
        lines.append(f"| {lang} | `{bar(pct)}` | {pct:.1f}% |")
    lines.append("")
    lines.append(f"<sub>By bytes of code across {repo_count} repositories, public and private. Updated automatically.</sub>")
    return "\n".join(lines)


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

    table = build_table(totals, top_n, counted)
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
