#!/usr/bin/env python3
"""Render findings.json (see references/report.md) as one self-contained, visual-first HTML page.

    python3 report.py [--owner OWNER] RUN/findings.json RUN/report.html

Use full URLs or owner/repo#number references for clickable links. With --owner (or the QA_PIPELINE_OWNER environment
variable), a bare repo#number reference links to OWNER/repo too.

Sections, figures first: KPI tiles, layer x result heatmap, journey grid, findings table (severity, verdict, layer,
issue/PR links; cause and summary collapsed), not tested, environment pins. Inline CSS with its own light and dark
theme, so it reads the same in a browser tab or inside a viewer that supplies its own variables. No external assets.
"""
from __future__ import annotations

import html
import json
import os
import sys
from collections import Counter
from pathlib import Path

RESULTS = ["pass", "fail", "blocked", "not_run"]
LAYERS = ["code", "api", "ui", "browser"]
SEVERITIES = ["critical", "high", "medium", "low"]
VERDICTS = {
    "deployed_defect": "deployed defect", "built_not_deployed": "built, not deployed", "not_built": "not built",
    "v1_retired": "retired version", "client_env": "client env", "on_hold": "on hold",
}
ACTIONS = {"new": "new issue", "extend": "extended", "link_pr": "PR linked", "reopen": "reopened", "none": "not filed"}

CSS = """
html{--qa-bg:#fbfbfa;--qa-fg:#1d1d1b;--qa-muted:#6b6b66;--qa-card:#fff;--qa-border:#e3e2dd;--qa-pass:#2f8f5b;--qa-fail:#c4372d;
--qa-blocked:#c98a12;--qa-not_run:#8c8c86;--qa-critical:#8e1b14;--qa-high:#c4372d;--qa-medium:#c98a12;--qa-low:#6f7f8f;--qa-chip:#f1f0ec;
--qa-font-sans:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--qa-link:#2459b8;color-scheme:light dark}
@media (prefers-color-scheme:dark){html{--qa-bg:#161615;--qa-fg:#ecebe6;--qa-muted:#a3a29c;--qa-card:#1f1f1d;--qa-border:#34332f;
--qa-chip:#2a2a27;--qa-link:#86aef0;--qa-pass:#4fb67f;--qa-fail:#e2625a;--qa-blocked:#e0a83a;--qa-not_run:#8c8c86;--qa-critical:#ff7b72;
--qa-high:#e2625a;--qa-medium:#e0a83a;--qa-low:#94a3b2}}
body{margin:0;background:var(--qa-bg);color:var(--qa-fg);font:14px/1.45 var(--qa-font-sans)}
main{max-width:1120px;margin:0 auto;padding:28px 24px 64px}
h1{font-size:22px;margin:0 0 4px}h2{font-size:16px;margin:32px 0 10px}
.sub{color:var(--qa-muted);margin:0 0 18px}
a{color:var(--qa-link)}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.tile{background:var(--qa-card);border:1px solid var(--qa-border);border-radius:10px;padding:12px 14px}
.tile b{display:block;font-size:24px;line-height:1.2}.tile span{color:var(--qa-muted);font-size:12px}
.bar{display:flex;height:6px;border-radius:3px;overflow:hidden;margin-top:8px;background:var(--qa-chip)}
.bar i{display:block}
table{width:100%;border-collapse:collapse;background:var(--qa-card);border:1px solid var(--qa-border);border-radius:10px;overflow:hidden}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--qa-border);vertical-align:top}
th{font-size:12px;color:var(--qa-muted);font-weight:600}
tr:last-child td{border-bottom:0}
.heat td{text-align:center;font-weight:600}.heat td:first-child{text-align:left;font-weight:400}
.chip{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;background:var(--qa-chip);white-space:nowrap}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;vertical-align:baseline}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px}
.j{background:var(--qa-card);border:1px solid var(--qa-border);border-left:5px solid var(--qa-not_run);border-radius:10px;padding:10px 12px}
.j small{color:var(--qa-muted)}
details summary{cursor:pointer;color:var(--qa-muted)}
details p{margin:6px 0}
code{font-size:12px;background:var(--qa-chip);padding:1px 4px;border-radius:4px;word-break:break-all}
.muted{color:var(--qa-muted)}
td,th{overflow-wrap:anywhere}
.status th{overflow-wrap:normal;word-break:keep-all}.status td{text-align:center;font-weight:600;font-size:16px}.status td.l,.status td.n{text-align:left;font-weight:400;font-size:14px}
.mk-done{background:color-mix(in srgb,var(--qa-pass) 30%,transparent)}.mk-part{background:color-mix(in srgb,var(--qa-blocked) 35%,transparent)}
.mk-no{background:color-mix(in srgb,var(--qa-fail) 22%,transparent)}.mk-blocked{background:color-mix(in srgb,var(--qa-blocked) 60%,transparent)}
.half{display:inline-block;width:.8em;height:.8em;border-radius:50%;border:2px solid currentColor;background:linear-gradient(90deg,currentColor 50%,transparent 50%);vertical-align:-.1em}
.legend{display:flex;flex-wrap:wrap;gap:6px 14px;margin:6px 0 10px;color:var(--qa-muted);font-size:12px}
.legend b{display:inline-block;min-width:20px;text-align:center;border-radius:4px;margin-right:4px}
@media (max-width:560px){main{padding:20px 12px 36px}th,td{padding:6px}.chip{white-space:normal}.tile b{font-size:20px}}
"""


def esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


OWNER = os.environ.get("QA_PIPELINE_OWNER", "")


def link(ref: str | None) -> str:
    if not ref:
        return ""
    if ref.startswith("http"):
        parts = ref.rstrip("/").split("/")
        label = f"{parts[4]}#{parts[6]}" if "github.com" in ref and len(parts) >= 7 else parts[-1]
        return f'<a href="{esc(ref)}">{esc(label)}</a>'
    if "#" in ref:
        repo, n = ref.split("#", 1)
        if "/" not in repo and OWNER and repo:
            repo = f"{OWNER}/{repo}"
        if "/" in repo and n.isdigit():
            return f'<a href="https://github.com/{esc(repo)}/issues/{esc(n)}">{esc(ref)}</a>'
    return esc(ref)


def colour(value: str) -> str:
    return f"var(--qa-{value})" if value in RESULTS + SEVERITIES else "var(--qa-not_run)"


def heat_cell(n: int, total: int, result: str) -> str:
    if not n:
        return '<td class="muted">·</td>'
    alpha = 0.18 + 0.62 * (n / total if total else 0)
    return (f'<td style="background:color-mix(in srgb,{colour(result)} {alpha * 100:.0f}%,transparent)">{n}</td>')


def tiles(d: dict) -> str:
    journeys, cases, findings = d.get("journeys", []), d.get("cases", []), d.get("findings", [])
    jc = Counter(j.get("result", "not_run") for j in journeys)
    cc = Counter(c.get("result", "not_run") for c in cases)
    sc = Counter(f.get("severity", "low") for f in findings)
    ac = Counter(f.get("issue_action", "none") for f in findings)

    def bar(counter: Counter, keys: list[str]) -> str:
        total = sum(counter.values()) or 1
        return '<div class="bar">' + "".join(
            f'<i style="width:{counter[k] / total * 100:.1f}%;background:{colour(k)}"></i>' for k in keys) + "</div>"

    out = [
        f'<div class="tile"><b>{esc(h.get("value"))}</b><span>{esc(h.get("label"))}</span></div>'
        for h in d.get("headline", [])
    ] + [
        f'<div class="tile"><b>{jc["pass"]}/{len(journeys)}</b><span>journeys passed</span>{bar(jc, RESULTS)}</div>',
        f'<div class="tile"><b>{cc["pass"]}/{len(cases)}</b><span>cases passed · {cc["fail"]} failed · '
        f'{cc["blocked"]} blocked · {cc["not_run"]} not run</span>{bar(cc, RESULTS)}</div>',
        f'<div class="tile"><b>{len(findings)}</b><span>findings · {sc["critical"]} critical · {sc["high"]} high</span>'
        f'{bar(sc, SEVERITIES)}</div>',
        f'<div class="tile"><b>{ac["new"]} new · {ac["extend"]} extended</b><span>issues · {ac["link_pr"]} PR linked · '
        f'{ac["none"]} not filed</span></div>',
    ]
    budget = d.get("budget") or {}
    if budget:
        out.append(f'<div class="tile"><b>${budget.get("spent_usd", 0):.2f}</b><span>spent of '
                   f'${budget.get("cap_usd", 0):.2f} cap</span></div>')
    return '<div class="tiles">' + "".join(out) + "</div>"


def heatmap(cases: list[dict]) -> str:
    rows = []
    for layer in LAYERS + sorted({c.get("layer", "") for c in cases} - set(LAYERS) - {""}):
        mine = [c for c in cases if c.get("layer") == layer]
        if not mine and layer not in LAYERS:
            continue
        counts = Counter(c.get("result", "not_run") for c in mine)
        rows.append(f"<tr><td>{esc(layer)}</td>" + "".join(heat_cell(counts[r], len(mine), r) for r in RESULTS) +
                    f'<td class="muted">{len(mine)}</td></tr>')
    head = "".join(f'<th><span class="dot" style="background:{colour(r)}"></span>{r.replace("_", " ")}</th>' for r in RESULTS)
    return f'<table class="heat"><tr><th>layer</th>{head}<th>total</th></tr>{"".join(rows)}</table>'


def journeys(js: list[dict]) -> str:
    if not js:
        return '<p class="muted">No journeys recorded.</p>'
    cards = []
    for j in js:
        meta = " · ".join(x for x in [j.get("persona", ""),
                                      f'{j["clicks"]} click{"" if j["clicks"] == 1 else "s"}' if j.get("clicks") is not None else "",
                                      f'{j["waits"]} wait{"" if j["waits"] == 1 else "s"}' if j.get("waits") is not None else ""] if x)
        cards.append(f'<div class="j" style="border-left-color:{colour(j.get("result", "not_run"))}">'
                     f'<b>{esc(j.get("id"))}</b> {esc(j.get("title"))}<br><small>{esc(meta)} · '
                     f'{esc(j.get("result", "not_run").replace("_", " "))}</small>'
                     + (f'<br><small>{esc(j["note"])}</small>' if j.get("note") else "") + "</div>")
    return '<div class="grid">' + "".join(cards) + "</div>"


def findings_table(fs: list[dict]) -> str:
    if not fs:
        return '<p class="muted">No findings.</p>'
    order = {s: i for i, s in enumerate(SEVERITIES)}
    vorder = {v: i for i, v in enumerate(VERDICTS)}
    rows = []
    for f in sorted(fs, key=lambda f: (order.get(f.get("severity"), 9), vorder.get(f.get("verdict"), 9))):
        sev = f.get("severity", "low")
        detail = "".join(f"<p><b>{k}:</b> {v}</p>" for k, v in [
            ("Summary", esc(f.get("summary"))), ("Cause", f'<code>{esc(f.get("cause"))}</code>' if f.get("cause") else ""),
            ("Introduced by", link(f.get("introduced_by"))), ("Cases", esc(", ".join(f.get("cases", []))))] if v)
        rows.append(
            f'<tr><td><span class="chip" style="color:{colour(sev)}"><span class="dot" style="background:{colour(sev)}">'
            f'</span>{esc(sev)}</span></td>'
            f'<td><b>{esc(f.get("id"))}</b> {esc(f.get("title"))}'
            + (f"<details><summary>details</summary>{detail}</details>" if detail else "") + "</td>"
            f'<td><span class="chip">{esc(VERDICTS.get(f.get("verdict"), f.get("verdict", "")))}</span></td>'
            f'<td><span class="chip">{esc(f.get("layer", ""))}</span></td>'
            f'<td>{link(f.get("issue"))}<br><small class="muted">{esc(ACTIONS.get(f.get("issue_action"), ""))}</small></td>'
            f'<td>{link(f.get("fix_pr"))}</td></tr>')
    return ("<table><tr><th>severity</th><th>finding</th><th>verdict</th><th>layer</th><th>issue</th><th>fix PR</th></tr>"
            + "".join(rows) + "</table>")


def simple_table(items: list[dict], cols: list[str]) -> str:
    if not items:
        return '<p class="muted">None.</p>'
    head = "".join(f"<th>{esc(c)}</th>" for c in cols)
    body = "".join("<tr>" + "".join(f"<td>{esc(i.get(c, ''))}</td>" for c in cols) + "</tr>" for i in items)
    return f"<table><tr>{head}</tr>{body}</table>"


MARKS = {"done": ("\u2713", "done"), "part": ("\u25d0", "partial / in progress"), "no": ("\u00d7", "not done"),
         "blocked": ("!", "blocked"), "na": ("\u2013", "not applicable"), "unknown": ("\u00b7", "unknown")}


def mark(k: str) -> str:
    # The half-filled circle is drawn: system fonts render U+25D0 too small to read.
    if k == "part":
        return '<span class="half" role="img" aria-label="partial"></span>'
    return MARKS[k][0]


def status_grid(d: dict) -> str:
    """`status`: {"title", "columns": [...], "rows": [{"item", "link", "cells": {column: mark}, "note"}]}."""
    st = d.get("status")
    if not st:
        return ""
    cols = st["columns"]
    legend = "".join(f'<span><b class="mk-{k}">{mark(k)}</b>{esc(label)}</span>' for k, (m, label) in MARKS.items())
    head = "<tr><th>item</th>" + "".join(f"<th>{esc(c)}</th>" for c in cols) + "<th>note</th></tr>"
    rows = []
    for r in st["rows"]:
        item = f'<a href="{esc(r["link"])}">{esc(r["item"])}</a>' if r.get("link") else esc(r["item"])
        cells = "".join(f'<td class="mk-{r["cells"].get(c, "unknown")}">{mark(r["cells"].get(c, "unknown"))}</td>'
                        for c in cols)
        rows.append(f'<tr><td class="l">{item}</td>{cells}<td class="n">{esc(r.get("note", ""))}</td></tr>')
    return (f'<h2>{esc(st.get("title", "Where each item stands"))}</h2><div class="legend">{legend}</div>'
            f'<table class="status">{head}{"".join(rows)}</table>')


def render(d: dict) -> str:
    title = d.get("title", "Test report")
    fails = [c for c in d.get("cases", []) if c.get("result") == "fail"]
    takeaway = (f'{len(fails)} failing case(s); {sum(1 for f in d.get("findings", []) if f.get("verdict") == "deployed_defect")}'
                " deployed defect(s).") if fails or d.get("findings") else "All recorded cases passed."
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{CSS}</style></head>
<body><main>
<h1>{esc(title)}</h1>
<p class="sub">{esc(d.get("mode", "").replace("change", "Change test").replace("full", "Full product test"))} ·
{esc(d.get("scope", ""))} · generated {esc(d.get("generated", ""))}</p>
{tiles(d)}
{status_grid(d)}
<h2>Results by layer</h2><p class="sub">{esc(takeaway)}</p>{heatmap(d.get("cases", []))}
<h2>Journeys</h2>{journeys(d.get("journeys", []))}
<h2>Findings</h2>{findings_table(d.get("findings", []))}
<h2>Not tested</h2>{simple_table(d.get("not_tested", []), ["what", "why", "needs"])}
<h2>Environment and build</h2>{simple_table(d.get("environment", []), ["name", "build", "how"])}
<details><summary>All cases ({len(d.get("cases", []))})</summary>
{simple_table(d.get("cases", []), ["id", "journey", "layer", "title", "result", "evidence"])}</details>
</main></body></html>
"""


def main() -> int:
    global OWNER
    args = sys.argv[1:]
    if args in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    if len(args) >= 2 and args[0] == "--owner":
        OWNER, args = args[1], args[2:]
    if len(args) != 2:
        sys.exit(__doc__)
    data = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    Path(args[1]).write_text(render(data), encoding="utf-8")
    print(f"wrote {args[1]}: {len(data.get('journeys', []))} journeys, {len(data.get('cases', []))} cases, "
          f"{len(data.get('findings', []))} findings")
    return 0


if __name__ == "__main__":
    sys.exit(main())
