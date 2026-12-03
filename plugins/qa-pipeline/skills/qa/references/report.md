# The report

The report is the deliverable people read. It should be possible to understand the state in ten seconds (figures),
and to act on any line in a minute (links, verdicts, issues).

## Contents

1. findings.json
2. Building the page
3. Layout rules
4. Checking and publishing

## 1. findings.json

`scripts/report.py` renders this file. Keep it the single source of truth during triage.

```json
{
  "title": "Change test — Acme chat app PR #41 (per-answer cost)",
  "mode": "change",
  "scope": "acme/chat-app#41 and its blast radius; see scope.md",
  "generated": "2026-04-14T12:06:00Z",
  "environment": [
    {"name": "Chat app dev, failing run (chat.dev.example.com)", "build": "chat-app@a1b2c3d", "how": "served bundle assets/index.Qm7c2Lx9.js contains the change"},
    {"name": "Chat app dev, verification run", "build": "chat-app@4e5f6a7b8", "how": "image tag 4e5f6a7b8 on the chat API deployment"}
  ],
  "budget": {"cap_usd": 1.5, "spent_usd": 0.03},
  "headline": [{"value": "1", "label": "regressions (pass on base, fail on change)"}],
  "journeys": [
    {"id": "J1", "persona": "User", "title": "Ask a short question and read its cost", "result": "fail",
     "clicks": 3, "waits": 0, "note": "cost line shows €0.00 for a cheap answer"}
  ],
  "cases": [
    {"id": "C1", "journey": "J1", "layer": "browser", "title": "Send the prompt ‘Say hi in three words.’ and read the cost line", "result": "fail", "evidence": "evidence/l1.jsonl#C1"},
    {"id": "C2", "journey": "J1", "layer": "ui", "title": "Format a cost of 0.0042 EUR", "result": "fail", "ci": true}
  ],
  "findings": [
    {"id": "F1", "title": "Chat shows €0.00 for positive answer costs below half a cent",
     "severity": "high", "layer": "frontend", "repo": "acme/chat-app",
     "verdict": "deployed_defect", "cause": "client/src/usage/formatCost.ts:46@a1b2c3d",
     "introduced_by": "https://github.com/acme/chat-app/pull/41", "cases": ["C1", "C2"],
     "issue_action": "new", "issue": "chat-app#46", "fix_pr": "https://github.com/acme/chat-app/pull/47",
     "summary": "formatCost rounds to two decimals before formatting, so a cost of €0.0042 shows as €0.00 instead of €0.0042."}
  ],
  "not_tested": [
    {"what": "Admin console incident view (console.dev.example.com)", "why": "the served build could not be pinned", "needs": "a readable build identifier"}
  ],
  "status": {"title": "Where each item stands (2026-04-14T12:05Z)",
             "columns": ["issue", "PR", "merged", "dev", "demo", "verified"],
             "rows": [{"item": "#46 cost shown as €0.00", "link": "https://github.com/acme/chat-app/issues/46",
                       "cells": {"issue": "done", "PR": "done", "merged": "done", "dev": "done", "demo": "no", "verified": "done"},
                       "note": "PR #47 verified on dev at chat-app@4e5f6a7b8. Demo deployment is pending."}]}
}
```

Allowed values:

- `result`: `pass`, `fail`, `blocked`, `not_run`
- `severity`: `critical`, `high`, `medium`, `low`
- `verdict`: `deployed_defect`, `built_not_deployed`, `not_built`, `v1_retired`, `client_env`, `on_hold`
- `issue_action`: `new`, `extend`, `link_pr`, `reopen`, `none`
- status marks: `done` ✓, `part` ◐ (partial, e.g. PR open), `no` ×, `blocked` !, `na` –, `unknown` ·. Read every mark
  live (`gh issue/pr view`, served build) when you write it, and put that time in the grid's title.

## 2. Building the page

```bash
python3 scripts/report.py --owner acme RUN/findings.json RUN/report.html   # the owner comes from the product map
```

The page is self-contained: inline CSS, no external fonts or scripts, images embedded as data URIs if any. It opens
with:

1. **KPI tiles**: the `headline` tiles first (a change test always shows its regression count there),
   then journeys passed out of total, cases by result, findings by severity, new vs extended issues, spend
   against the cap.
2. **Status grid** (when `status` is set): one row per tracked item, one coloured mark per stage, with its legend.
   Use it whenever the report tracks items through stages (filed, fixed, merged, deployed, verified).
3. **Layer × result heatmap**: code, API, UI and browser against pass, fail, blocked and not run.
4. **Journey grid**: one tile per journey, coloured by result, with persona, clicks and waits.
5. **Findings table**: sorted by severity, then verdict. Columns: severity, verdict and layer chips, issue and PR
   links. Cause and summary sit in a collapsed `<details>`.
6. **Not tested**: what and why, so it is never mistaken for a pass.
7. **Environment and build pins**, at the bottom.

## 3. Layout rules

- Figures first, words second. Each section opens with a figure. Text is a one-line takeaway or a table cell;
  explanation goes in `<details>`.
- Status, version, actor and date are separate columns. A status chip carries only the status.
- Theme variables are namespaced (`--qa-*`). Embedded viewers can inject `--muted`, `--card` and `--border` as surface
  colours, which would recolour un-namespaced text.
- The page defines its own theme: fallback colours on `html` for light and for `prefers-color-scheme: dark`, a max
  width and padding. A host that provides CSS variables can still override them. A page that relies on a host's
  variables falls apart when opened anywhere else.
- Never link to sibling files (they fail inside embedded viewers). If sub-pages are needed, embed them.
- Apply the standing rules in the product map (`$QA_PIPELINE_PRODUCTS`, default `~/.config/qa-pipeline/products.md`)
  when naming products in shared reports (section 3).

## 4. Checking and publishing

Before you share the page:

- Open it standalone in a headless browser, in light and in dark, and read it top to bottom at reading size. Check
  for overflow, broken images, script errors and dead in-page links.
- Check that every issue and PR link resolves, and that every count in the tiles matches the tables.

Then:

- Publish the page where the requester reads it.
- Commit the generator inputs (`findings.json`) and a copy of the page with the run folder.
- When later work changes the state (a fix merges, a deploy lands), update `findings.json` and regenerate. A chat
  summary never replaces the report once one was asked for.
