# Executing the plan

## Contents

1. Pin the build
2. Accounts and credentials
3. Budget for paid model calls
4. Containing processes
5. Lanes and delegated agents
6. Evidence format
7. Browser passes
8. When a precondition blocks the core
9. When something fails

## 1. Pin the build

Before the first case, record what each environment actually serves:

- image tags and digests,
- the git sha behind them,
- the migration head,
- the served asset hash for the frontend,
- the version string in the UI footer.

See the product map (`$QA_PIPELINE_PRODUCTS`, default `~/.config/qa-pipeline/products.md`) for how each product exposes
its build (section 2). Record each pin in `frame.md` as `repo@sha (how known: image tag | served string | inferred
from deploy run)`, and carry the same evidence into the report's `environment[].how`. A sha taken from the last
successful deploy run is inferred, not observed: label it so. Pin again before writing the report. If anything changed,
say which results belong to which build.

Never infer the deployed build from "the last merge". Deploy jobs fail (check their latest run), and some domains point
at a different deployment than people assume. Resolve the hostname and read what it serves.

## 2. Accounts and credentials

- One test account per role per lane, so parallel lanes do not trample each other's conversations, keys or settings.
- Use durable, non-interactive credentials: test users, service accounts, API keys made for testing. Keep them outside
  every repository (mode 600) and never print them. If a path needs a person to sign in, set up a durable credential
  once, in that same turn, instead of asking again next time.
- Apply the standing rules in the product map (section 3) when choosing roles. Exercise each relevant role wherever
  behaviour differs by role. Check that restricted data and actions are available only to roles with permission.
- Check the product map for off-limits environments (section 5). Never send test traffic, logins or probes to a
  client environment, even read-only. Reproduce the behaviour in a team-controlled environment pinned to the client's
  versions. Never commit customer data seen by accident.

## 3. Budget for paid model calls

Every run that can spend on a paid model API carries a dollar cap:

- Read the account's credit or usage before starting.
- Pick the cheapest model that exercises the path. A run that proves wiring needs no strong model.
- Estimate spend per case (tokens × list price) and keep a ledger (`evidence/spend.jsonl`). Stop a lane when it hits
  its share.
- Read the spend back at the end and put it in the report.
- Parallel lanes share one budget. Development and test never draw on production's account without a cap.

## 4. Containing processes

On Linux, an out-of-memory kill can take the whole session down. Run heavy work (full test suites, builds, browsers,
dev servers) in its own capped scope:

```bash
systemd-run --user --scope --quiet -p MemoryMax=8G -p MemorySwapMax=0 -- <command>
```

- Run Jest with `--maxWorkers=2`, and never run pytest with `-n auto`.
- A single test file needs no cap.
- On macOS, keep worker counts low and run one heavy job at a time.
- A test asserts a yes/no or a text, never on a DOM element itself. A failing assertion that prints a jsdom window
  can produce gigabytes of output.

## 5. Lanes and delegated agents

Lanes that do not depend on each other run at the same time. When you delegate a lane to an agent:

- **Brief it as a peer with no history.** Give it:
  - the cases (ids, data, steps, expectations),
  - URLs, accounts, the memory-cap rule and its budget share,
  - where to write evidence.
  Do not give it this conversation. It must not change git state outside its own worktree: every command that
  commits, rebases or checks out starts with `set -e; cd <its worktree>`.
- **Choose the model by the work.** Click-throughs and mechanical checks go to a smaller, cheaper model. Debugging,
  reconciliation and anything that decides what gets built go to the strongest one.
- **Watch the output, not the status.** Read each child's actual output on a short interval. A child with no new output
  past its budget, a hung test process, or an aborted turn still shown as running is stopped and restarted with what
  it already wrote.
- **Kill a child once it is done or superseded.** Do not leave finished or obsolete agents running.

## 6. Evidence format

Write one JSON object per line to `evidence/<lane>.jsonl` per case run:

```json
{"case": "C1", "lane": "l1", "time": "2026-04-14T09:17:52Z", "env": "dev", "build": {"chat-app": "a1b2c3d"}, "account": "acme-member-fixture-17", "role": "User", "request_ids": ["conv:fx-0917", "msg:fx-0918"], "observed": "cost line shows €0.00 for a 0.0042 EUR answer", "result": "fail", "screenshots": ["evidence/shots/C1-1.png"], "cost_usd": 0.0011}
```

`result` is one of:

- `pass`
- `fail`
- `blocked`: could not run, so say what blocked it
- `not_run`: out of budget, out of scope or needs an account

Screenshots are taken at reading size and actually looked at. A screenshot nobody read is not evidence.

Side effects go in `evidence/actions.jsonl`, one line per action, written when the action happens:

```json
{"time": "2026-04-14T09:05:31Z", "kind": "created", "what": "quota", "id": "acme-quota-fx-17", "where": "api.console.dev.example.com"}
{"time": "2026-04-14T09:17:48Z", "kind": "env_request", "host": "chat.dev.example.com", "method": "POST", "path": "/api/chat/messages", "account": "acme-member-fixture-17"}
{"time": "2026-04-14T11:42:06Z", "kind": "deleted", "what": "quota", "id": "acme-quota-fx-17", "verified": "404 on re-read"}
{"time": "2026-04-14T11:58:20Z", "kind": "github_write", "url": "https://github.com/acme/chat-app/issues/46"}
```

A plan-only run's file says so: only public reads, or nothing at all. Every `created` line has a matching `deleted`
line, or a reason it was kept.

## 7. Browser passes

- **Scripted**: walk each journey as written. Capture a screenshot at each terminal outcome, plus request ids from the
  network log where the UI shows none.
- **Exploratory**: be a person who does not know how the system works, clicking around to get the result as fast as
  possible:
  - open every dropdown, and press every button twice;
  - pick odd files: `.txt`, a phone photo of a page, an empty file, a 0-page PDF;
  - go back, reload mid-step, and leave required fields empty;
  - take the obvious path, whether or not it is the intended one.
- Count clicks, decisions and waits until the result is on screen. Every step that does not move the person toward
  the result is a finding.
- Report what they tried and what happened, in their words ("I pressed Send twice and got two answers"). Avoid
  internals.

## 8. When a precondition blocks the core

When the thing under test cannot run because of a setting in **our own** environment (a feature turned off for the
test company, no embedding model, no agent assigned, a missing role), that is a fixture to set up, not a result:

- record the original value in `evidence/actions.jsonl`;
- change it through the product's own admin API or UI with a test admin account;
- run the cases;
- restore the original value and verify it.

Report "blocked" only for what you cannot set up yourself (a client environment, a licence cap, a credential nobody
may issue), and name what is needed. A run whose core is blocked by a switch it could have flipped has not tested
the product.

Keep the scripts that produced the evidence (API calls, browser drivers, fixture setup) in the run folder under
`scripts/`. A result nobody can re-run is hard to trust and impossible to repeat after the fix.

## 9. When something fails

- Record it (evidence line plus a short note in `findings-draft.md`), then **continue the pass**. The fix comes after
  the report.
- Re-run a failure once to separate flaky from real. Record both runs.
- If a failure blocks the rest of a journey, mark the dependent cases `blocked` with the reason, and keep running
  everything else.
- Note immediately anything that looks like data leaving the perimeter or a required safeguard failing. Examples
  include unmasked PII reaching a model or a required policy alert failing to reach its destination. Tell the requester
  at once.
