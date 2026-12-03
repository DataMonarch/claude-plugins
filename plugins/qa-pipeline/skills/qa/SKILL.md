---
name: qa
description: Test a change or run a full product test. Find the blast radius, write user journeys, plan and run code, API, UI and browser tests, deduplicate GitHub issues, and publish a visual report. Use whenever someone asks to test, QA, verify, regression-check, smoke-test or "make sure it works" for a PR, branch, commit range, release, deployment or recent changes. Also use when someone asks what a change could break, asks for the blast radius, or wants a full product test.
---

# QA pipeline

This skill turns "test this" into a finished, trustworthy answer. It runs one pipeline in two modes:

- **Change test**: a PR, several PRs, a branch, a commit range, or "what changed since the last deploy". The scope is
  the change **plus everything it can reach** (its blast radius), not only the files in the diff.
- **Full product test**: a product or environment. The scope is every feature, every role that matters, and every
  path through which a decision is made and reported.

Both modes produce the same five things:

1. a scope and blast-radius map,
2. user journeys and a layered test plan,
3. evidence from real systems,
4. GitHub issues filed or extended, with no duplicates,
5. a visual report.

Pick the mode from the request. A PR number, branch or "my changes" means change test. "Test the chat app", "full QA" or
"before the release" means full product test. If it is genuinely unclear, ask once.

## Why the pipeline looks like this

- **Test under production conditions.** In the Acme example, `acme/chat-app` PR #314 passed every Jest test, then
  saved a quota of 15 for users who typed `1,5`. The Vite build aliased the number parser to a small build that knows
  only English separators; Jest used the full one. Check how test conditions differ from production in build aliases, feature flags, env vars, browser
  vs jsdom, stub vs real model, and stored data written by the old code.
- **A stub proves the stub.** Journeys, KPIs and "it works" claims come from the real deployed API and UI, and from
  the real model on its cheapest tier. Unit tests keep their fakes, but they are reported as unit tests.
- **The review is finished before anything is fixed.** A fault found mid-pass is recorded and the pass continues.
  Fixing as you go and restarting means the full picture never arrives.
- **One defect, one issue.** Search before filing. Extend the existing issue, or link the open PR that already fixes
  it. A duplicate splits the discussion and wastes another developer's day.
- **Every finding says whether it is unbuilt, undeployed or a real defect.** "Missing in the UI" means something
  different when the fix is merged but not deployed, or exists only on a branch.
- **Anyone can re-run what you found.** An issue without exact data, steps and yes/no pass criteria gets re-investigated
  from scratch.

**Stop where the request stops.** If the request is "plan it, don't run anything yet", the run ends with
`scope.md` and `plan.md`. Do not write findings, a report or issues for work that was not done. If it says "test
it", run every phase.

## Before you start: frame the run

Read the product map (`$QA_PIPELINE_PRODUCTS`, default `~/.config/qa-pipeline/products.md`). It lists repositories and
what they deploy, how to identify each environment's build, standing rules for classifying defects, labels and boards
for routing issues, and environments that are off limits. Apply the standing rules in the product map, and take the
script settings from its section 4: the repos `dupes.py` searches (`QA_PIPELINE_REPOS` or `--repos`), the owner for
report links (`QA_PIPELINE_OWNER` or `report.py --owner`), the `issue_check.py` layer and label flags
(`--require-layer-line`, `--require-one-of-labels`), and `scope.py --shared-contract-dir` paths.
If the file is missing, tell the user and use `references/products-template.md` to draft one from repositories you can
read. Consult READMEs, deploy workflows, CODEOWNERS and `gh` labels. Ask the user to confirm the draft before relying
on it.

Write `frame.md` in the run folder (see "Where things live"). Keep it short, and fill in every line:

- **Mode and targets**: repos with PR numbers, branches, ranges or deployed builds; for a full test, the product and
  environment.
- **Environment**: which one, and the exact build it serves, pinned by sha, image tag, migration head or asset hash.
  Never write "about commit X". See the product map for how each environment exposes its build.
- **Accounts**: one per role you will act as. Apply the standing rules in the product map when choosing roles.
  Use non-interactive test credentials. Never ask a person to sign in mid-run.
- **Budget**: a dollar cap for paid model calls, the account's credit read before starting, and how spend will be
  read back. Parallel lanes share one budget.
- **Off limits**: send no traffic, including read-only probes, to customer environments or tenants. Reproduce their
  behaviour in a team-owned test environment. Apply the standing rules in the product map and observe the listed
  environment exclusions.
- **Write permissions, asked before anything runs**: the requester decides what the run may change. Ask once,
  as one multi-select question (with an "ask me for each" option), unless the request already says. Record the
  answer here:
  - file new issues;
  - extend or comment on existing issues;
  - comment on, push to or re-run checks on existing PRs;
  - open PRs with regression tests or fixes;
  - create test fixtures (agents, users, policies) in team-owned test environments;
  - deploy.

  Without an answer, the run is read-only toward GitHub and deployments. It writes the issue bodies and PR comments
  it would have posted to `drafts/` in the run folder (each already passing `issue_check.py`) and lists them in the
  report, so posting them later takes one command. Do not ask again mid-run. A finding that needs a permission you
  were not given goes to `drafts/` and the closing message.
- **Progress checks**: if the run will take long (several lanes, delegated agents, a full test), schedule a
  recurring check before the first lane starts (see "Keeping long runs moving").

## Phase 1: scope and blast radius

Goal: a map of everything the change can affect, ranked by risk, before any test is planned. Read
`references/blast-radius.md` for the full method and a worked example. In short:

1. **Collect the change set** with `scripts/scope.py`. It lists commits, PRs, authors and files, sorted by kind
   (UI, API, shared contract, config/build, migration, CI/deploy, tests, docs). It also lists:
   - other open PRs and branches touching the same files,
   - PRs merged recently in the same area,
   - source changed without matching tests,
   - places where the test config and the build config disagree.

   ```bash
   python3 scripts/scope.py --repo acme/chat-app --pr 314 --clone ~/src/chat-app --out RUN/scope
   python3 scripts/scope.py --repo acme/chat-app --range a1b2c3d..origin/main --clone ~/src/chat-app --out RUN/scope
   ```
2. **Expand from the diff to the surfaces.** For every changed symbol, follow references up to the entry points a
   person or system touches: screens, routes, jobs, CLI commands, events, stored data, other repos.
   - In TypeScript, use the LSP (`findReferences`, call hierarchy); grep misses re-exports.
   - Shared packages fan out to every consumer workspace.
   - Contract changes reach every service that sends or consumes the contract. Use the product map to find them.
   - Data-shape changes reach every reader of data written before the change.
3. **Name the parity gaps**: each way the place where tests ran differs from production for this change. Each gap
   becomes a risk with a test that closes it.
4. **Read the neighbours.** For overlapping open PRs, check whether they will conflict or change the same behaviour.
   For open issues in the area, decide whether this change fixes them, and re-verify those. For fixes merged but not
   deployed, they explain what the environment shows today.
5. Write `scope.md`, which holds:
   - the change set,
   - the blast-radius map (surface → why it is reached → roles → risk),
   - parity gaps,
   - neighbouring PRs and issues,
   - what is out of scope and why.

For a **full product test**, discovery replaces the diff. Split the product into slices that can be read independently,
such as frontend, backend, integrations and deployment. Give each slice to a read-only discovery agent with the brief in
`references/full-test.md`, run them in parallel, and merge their feature inventories into `scope.md`.

## Phase 2: journeys and test plan

Read `references/journeys-and-plan.md`. Then:

1. **Journeys first, tests second.** For each affected surface and each role that uses it, write the journey a real
   person takes: start, goal, steps, and a terminal outcome you can observe and measure. Tests exist to prove
   journeys. A test that proves no journey or risk is cut.
2. **Pick the layer that can actually catch the defect.** For each journey step and each risk from Phase 1, choose:
   - **code**: unit or contract tests in the repo's suite, run under the production config;
   - **API**: real deployed endpoints with real auth;
   - **UI**: components rendered through the production pipeline;
   - **browser**: the real deployed stack, as a scripted journey **plus** an exploratory pass as a person who does
     not know how the system works.
   The parity gaps decide this as much as the code does.
3. Each case carries:
   - an id and its layer,
   - its exact data (a prompt verbatim, a file and how to make it, a request body),
   - steps,
   - a yes/no expected result grounded in the code (`path:line`),
   - cost,
   - whether it is **CI-crucial**, meaning it must run on every merge to the branch that deploys.
4. Mark which cases must **fail on the old code**. A regression test that passes before the fix proves nothing.
5. **Get the plan reviewed by a fresh context** for anything bigger than a one-file change. Give a reviewer agent the
   scope, the plan and the code pointers, not your conclusions. Fix what it finds before you run anything.

Plan as a dependency graph, never as a clock. State what starts at once, what blocks what, and the longest chain.
Independent lanes run in parallel.

## Phase 3: execute

Read `references/execution.md`. The essentials:

- **Pin the build** before the first test and again before the report. If it changed mid-run, say which results
  belong to which build.
- **Run lanes in parallel.** Each lane (an area times a role) gets its own accounts, data and output folder, and the
  shared budget. Watch every delegated agent through its actual output. "Running" in a list is not progress; a child
  with no new output past its budget is stopped and restarted from what it wrote.
- **Record evidence as you go.** Each case gets one JSON line in `evidence/<lane>.jsonl`: id, time, environment,
  build, request/conversation ids, observed result, pass/fail, and a screenshot path for UI.
- **Browser passes have two halves:**
  - **Scripted:** the journey as written.
  - **Exploratory:** a person clicking around. They open every menu, press buttons twice, upload odd files (empty,
    `.txt`, a phone photo), reload mid-step, go back, and leave fields empty. Count the clicks, decisions and waits
    until the result is on screen. Anything that leaves them stuck, waiting with no feedback, or reading a message
    they cannot act on is a defect.
- **Keep processes contained.** Run heavy test processes (full suites, builds, browsers) under a memory cap, and run
  Jest with at most 2 workers. See `references/execution.md`.
- **Record faults and keep going.** Do not fix mid-pass. The fix comes after the report.
- **Record what the run touched**, as you go, in `evidence/actions.jsonl`:
  - every request to an environment (host, method, path, account),
  - every GitHub write (URL),
  - every test object created (id) and its deletion.

  A run that cannot show what it touched cannot show it stayed in bounds.

## Phase 4: triage, dedupe, file

Read `references/issues.md`. For each finding:

1. **Find the cause** in the code (`path:line` at a sha). Where it cannot be pinned, say what was ruled out and what
   remains probable.
2. **Give it a verdict**: not built / built on the branch that deploys but not deployed / built and deployed (a real
   defect) / customer environment (reproduce in a team-owned test environment first). Apply the standing rules in
   the product map to determine what counts as a defect and what to record without filing. `scripts/verdict.py`
   checks commits against the deployed sha and the branch that deploys (`--main`, default `origin/main`).
3. **Search before filing.** Run `scripts/dupes.py` across the repos involved, against open issues, recently closed
   issues and open PRs. Use `--org` with the organisation from the product map for unqualified repo names. What happens
   next:
   - An existing issue covers it: extend that issue (add the new evidence and scenario).
   - An open PR fixes it: link the PR and file nothing.
   - The defect is new: file one issue.
4. **Write the issue** from `assets/issue-template.md`. Apply the standing rules in the product map for issue ownership,
   splits, labels and boards. Each issue needs:
   - the cause,
   - a `## How to verify` section a developer can run without asking anyone.

   Gate every new or extended body with `scripts/issue_check.py`. It refuses bodies that lack the parts or that
   point at files only your machine has. File, extend or comment only as far as the write permissions in
   `frame.md` allow; everything else goes to `drafts/`.
5. **Fold closely related defects** (same cause or same code path, same layer) into one issue, with one scenario per
   finding.

## Phase 5: report

Read `references/report.md`. Put every finding, case and journey in `findings.json`, then run
`python3 scripts/report.py RUN/findings.json RUN/report.html`. The report opens with figures:

- KPI tiles,
- a layer × result heatmap,
- the journey grid,
- the findings table with severity and verdict chips.

Explanation sits in collapsed sections. Check the page standalone, in light and dark, top to bottom, before
publishing. When the work it covers changes, regenerate it; a chat summary never replaces it.

The closing message to the requester is short:

- what was tested, against which build;
- the result per journey;
- new issues and extended issues, as links;
- what was not tested and why, e.g. "not tested: needs <account>";
- what the run touched (from `evidence/actions.jsonl`), including the test objects created and that they were
  deleted.

## Keeping long runs moving

Do not rely on remembering to check back. Before the first lane of a long run starts, create a recurring task in the
host's scheduler:

- T3 Code: `schedule_task` with an interval of 15–20 minutes, bound to this thread.
- Claude Code: `CronCreate`, or `/loop` with a self-paced interval.

Each tick of that task:

1. Reads live state, not statuses: each lane's newest files and `STATUS.md`, and each delegated agent's latest
   output.
2. Restarts a stuck lane. A lane with no new output for 30 minutes, or an aborted turn still shown as running, is
   stopped and restarted from what it already wrote. A lane that ended in a usage limit moves to another provider.
3. Posts five to eight lines to the requester: what changed, what runs, what waits on them. A security finding leads
   the update the moment a lane records it.
4. Deletes itself when every lane has finished, and says so.

A scheduler reporting "succeeded" only means the run was dispatched. A tick's evidence is its posted update. Every
lane keeps a `STATUS.md` (phase, what runs, what is blocked, counts) so the check has something real to read.

## Change test: extra rules

- **Test the merge result.** Rebase or merge the PR onto the current target branch in your own worktree before
  code-level runs. The target branch may already have moved.
- **Run before and after.** Run the regression cases on the base and on the change. The report shows which cases the
  change flipped.
- **Stacked and sibling PRs**: test the stack in its merge order. Say which results depend on a PR that has not
  merged yet.
- **Recent changes** ("what changed since the last deploy", "today's merges"): the change set runs from the deployed
  sha to the tip of the branch that deploys to the target environment, as identified in the product map. Every PR in
  it gets its own row in the blast-radius map, and the report attributes each finding to the PR that introduced it
  (`git log -S`, `git blame` on the cause line).

## Where things live

- **Run folder**: `$QA_PIPELINE_ROOT/<yyyy-mm-dd>-<slug>/` (default `~/qa-runs/`). It holds `frame.md`,
  `scope/`, `scope.md`, `plan.md`, `evidence/`, `drafts/`, `findings.json` and `report.html`. If the run will outlast your
  session, commit the folder to a git repo the team can read. Never commit raw evidence dumps (benchmark outputs,
  recordings, result envelopes) into a product repo, and never commit customer data seen by accident.
- **Durable outputs**:
  - GitHub issues (with How to verify),
  - regression tests in the product repo, with the issue reference (`acme/chat-app#315`) in the test name,
  - the published report.
- **Scripts** are standard-library Python 3 and need `git` and an authenticated `gh`. Run them with `--help` for
  options.

## Reference files

| File | Read when |
|---|---|
| `references/blast-radius.md` | Phase 1 of a change test: the expansion method, parity checklist, worked example |
| `references/full-test.md` | Phase 1 of a full product test: slices, discovery brief, lanes, reconciliation |
| `references/journeys-and-plan.md` | Phase 2: journey format, layer choice, case format, CI selection, plan review |
| `references/execution.md` | Phase 3: build pinning, accounts, budgets, memory caps, evidence format, browser passes, agents |
| `references/issues.md` | Phase 4: verdicts, dedupe protocol, issue rules, labels, boards, CI tests |
| `references/report.md` | Phase 5: findings.json schema, report layout, theme, publishing |
| `references/products-template.md` | Format of the product map; use it to draft one when none exists |
