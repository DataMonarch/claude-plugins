#!/usr/bin/env python3
"""Place commits and PRs relative to the deployed build: not built, built on main but not deployed, or deployed.

    python3 verdict.py --clone ~/src/chat-app --deployed a1b2c3d --commit 4e5f6a7b8 --pr 314 --pr 316
    python3 verdict.py --clone ~/src/ai-gateway --main origin/release --deployed 9c8d7e6 --pr 58 --json

Read the sha or ref for --deployed from the environment's image tag, served bundle or version endpoint. Set --main
to the branch that deploys there (default origin/main). Placement uses the merge commit for a squash-merged PR
and the head for an open PR.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys


def git(clone: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=clone, capture_output=True, text=True)


def ancestor(clone: str, commit: str, ref: str) -> bool:
    return git(clone, "merge-base", "--is-ancestor", commit, ref).returncode == 0


def place(clone: str, sha: str, main: str, deployed: str) -> str:
    if git(clone, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
        return "unknown_commit"
    if ancestor(clone, sha, deployed):
        return "deployed"
    if ancestor(clone, sha, main):
        return "built_not_deployed"
    return "not_built"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clone", required=True)
    ap.add_argument("--deployed", required=True, help="sha or ref the environment serves")
    ap.add_argument("--main", default="origin/main", help="branch that deploys to the environment")
    ap.add_argument("--commit", action="append", default=[])
    ap.add_argument("--pr", type=int, action="append", default=[])
    ap.add_argument("--repo", help="owner/name for --pr (default: the clone's origin)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    git(a.clone, "fetch", "--quiet", "origin")
    rows = [{"item": c[:12], "sha": c, "verdict": place(a.clone, c, a.main, a.deployed)} for c in a.commit]
    for n in a.pr:
        args = ["gh", "pr", "view", str(n), "--json", "number,title,state,mergeCommit,headRefOid,url"]
        if a.repo:
            args += ["-R", a.repo]
        r = subprocess.run(args, cwd=a.clone, capture_output=True, text=True)
        if r.returncode != 0:
            rows.append({"item": f"#{n}", "verdict": "unknown_pr", "note": r.stderr.strip()[:120]})
            continue
        pr = json.loads(r.stdout)
        if pr["state"] == "MERGED" and pr.get("mergeCommit"):
            sha = pr["mergeCommit"]["oid"]
            verdict = place(a.clone, sha, a.main, a.deployed)
        else:
            sha, verdict = pr["headRefOid"], "not_built" if pr["state"] == "OPEN" else "closed_unmerged"
        rows.append({"item": f"#{n}", "title": pr["title"], "state": pr["state"].lower(), "sha": sha, "verdict": verdict,
                     "url": pr["url"]})
    if a.json:
        print(json.dumps({"deployed": a.deployed, "main": a.main, "items": rows}, indent=1))
        return 0
    print(f"deployed={a.deployed}  main={a.main}")
    for r in rows:
        print(f"{r['item']:<14} {r['verdict']:<20} {r.get('state', ''):<7} {(r.get('sha') or '')[:9]}  {r.get('title', r.get('note', ''))[:80]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
