# Full product test

A full test answers "does the product work, end to end, for the people who use it, on the build we ship?". It also
answers "do the decisions it makes match what it reports?". The method is the same pipeline, with discovery in place
of a diff and many more lanes.

## Contents

1. Milestones
2. Discovery slices and the discovery brief
3. Corpus: real-shaped test data
4. Lanes
5. Reconciliation
6. Report

## 1. Milestones

Plan with event milestones, not dates:

- **M0** Harness and accounts ready: a small client library per API, plus a pool of test accounts per role.
- **M1** Discovery done, one file per slice. Slices run in parallel.
- **M2** Corpus built (runs beside M1).
- **M3** Test matrix written: lanes, cases, accounts and budget shares, reviewed by a fresh context.
- **M4** Lanes done; evidence written for every lane. Lanes run in parallel.
- **M5** Reconciliation, triage, issues and report.

The longest chain is M0 → M1 → M3 → M4 → M5. Lanes that need no corpus start at M3.

## 2. Discovery slices and the discovery brief

Use the product map (`$QA_PIPELINE_PRODUCTS`, default `~/.config/qa-pipeline/products.md`) to identify the repos,
deployments and eligible test environments. Split discovery by what can be read independently. Here is a discovery
split for the fictional Acme product suite.

- chat app frontend,
- chat app backend,
- gateway and guardrails,
- admin console,
- detection service and its document pipeline,
- retrieval in `acme/rag-service`,
- deployment and wiring,
- known defects (open issues and PRs).

Give each slice to a read-only agent with this brief, edited for the slice:

> Read-only discovery of <slice> so the test plan can be written. No test traffic.
>
> **Reading rules:**
> - Fetch first and read `origin/<deployed branch>` with `git show` or a detached worktree of your own. Never change a
>   shared clone's checkout.
> - Cite every claim as `repo@sha:path:line`. Keep what the code says separate from what you verified is deployed.
> - Run every process under a memory cap.
>
> **Write one file**, `discovery/<ID>.md`, with these sections:
> 1. Scope and commits read.
> 2. Feature inventory: every user-visible feature and endpoint in the slice, nothing omitted.
> 3. API reference: method, path, auth, request and response shapes, errors, limits.
> 4. Decision points: where allow, redact, block, flag or refuse is decided, by what rule, and how it is reported
>    onward (which call, which fields, sync or async, what is lost).
> 5. File handling, if in the slice: types, sizes, extraction and OCR path, empty, corrupt or password-protected files,
>    timeouts.
> 6. Suspected defects found while reading, with `path:line` and why.
> 7. Recommended test cases: id, surface, steps, expected result grounded in code, and what to compare in the backend
>    afterwards.
> 8. Open questions the code cannot answer.
>
> Finish with a 10-line summary.

The "deployment and wiring" slice uses the product map to pin what every eligible environment actually runs:

- images,
- digests,
- env config (non-secret),
- which service calls which, at which URL.

The other slices cite it. Many "defects" turn out to be two services at different versions.

## 3. Corpus: real-shaped test data

Inputs should look like what users actually send:

- logs, configs and stack traces,
- SQL with rows,
- `.env` files and curl commands,
- mixed prose and code,
- multilingual text,
- scanned and photographed documents,
- every file type the product accepts, plus a few it does not.

Use public conversation corpora as shape references. Replace any real personal data or secret with a format-faithful
fake before it is committed.

Keep a manifest per file: what it contains, the entities a correct system finds, the expected decision, and how the
file is generated. Synthetic and curated sets stay as secondary checks.

## 4. Lanes

A lane is a slice of the matrix one agent can own:

- an area, such as Acme's text chat API, PDF uploads, office files, images, direct gateway and detection service calls,
  guardrails, non-chat features, browser uploads, browser chat, roles and sessions, admin console, or tools and agents,
- times a role,
- with its own accounts, its own evidence folder and a share of the budget.

Give the lane brief the cases, accounts, URLs, budget share, memory-cap rule and evidence format. Use a cheaper model
for browser click-throughs and the strongest model for reconciliation, roles and policy decisions.

Include in every full test:

- **Roles**: apply the standing rules in the product map when choosing roles. Walk each feature for its applicable
  roles. Check through both API and UI that less privileged roles cannot reach restricted data or actions and that
  tenants are isolated.
- **Sessions**: expiry, refresh, logout, rate-limit UX, forced password change.
- **Naive-user UI passes** for user-facing flows, such as chat and uploads (see execution.md §7).
- **Odd and edge files** wherever the product accepts files. Try empty, huge, corrupt, password-protected, rotated and
  multiple files. When the product accepts follow-up requests, re-send a blocked file in one.

## 5. Reconciliation

The step that finds the subtle defects: compare what each service **decided** with what the system **reported**.

For every case that triggered a decision, line up the request, what the user saw, and the records produced by the
services that decided and reported the outcome. Apply the standing rules in the product map when deciding which
records and outcomes are expected. In Acme, compare these sources:

- the request,
- what the user saw,
- the gateway's decision (from its report or logs),
- the admin console record (incident, message, audit),
- the detection result.

Mismatches are findings. Typical ones:

- the audit record reports a different outcome from the API response;
- a report total that disagrees with the records it summarises;
- an event the API emitted that never reaches the admin console;
- a masked value visible to a role that should not see it.

For products with detection, use a scorer that compares detections against the corpus manifest to calculate per-entity
precision and recall. Report them per build.

## 6. Report

Same report as a change test (`references/report.md`), plus three figures:

- a feature × role status grid,
- the reconciliation matrix (decision vs reported, per surface),
- per-entity detection scores when detection is in scope.

Give every gap and failure a verdict of not built, built but not deployed, or deployed defect. Apply the standing rules
in the product map for any other dispositions.
