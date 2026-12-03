# Product map: format

The product map is your team's private file of facts the skill cannot guess: which repos deploy where, how each
environment shows the build it runs, and the team rules that change what counts as a defect. The skill reads it from
`$QA_PIPELINE_PRODUCTS`, default `~/.config/qa-pipeline/products.md`. Keep it in a private repo the team can clone, and
date every fact that ages.

When no map exists, the skill says so, drafts one from what it can read (each repo's README, deploy workflows,
CODEOWNERS, `gh label list`), shows it to the user, and relies on it only once the user confirms.

Use these five sections, in this order. The example rows describe a fictional company, Acme.

## 1. Repositories and what they deploy (as of <date>)

| Repo | What it is | Deployed branch → environment | Deploy workflow |
|---|---|---|---|
| `acme/chat-app` | Web chat (React client + API); calls the gateway for every model request | `main` → dev (cluster `dev`, ns `chat`) | `deploy.yml` on push to `main` |
| `acme/ai-gateway` | OpenAI-compatible proxy that applies policy (redact, block, guardrails) | `release` → dev ns `gateway`; `main` is the next line | image per branch, tag `<sha>` |
| `acme/admin-console` | Policies, keys, incidents, reports (`backend/` + `frontend/`) | `main` → `console.dev.example.com`, API `api.console.dev.example.com` | per-stage deploy workflow |

Then list the shared-contract hot spots: modules or payloads whose change reaches other repos (shared client types,
the gateway's request and report payloads, detection result shapes).

## 2. How each environment shows its build

| Product | How to read the build |
|---|---|
| Chat app | Footer version; entry bundle hash from `/`; a string a commit introduced, found in the served chunks; the image tag of the API deployment |
| Gateway | Image tag of the deployment; `/healthz` |
| Admin console | A field a commit added, in `/openapi.json`; `Last-Modified` of the UI's `index.html` |
| Any | `getent hosts <host>` first: which deployment does the name actually reach? |

For each product, also name its **smoke environment**: where post-deploy smoke tests run the cases that need a live
model or a GPU, or "none" if there is no such environment yet (those cases are then reported as not tested).

Note known quirks here, dated (a host that resolves to another stack, a deploy job that is failing).

## 3. Standing rules that change what counts as a defect

Team policy the tests judge against, each with who set it and when. Examples of the kind of rule that belongs here:
which roles must be covered and which are low priority (say, a read-only billing role); a release line that is no
longer supported (its defects are recorded, not filed); a feature rolled out in stages, so a tenant without it yet is
not a defect; how severity is ranked.

## 4. Labels, boards and where issues go

Which repo gets which issue; required labels (e.g. one layer label per issue, `bug` for defects); how cross-layer work is
split; which project board tracks planned fixes, and what size a task is.

End it with the script settings for your repos, for example:

- `export QA_PIPELINE_OWNER=acme` (so `report.py` links `chat-app#317`) and
  `export QA_PIPELINE_REPOS=acme/chat-app,acme/ai-gateway,acme/admin-console` (the repos `dupes.py` searches);
- `issue_check.py` flags per repo, e.g. `--require-one-of-labels billing,accounts --require-layer-line
  --layer-names billing,accounts` for `acme/chat-app`;
- `scope.py --shared-contract-dir packages/shared-types` for repos with shared contract code.

## 5. Off limits

Environments that get no test traffic at all (every customer tenant), and work that is on hold and must not be tested,
built or filed against until lifted.
