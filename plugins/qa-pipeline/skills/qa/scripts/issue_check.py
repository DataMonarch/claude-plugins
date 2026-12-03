#!/usr/bin/env python3
r"""Gate an issue body before it is filed or appended: refuse it unless a developer could verify the fix from it alone.

    python3 issue_check.py body.md --repo acme/chat-app
    python3 issue_check.py body.md --repo acme/chat-app --require-layer-line --layer-names billing,accounts \
        --create --title "…" --searched "terms you passed to dupes.py"
    python3 issue_check.py append.md --repo acme/chat-app --update 46 \
        --searched "terms you passed to dupes.py"

Checks: a cause (`path:line`, or what was ruled out); a '## How to verify' section with environment, account/role, steps,
test data, pass criteria and what failure looks like; no local paths (home folders, /tmp, worktrees) outside the
"Failure looks like" part; GitHub's body size limit. Layer and label rules can be enabled with flags.
Exit status 1 with the gaps listed; nothing is sent to GitHub unless every check passes.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile

GITHUB_LIMIT = 65536
SAFE_LIMIT = 64000
PARTS = {
    "environment": [r"environment"],
    "account or role": [r"account", r"\brole\b"],
    "steps": [r"\bsteps?\b"],
    "test data": [r"test data", r"\bdata\b", r"request body", r"prompt"],
    "pass criteria": [r"pass(?: criteria)?\b", r"expected"],
    "failure looks like": [r"failure", r"fails? (?:if|when)"],
}
CODE_REF = re.compile(r"[\w./-]+\.(?:py|tsx?|jsx?|mjs|cjs|go|ya?ml|json|toml|sql|sh|md|cfg|ini|css)\b`?(?::L?\d+|#L\d+)")
RULED_OUT = re.compile(r"ruled out|could not (?:be )?pin|not pinned", re.I)
LOCAL_PATH = re.compile(
    r"(?<![\w.])(?:(?:/(?:home|Users|tmp)|~)/[\w.-]+|[A-Za-z]:[\\/]+Users\b|"
    r"\.[\w.-]+/worktrees\b|/worktrees/|/wt-[\w-]+/)"
)
VERIFY_SECTION = re.compile(
    r"^ {0,3}##[ \t]+How to verify(?:[ \t]+#+)?[ \t]*\r?$(.*?)(?=^ {0,3}#{1,2}[ \t]|\Z)",
    re.I | re.M | re.S,
)
FAILURE_PART = re.compile(
    r"^[ \t]*(?:(?:#{1,6}|[-*])[ \t]+)?\*{0,2}failure looks like\b[^\n]*.*?"
    r"(?=\n[ \t]*(?:\*\*[^\n]+\*\*|#+[ \t]|automated check[ \t]*:)|\Z)",
    re.I | re.M | re.S,
)
DEFAULT_LAYERS = "code,api,ui,browser,frontend,backend,both layers,infra,ci"


def opens_with_layer(first_line: str, layers: list[str]) -> bool:
    head = first_line.strip().lstrip("*_ ").lower()
    return any(re.match(re.escape(layer) + r"\b", head) for layer in layers)


def gaps_in(body: str, labels: list[str], required_labels: set[str], require_layer_line: bool,
            layers: list[str] | None = None) -> list[str]:
    gaps = []
    if not (CODE_REF.search(body) or RULED_OUT.search(body)):
        gaps.append("no cause: name `path:line` at a sha, or say what was ruled out and what remains probable")
    verification = VERIFY_SECTION.search(body)
    if not verification:
        gaps.append("no '## How to verify' section")
    else:
        section = verification[1]
        for part, patterns in PARTS.items():
            if not any(re.search(p, section, re.I) for p in patterns):
                gaps.append(f"How to verify lacks {part}")
    runnable = VERIFY_SECTION.sub(lambda match: FAILURE_PART.sub("", match[0]), body)
    local = sorted(set(LOCAL_PATH.findall(runnable)))
    if local:
        gaps.append(f"body points at local paths ({', '.join(local[:4])}): inline the content, a generator "
                    "or a GitHub link; local provenance belongs under 'Failure looks like'")
    if len(body.encode()) > SAFE_LIMIT:
        gaps.append(f"body is {len(body.encode())} bytes; GitHub allows {GITHUB_LIMIT}")
    if required_labels and len(required_labels & {label.strip().lower() for label in labels}) != 1:
        gaps.append(f"issue must carry exactly one of these labels ({', '.join(sorted(required_labels))})")
    layers = layers or [x.strip().lower() for x in DEFAULT_LAYERS.split(",")]
    if require_layer_line and not opens_with_layer(body.lstrip().split("\n", 1)[0], layers):
        gaps.append(f"first line must open with the layer ({', '.join(layers)}), e.g. '{layers[0].capitalize()}.'")
    return gaps


def gh(*args: str, input_text: str | None = None) -> str:
    r = subprocess.run(["gh", *args], capture_output=True, text=True, input=input_text)
    if r.returncode != 0:
        sys.exit(f"gh {' '.join(args[:3])} failed: {r.stderr.strip()[:300]}")
    return r.stdout


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("body", help="markdown file: a new issue body, or the text to append with --update")
    ap.add_argument("--repo", required=True, help="owner/name")
    ap.add_argument("--labels", default="", help="comma-separated labels for a new issue")
    ap.add_argument("--require-one-of-labels", metavar="LABELS",
                    help="require exactly one of the given comma-separated labels")
    ap.add_argument("--require-layer-line", action="store_true",
                    help="require the first line of the body to open with the affected layer")
    ap.add_argument("--layer-names", metavar="NAMES", default=DEFAULT_LAYERS,
                    help=f"comma-separated layer names --require-layer-line accepts (default: {DEFAULT_LAYERS})")
    ap.add_argument("--create", action="store_true", help="file the issue if every check passes")
    ap.add_argument("--title", help="issue title (with --create)")
    ap.add_argument("--searched", help="the duplicate search you ran (required with --create or --update)")
    ap.add_argument("--update", type=int, help="append the body to this issue if the combined body passes")
    a = ap.parse_args()
    labels = [x.strip() for x in a.labels.split(",") if x.strip()]
    required_labels = {label.strip().lower() for label in (a.require_one_of_labels or "").split(",") if label.strip()}
    if a.require_one_of_labels is not None and not required_labels:
        ap.error("--require-one-of-labels needs at least one label")
    text = open(a.body, encoding="utf-8").read()
    if a.update:
        current = gh("issue", "view", str(a.update), "-R", a.repo, "--json", "body", "-q", ".body")
        combined = current.rstrip() + "\n\n" + text.strip() + "\n"
        if required_labels:
            labels = gh("issue", "view", str(a.update), "-R", a.repo, "--json", "labels", "-q", ".labels[].name").splitlines()
    else:
        combined = text
    layers = [x.strip().lower() for x in a.layer_names.split(",") if x.strip()]
    gaps = gaps_in(combined, labels, required_labels, a.require_layer_line, layers)
    for g in gaps:
        print(f"GAP  {g}")
    if gaps:
        print(f"{len(gaps)} gap(s): not filed")
        return 1
    print("ok: body meets the bar")
    if (a.create or a.update) and not a.searched:
        sys.exit("refusing to file: pass --searched with the duplicate search you ran (scripts/dupes.py)")
    if a.create:
        if not a.title:
            sys.exit("--create needs --title")
        args = ["issue", "create", "-R", a.repo, "--title", a.title, "--body-file", a.body]
        for lb in labels:
            args += ["--label", lb]
        print(gh(*args).strip())
    elif a.update:
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
            f.write(combined)
        gh("issue", "edit", str(a.update), "-R", a.repo, "--body-file", f.name)
        print(f"appended to {a.repo}#{a.update}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
