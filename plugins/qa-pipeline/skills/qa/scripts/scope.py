#!/usr/bin/env python3
"""Collect the change set of a PR, branch or commit range, and the neighbours a tester must read.

    python3 scope.py --repo acme/chat-app --pr 314 [--pr 316] --clone ~/src/chat-app --out RUN/scope
    python3 scope.py --repo acme/chat-app --branch fix/quota-locale --base main --clone ~/src/chat-app --out RUN/scope
    python3 scope.py --repo acme/chat-app --range a1b2c3d..origin/main --clone ~/src/chat-app --out RUN/scope

Writes scope.json and scope.md: commits and PRs, files by kind, source changed without tests, open PRs and recently
active branches touching the same files, PRs merged recently on the same paths, issues the change claims to fix, and
build-vs-test configuration divergences in JS/TS workspaces (hints, not verdicts).

Read-only: runs `git fetch` and reads refs; never checks out, resets or commits. Needs git and an authenticated gh.
--clone is optional for --pr (files come from GitHub) and required for --branch, --range and the parity check.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

KINDS: list[tuple[str, str]] = [
    ("tests", r"(^|/)(__tests__|tests?|spec|e2e|playwright)(/|$)|\.(test|spec)\.[cm]?[jt]sx?$|(^|/)test_[^/]+\.py$|_test\.(py|go)$|(^|/)conftest\.py$"),
    ("ci/deploy", r"^\.github/|(^|/)(Dockerfile[^/]*|docker-compose[^/]*\.ya?ml|helm|charts|k8s|deploy|infra|terraform|sst\.config\.[jt]s)(/|$)|\.tf$"),
    ("config/build", r"(^|/)(vite|vitest|jest|webpack|rollup|babel|tsconfig|eslint|prettier|tailwind|postcss|turbo|playwright)[^/]*\.(c?js|mjs|ts|json|cjs)$|(^|/)(package\.json|pyproject\.toml|setup\.cfg|\.env[^/]*|.*\.ya?ml)$"),
    ("lockfile", r"(^|/)(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|bun\.lockb?|uv\.lock|poetry\.lock|requirements[^/]*\.txt)$"),
    ("migration", r"(^|/)(migrations?|alembic|versions)(/|$)|\.sql$"),
    ("docs", r"\.(md|mdx|rst|txt)$|(^|/)docs?/"),
    ("locale", r"(^|/)locales?/"),
    ("shared contract", r"(^|/)packages/(shared|types|contracts?)/|(^|/)(schemas?|contracts?|types)/|openapi|\.proto$"),
    ("api/backend", r"(^|/)(api|server|backend[^/]*|routes?|controllers?|endpoints?|services?|handlers?|middleware|workers?|jobs?)/|\.py$|\.go$"),
    ("ui/frontend", r"(^|/)(client|frontend[^/]*|web|ui|components?|pages|app|hooks|store)/|\.(tsx|jsx|vue|svelte|css|scss)$"),
]
TEST_RE = re.compile(KINDS[0][1])
SOURCE_KINDS = {"api/backend", "ui/frontend", "shared contract", "other"}
FIXES_RE = re.compile(r"\b(?:fix(?:es|ed)?|close[sd]?|resolve[sd]?)\s+((?:[\w.-]+/[\w.-]+)?#\d+)", re.I)


def run(cmd: list[str], cwd: str | None = None, check: bool = True) -> str:
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:4])}…: {r.stderr.strip()[:300]}")
    return r.stdout


def gh_json(args: list[str], warnings: list[str], default=None):
    try:
        out = run(["gh", *args])
        return json.loads(out) if out.strip() else default
    except (RuntimeError, json.JSONDecodeError) as e:
        warnings.append(f"gh {' '.join(args[:3])}: {e}")
        return default


def kind_of(path: str, shared_contract_dirs: tuple[str, ...] = ()) -> str:
    for name, pattern in KINDS:
        if re.search(pattern, path) or (name == "shared contract" and path.startswith(shared_contract_dirs)):
            return name
    return "other"


def pr_details(repo: str, n: int, warnings: list[str]) -> dict | None:
    fields = "number,title,author,state,url,baseRefName,headRefName,headRefOid,mergedAt,mergeCommit,files,commits,body,reviewDecision"
    pr = gh_json(["pr", "view", str(n), "-R", repo, "--json", fields], warnings)
    if not pr:
        return None
    return {
        "number": pr["number"], "title": pr["title"], "author": (pr.get("author") or {}).get("login"),
        "state": pr["state"], "url": pr["url"], "base": pr["baseRefName"], "head": pr["headRefName"],
        "head_sha": pr["headRefOid"], "merged_at": pr.get("mergedAt"),
        "merge_commit": (pr.get("mergeCommit") or {}).get("oid"), "review": pr.get("reviewDecision") or "none",
        "files": [{"path": f["path"], "additions": f["additions"], "deletions": f["deletions"]} for f in pr.get("files", [])],
        "commits": [{"sha": c["oid"], "message": c["messageHeadline"],
                     "author": ", ".join(a.get("login") or a.get("name", "") for a in c.get("authors", []))}
                    for c in pr.get("commits", [])],
        "claims_to_fix": sorted(set(FIXES_RE.findall(pr.get("body") or ""))),
    }


def git_range_changes(clone: str, base: str, head: str, three_dot: bool) -> tuple[list[dict], list[dict]]:
    spec = f"{base}...{head}" if three_dot else f"{base}..{head}"
    log = run(["git", "log", "--no-merges", "--format=%H%x09%an%x09%s", spec], cwd=clone)
    commits = [dict(zip(("sha", "author", "message"), line.split("\t", 2))) for line in log.splitlines() if line]
    diff_spec = [f"{base}...{head}"] if three_dot else [base, head]
    numstat = run(["git", "diff", "--numstat", *diff_spec], cwd=clone)
    files = []
    for line in numstat.splitlines():
        add, dele, path = line.split("\t", 2)
        if " => " in path:
            path = re.sub(r"\{[^}]* => ([^}]*)\}", r"\1", path).replace("//", "/")
            path = path.split(" => ")[-1]
        files.append({"path": path, "additions": int(add) if add.isdigit() else 0,
                      "deletions": int(dele) if dele.isdigit() else 0})
    return commits, files


def prs_for_commits(repo: str, commits: list[dict], warnings: list[str]) -> dict[int, dict]:
    def one(sha: str):
        return gh_json(["api", f"repos/{repo}/commits/{sha}/pulls", "--jq",
                        "[.[] | {number, title, url: .html_url, author: .user.login, state, merged_at}]"], warnings, [])
    found: dict[int, dict] = {}
    with ThreadPoolExecutor(8) as pool:
        for commit, prs in zip(commits[:150], pool.map(lambda c: one(c["sha"]), commits[:150])):
            for p in prs or []:
                entry = found.setdefault(p["number"], {**p, "commits": []})
                entry["commits"].append(commit["sha"][:9])
    if len(commits) > 150:
        warnings.append(f"only the first 150 of {len(commits)} commits were mapped to PRs")
    return found


def untested_sources(files: list[dict]) -> list[str]:
    tests = [f["path"] for f in files if f["kind"] == "tests"]
    stems = {re.sub(r"(\.(test|spec))?\.[^.]+$", "", Path(t).name).removeprefix("test_") for t in tests}
    dirs = {str(Path(t).parent).replace("/__tests__", "") for t in tests}
    out = []
    for f in files:
        if f["kind"] not in SOURCE_KINDS or f["path"].endswith((".md", ".json")):
            continue
        stem = re.sub(r"\.[^.]+$", "", Path(f["path"]).name)
        if stem not in stems and str(Path(f["path"]).parent) not in dirs:
            out.append(f["path"])
    return out


def overlapping_open_prs(repo: str, paths: set[str], exclude: set[int], warnings: list[str], limit: int) -> list[dict]:
    prs = gh_json(["pr", "list", "-R", repo, "--state", "open", "--limit", str(limit),
                   "--json", "number,title,author,headRefName,baseRefName,isDraft,updatedAt,url,files"], warnings, [])
    out = []
    for p in prs or []:
        if p["number"] in exclude:
            continue
        shared = sorted(paths & {f["path"] for f in p.get("files") or []})
        if shared:
            out.append({"number": p["number"], "title": p["title"], "author": (p.get("author") or {}).get("login"),
                        "head": p["headRefName"], "base": p["baseRefName"], "draft": p["isDraft"],
                        "updated": p["updatedAt"][:10], "url": p["url"], "shared_files": shared})
    return sorted(out, key=lambda p: -len(p["shared_files"]))


def recent_merged_prs(repo: str, paths: set[str], exclude: set[int], days: int, warnings: list[str]) -> list[dict]:
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    prs = gh_json(["pr", "list", "-R", repo, "--state", "merged", "--search", f"merged:>={since}", "--limit", "200",
                   "--json", "number,title,author,mergedAt,url,files,baseRefName"], warnings, [])
    out = []
    for p in prs or []:
        if p["number"] in exclude:
            continue
        shared = sorted(paths & {f["path"] for f in p.get("files") or []})
        if shared:
            out.append({"number": p["number"], "title": p["title"], "author": (p.get("author") or {}).get("login"),
                        "merged": p["mergedAt"][:16].replace("T", " "), "base": p["baseRefName"], "url": p["url"],
                        "shared_files": shared})
    return sorted(out, key=lambda p: p["merged"], reverse=True)


def active_branches(clone: str, base: str, paths: set[str], skip_heads: set[str], days: int, cap: int) -> list[dict]:
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)
    refs = run(["git", "for-each-ref", "refs/remotes/origin", "--sort=-committerdate",
                "--format=%(refname:short)\t%(committerdate:iso8601-strict)\t%(authorname)"], cwd=clone)
    out = []
    for line in refs.splitlines():
        ref, when, author = line.split("\t")
        name = ref.removeprefix("origin/")
        if name in ("HEAD", base) or name in skip_heads or ref == "origin":
            continue
        if dt.datetime.fromisoformat(when) < since or len(out) >= cap:
            break
        try:
            changed = set(run(["git", "diff", "--name-only", f"origin/{base}...{ref}"], cwd=clone).split())
        except RuntimeError:
            continue
        shared = sorted(paths & changed)
        if shared:
            out.append({"branch": name, "last_commit": when[:10], "author": author, "shared_files": shared})
    return out


ALIAS_BLOCK = re.compile(r"alias\s*:\s*(\{.*?\n\s*\}|\[.*?\n\s*\])", re.S)
QUOTED_KEY = re.compile(r"['\"]([@\w./-]+)['\"]\s*:")
DEFINE_BLOCK = re.compile(r"define\s*:\s*\{(.*?)\n\s*\}", re.S)
MAPPER_BLOCK = re.compile(r"moduleNameMapper\s*:\s*\{(.*?)\n\s*\}", re.S)


def parity_hints(clone: str, ref: str) -> list[dict]:
    """Bundler aliases with no matching Jest/Vitest mapping in the same workspace: tests resolve a different module."""
    tree = run(["git", "ls-tree", "-r", "--name-only", ref], cwd=clone).splitlines()
    configs: dict[str, dict[str, list[str]]] = defaultdict(lambda: {"bundler": [], "test": []})
    for path in tree:
        name = Path(path).name
        if "node_modules" in path:
            continue
        if re.match(r"(vite|webpack|rollup)\.config\.[cm]?[jt]s$", name):
            configs[str(Path(path).parent)]["bundler"].append(path)
        elif re.match(r"(jest|vitest)\.config\.[cm]?[jt]s$", name):
            configs[str(Path(path).parent)]["test"].append(path)
    hints = []
    for workspace, found in sorted(configs.items()):
        if not found["bundler"]:
            continue
        test_text = "".join(run(["git", "show", f"{ref}:{p}"], cwd=clone, check=False) for p in found["test"])
        uses_vite_for_tests = any("vitest" in p for p in found["test"])
        for cfg in found["bundler"]:
            text = run(["git", "show", f"{ref}:{cfg}"], cwd=clone, check=False)
            aliases = {k for block in ALIAS_BLOCK.findall(text) for k in QUOTED_KEY.findall(block)}
            aliases |= set(re.findall(r"find\s*:\s*['\"]([@\w./-]+)['\"]", text))
            defines = {k for block in DEFINE_BLOCK.findall(text) for k in re.findall(r"['\"]?([\w.]+)['\"]?\s*:", block)}
            mapped = set(re.findall(r"['\"]\^?([@\w./-]+?)\$?['\"]\s*:", "".join(MAPPER_BLOCK.findall(test_text))))
            for alias in sorted(aliases):
                if alias.startswith(("~", "$", "@/")) or alias in mapped or (uses_vite_for_tests and not found["test"]):
                    continue
                if any(alias in m or m in alias for m in mapped if len(m) > 2):
                    continue
                hints.append({"workspace": workspace or ".", "config": cfg, "kind": "alias",
                              "name": alias, "test_configs": found["test"] or ["(none)"],
                              "why": "the build resolves this import to something else; tests resolve the original"})
            for define in sorted(defines):
                if define and define not in test_text:
                    hints.append({"workspace": workspace or ".", "config": cfg, "kind": "define", "name": define,
                                  "test_configs": found["test"] or ["(none)"],
                                  "why": "compile-time constant set in the build, absent from test config"})
    return hints


def md_table(rows: list[list[str]], head: list[str]) -> str:
    if not rows:
        return "_none_\n"
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def write_md(scope: dict, path: Path) -> None:
    s = [f"# Scope: {scope['target']}", "", f"Generated {scope['generated']} from `{scope['repo']}`. "
         "Kinds are path-based hints; the blast radius is your reading, not this file.", ""]
    s += ["## Pull requests in the change set", md_table(
        [[f"#{p['number']}", p["title"], p.get("author") or "", p.get("state", ""), (p.get("merged_at") or "")[:16],
          p.get("review", ""), ", ".join(p.get("claims_to_fix", []))] for p in scope["prs"]],
        ["PR", "title", "author", "state", "merged", "review", "claims to fix"])]
    s += [f"## Commits ({len(scope['commits'])})", md_table(
        [[c["sha"][:9], c.get("author", ""), c.get("message", "")] for c in scope["commits"][:200]],
        ["sha", "author", "message"])]
    by_kind = defaultdict(list)
    for f in scope["files"]:
        by_kind[f["kind"]].append(f)
    s += [f"## Files by kind ({len(scope['files'])})"]
    for kind in sorted(by_kind, key=lambda k: -len(by_kind[k])):
        s += [f"### {kind} ({len(by_kind[kind])})", md_table(
            [[f"`{f['path']}`", f"+{f['additions']} −{f['deletions']}"] for f in by_kind[kind]], ["file", "lines"])]
    s += ["## Source changed with no test changed beside it",
          md_table([[f"`{p}`"] for p in scope["untested_sources"]], ["file"])]
    s += ["## Build vs test configuration divergences (parity hints)", md_table(
        [[h["workspace"], h["kind"], f"`{h['name']}`", f"`{h['config']}`", ", ".join(h["test_configs"]), h["why"]]
         for h in scope["parity_hints"]], ["workspace", "kind", "name", "build config", "test config", "why it matters"])]
    s += ["## Open PRs touching the same files", md_table(
        [[f"#{p['number']}", p["title"], p.get("author") or "", f"{p['head']} → {p['base']}", "draft" if p["draft"] else "",
          p["updated"], ", ".join(f"`{x}`" for x in p["shared_files"][:6]) + (" …" if len(p["shared_files"]) > 6 else "")]
         for p in scope["open_prs_overlapping"]], ["PR", "title", "author", "branches", "", "updated", "shared files"])]
    s += [f"## PRs merged in the last {scope['days']} days on the same files", md_table(
        [[f"#{p['number']}", p["title"], p.get("author") or "", p["merged"], p["base"],
          ", ".join(f"`{x}`" for x in p["shared_files"][:6])] for p in scope["recent_merged_overlapping"]],
        ["PR", "title", "author", "merged", "base", "shared files"])]
    s += ["## Active branches without an open PR touching the same files", md_table(
        [[b["branch"], b["author"], b["last_commit"], ", ".join(f"`{x}`" for x in b["shared_files"][:6])]
         for b in scope["active_branches_overlapping"]], ["branch", "author", "last commit", "shared files"])]
    if scope["warnings"]:
        s += ["## Warnings", *[f"- {w}" for w in scope["warnings"]], ""]
    path.write_text("\n".join(s))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="owner/name, e.g. acme/chat-app")
    ap.add_argument("--pr", type=int, action="append", default=[], help="PR number (repeatable)")
    ap.add_argument("--branch", help="branch to compare against --base")
    ap.add_argument("--range", dest="rng", help="commit range A..B (e.g. <deployed sha>..origin/main)")
    ap.add_argument("--base", default="main", help="base branch (default main)")
    ap.add_argument("--clone", help="local clone of the repo (read-only use)")
    ap.add_argument("--out", required=True, help="output folder for scope.json and scope.md")
    ap.add_argument("--days", type=int, default=14, help="window for recently merged PRs (default 14)")
    ap.add_argument("--branch-days", type=int, default=30, help="window for active branches (default 30)")
    ap.add_argument("--max-open-prs", type=int, default=150)
    ap.add_argument("--shared-contract-dir", action="append", default=[], metavar="DIR",
                    help="classify source under this repository-relative directory as shared contracts (repeatable)")
    a = ap.parse_args()
    if not (a.pr or a.branch or a.rng):
        ap.error("give --pr, --branch or --range")
    if (a.branch or a.rng) and not a.clone:
        ap.error("--branch and --range need --clone")

    warnings: list[str] = []
    if a.clone:
        run(["git", "fetch", "--quiet", "--prune", "origin"], cwd=a.clone)

    prs, commits, files_by_path = [], [], {}
    for n in a.pr:
        d = pr_details(a.repo, n, warnings)
        if d:
            prs.append(d)
            commits += d["commits"]
            for f in d["files"]:
                files_by_path.setdefault(f["path"], dict(f))
    if a.branch or a.rng:
        if a.branch:
            base, head, three = f"origin/{a.base}", f"origin/{a.branch}", True
        else:
            base, head = a.rng.split("..", 1)
            three = False
        c, f = git_range_changes(a.clone, base, head, three)
        commits += c
        for x in f:
            files_by_path.setdefault(x["path"], x)
        for p in prs_for_commits(a.repo, c, warnings).values():
            if p["number"] not in {q["number"] for q in prs}:
                d = pr_details(a.repo, p["number"], warnings)
                prs.append(d or {**p, "files": [], "commits": [], "claims_to_fix": []})

    shared_contract_dirs = tuple(f"{Path(d).as_posix()}/" for d in a.shared_contract_dir)
    files = sorted(({**f, "kind": kind_of(f["path"], shared_contract_dirs)} for f in files_by_path.values()),
                   key=lambda f: f["path"])
    paths = {f["path"] for f in files}
    mine = {p["number"] for p in prs}
    heads = {p.get("head") for p in prs if p.get("head")}
    open_prs = overlapping_open_prs(a.repo, paths, mine, warnings, a.max_open_prs)
    heads |= {p["head"] for p in open_prs}
    scope = {
        "repo": a.repo, "generated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "days": a.days,
        "target": ", ".join([*(f"#{n}" for n in a.pr), *([a.branch] if a.branch else []), *([a.rng] if a.rng else [])]),
        "prs": prs, "commits": commits, "files": files,
        "untested_sources": untested_sources(files),
        "parity_hints": parity_hints(a.clone, f"origin/{a.base}") if a.clone else [],
        "open_prs_overlapping": open_prs,
        "recent_merged_overlapping": recent_merged_prs(a.repo, paths, mine, a.days, warnings),
        "active_branches_overlapping": active_branches(a.clone, a.base, paths, heads, a.branch_days, 200) if a.clone else [],
        "warnings": warnings,
    }
    if not a.clone:
        warnings.append("no --clone: parity hints and active branches skipped")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "scope.json").write_text(json.dumps(scope, indent=1))
    write_md(scope, out / "scope.md")
    print(f"{out}/scope.md: {len(prs)} PR(s), {len(commits)} commit(s), {len(files)} file(s), "
          f"{len(scope['parity_hints'])} parity hint(s), {len(open_prs)} overlapping open PR(s), "
          f"{len(scope['recent_merged_overlapping'])} recent merged PR(s) on the same files, "
          f"{len(scope['active_branches_overlapping'])} active branch(es), {len(warnings)} warning(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
