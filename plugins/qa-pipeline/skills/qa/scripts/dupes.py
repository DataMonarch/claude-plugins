#!/usr/bin/env python3
r"""Find issues and PRs that may already cover a finding, before anything is filed.

    python3 dupes.py --repos acme/chat-app,acme/ai-gateway \
        --terms "cost line" "€0.00" "rounding" \
        --paths client/src/usage/formatCost.ts [--days 90] [--json]

Searches open issues, issues closed in the last --days, and open or recently merged PRs in each repo, once per term
and once per path (by file name and by stem). Candidates are ranked by how many distinct queries matched them, with
open items first. Read the top candidates' bodies before deciding: two findings are duplicates when they share a cause
or code path in the same layer, not when their titles look alike.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

FIELDS = "number,title,state,url,updatedAt,closedAt,labels"
REPO_NAME = r"[A-Za-z0-9_.-]+"
OWNER_REPO = rf"{REPO_NAME}/{REPO_NAME}"


def current_repo(ap: argparse.ArgumentParser) -> str:
    try:
        r = subprocess.run(["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"],
                           capture_output=True, text=True)
    except OSError as e:
        ap.error(f"could not run gh repo view ({e}). Pass --repos with owner/repo names")
    repo = r.stdout.strip()
    if r.returncode != 0 or not re.fullmatch(OWNER_REPO, repo):
        detail = r.stderr.strip() or "gh returned no owner/repo"
        ap.error(f"could not determine the current repository ({detail}). Pass --repos with owner/repo names")
    return repo


def resolve_repos(ap: argparse.ArgumentParser, repos: str | None, org: str | None) -> list[str]:
    if repos is None:
        env_repos = os.environ.get("QA_PIPELINE_REPOS", "").strip()
        if not env_repos:
            return [current_repo(ap)]
        names = [name.strip() for name in env_repos.split(",")]
        if any(not re.fullmatch(OWNER_REPO, name) for name in names):
            ap.error("QA_PIPELINE_REPOS must be a comma-separated list of owner/repo names")
        return names
    names = [name.strip() for name in repos.split(",")]
    if any(not re.fullmatch(rf"(?:{REPO_NAME}/)?{REPO_NAME}", name) for name in names):
        ap.error("--repos must be a comma-separated list of repository names")
    if not org and any("/" not in name for name in names):
        org = current_repo(ap).split("/", 1)[0]
    return [name if "/" in name else f"{org}/{name}" for name in names]


def search(kind: str, repo: str, query: str, limit: int) -> list[dict]:
    for attempt in range(3):
        r = subprocess.run(["gh", "search", kind, query, "--repo", repo, "--limit", str(limit), "--json", FIELDS],
                           capture_output=True, text=True)
        if r.returncode == 0:
            return json.loads(r.stdout or "[]")
        if "rate limit" in r.stderr.lower():
            time.sleep(20 * (attempt + 1))
            continue
        print(f"warning: gh search {kind} {query!r} in {repo}: {r.stderr.strip()[:200]}", file=sys.stderr)
        return []
    return []


def queries(terms: list[str], paths: list[str]) -> list[str]:
    out = [f'"{t}"' if " " in t else t for t in terms]
    for p in paths:
        name = Path(p).name
        stem = name.split(".")[0]
        out.append(name)
        if stem and stem != name and len(stem) > 3:
            out.append(stem)
    return list(dict.fromkeys(out))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repos", help="comma-separated repo names (or owner/repo). Defaults to QA_PIPELINE_REPOS "
                    "(owner/repo entries), then the current repository from gh repo view")
    ap.add_argument("--terms", nargs="*", default=[], help="symptom words, error text, function or route names")
    ap.add_argument("--paths", nargs="*", default=[], help="cause file paths")
    ap.add_argument("--org", help="owner for bare names in --repos (defaults to the current repository's owner)")
    ap.add_argument("--days", type=int, default=90, help="include items closed or merged within this window")
    ap.add_argument("--limit", type=int, default=15, help="results per query")
    ap.add_argument("--json", action="store_true", help="print JSON instead of a table")
    a = ap.parse_args()
    qs = queries(a.terms, a.paths)
    if not qs:
        ap.error("give --terms and/or --paths")
    repos = resolve_repos(ap, a.repos, a.org)
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=a.days)).isoformat()
    hits: dict[str, dict] = {}
    for repo in repos:
        for kind in ("issues", "prs"):
            for q in qs:
                for item in search(kind, repo, q, a.limit):
                    recent = item["state"].lower() == "open" or (item.get("closedAt") or item["updatedAt"]) >= since
                    if not recent:
                        continue
                    entry = hits.setdefault(item["url"], {
                        "ref": f"{repo.split('/')[1]}#{item['number']}", "kind": kind[:-1], "title": item["title"],
                        "state": item["state"].lower(), "updated": item["updatedAt"][:10], "url": item["url"],
                        "labels": [lb["name"] for lb in item.get("labels", [])], "matched": []})
                    entry["matched"].append(q)
    ranked = sorted(hits.values(), key=lambda h: h["updated"], reverse=True)
    ranked.sort(key=lambda h: (-len(set(h["matched"])), h["state"] != "open"))
    if a.json:
        print(json.dumps(ranked, indent=1))
        return 0
    print(f"{len(ranked)} candidate(s) for {len(qs)} queries: {', '.join(qs)}\n")
    for h in ranked:
        print(f"{len(set(h['matched'])):>2}  {h['state']:<6} {h['kind']:<5} {h['ref']:<26} {h['updated']}  {h['title'][:90]}")
        print(f"    matched: {', '.join(sorted(set(h['matched'])))}   {h['url']}")
    if not ranked:
        print("No candidates. Widen the terms (user words and code words) before concluding it is new.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
