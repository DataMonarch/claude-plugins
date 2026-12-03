# Blast radius: from a diff to everything it can break

The diff tells you what changed. The blast radius is everything that **behaves differently** because of it: every
surface a person or system touches, every role, every piece of stored data, every other repo. Most escaped defects
live in the gap between the two: in a consumer nobody opened, or in an environment that differs from the one the
tests ran in.

## Contents

1. Collect the change set
2. Expand: the five directions
3. Parity gaps: where tests and production differ
4. Neighbours: other PRs, branches and issues
5. Rank and write `scope.md`
6. Worked example: `acme/chat-app` PR #314

## 1. Collect the change set

```bash
python3 scripts/scope.py --repo acme/chat-app --pr 314 --pr 316 --clone ~/src/chat-app --out RUN/scope
python3 scripts/scope.py --repo acme/chat-app --branch fix/quota-locale --base main --clone ~/src/chat-app --out RUN/scope
python3 scripts/scope.py --repo acme/chat-app --range a1b2c3d..origin/main --clone ~/src/chat-app --out RUN/scope
```

Use the product map (`$QA_PIPELINE_PRODUCTS`, default `~/.config/qa-pipeline/products.md`) to identify the repos,
deployed branches and builds in scope.

The script fetches before reading, so it always reads current `origin/*`. It never changes the clone's checkout. It
writes `scope.json` and `scope.md` with:

- commits and PRs;
- files by kind;
- open PRs and unmerged branches that touch the same files;
- PRs merged in the last 14 days on the same paths;
- source files changed with no test file changed beside them;
- build-vs-test config divergences found in JS/TS workspaces.

Treat the kind labels as hints. They come from path patterns.

For several repos (a gateway contract change with its consumer, for example), run it once per repo into
`RUN/scope/<repo>/`.

## 2. Expand: the five directions

Work through each changed symbol or hunk, not each file. One file can hold a harmless rename and a behaviour change.

1. **Up the call graph to entry points.** Who calls this, and who calls them? Stop at something a person or system
   triggers: a screen or component tree, an HTTP route, a queue consumer, a cron job, a CLI command, a webhook. In
   TypeScript use the LSP (`findReferences`, `incomingCalls`); it follows re-exports and barrel files that grep misses.
   In Python and plain JS, use `git grep -n` on the symbol and on its import path.
2. **Across shared packages.** Code in a shared package reaches every workspace that imports it. In `acme/chat-app`,
   `packages/chat-contracts` is used by both `client` and `api`, and `packages/chat-storage` is used by `api`.
   List every consumer.
3. **Over the wire.** Request or response shapes, headers, status codes, error bodies and event payloads all have a
   reader on the other side. That reader is often in another repo. In Acme, the chat app calls the gateway, the
   gateway calls the detection service, and the admin console consumes the gateway's reports.

   Find readers with `gh search code --owner acme 'redactionStatus'`, using the relevant owner and field or route.
   Read each reader at its deployed ref.
4. **Through stored data.** New code reads data the old code wrote: messages, metadata, settings, keys, files, cached
   results. Ask what a record written last month looks like to the new code, and the other way round, if a rollback
   is possible. Migrations reach every reader of the table or collection.
5. **Through configuration.** Feature flags, env vars, Helm values, tenant settings, role permissions. Ask which
   environments have the flag on, and what happens with it off.

For each surface reached, write down:

- why it is reached (the chain, with `path:line`),
- which roles use it,
- what a failure would look like there.

## 3. Parity gaps: where tests and production differ

A suite proves the change only under the conditions it ran in. For this change, list every way those conditions
differ from production, and plan a test that closes each gap. Checklist:

| Gap | How to look | Example |
|---|---|---|
| Build-time aliases and defines | Diff `vite.config.*` `resolve.alias`/`define`, webpack aliases, babel plugins against `jest.config.*` `moduleNameMapper`/`transform`. `scope.py` reports JS/TS divergences | In PR #314, Vite aliases `@formatjs/intl-numberformat` to a local `client/src/i18n/lite-number.ts`. Jest uses the full module. |
| Runtime | jsdom vs a real browser (layout, `ResizeObserver`, clipboard, file APIs); Node version in CI vs the image | A copy button that works in jsdom and fails in Firefox |
| Pre-processing outside the unit | What runs before the tested function in production: sanitisers, markdown pre-processing, middleware, proxies, ingress limits | A request middleware trims and lower-cases query strings before the handler under test sees them |
| Flags and config | Values in Helm, deployment config or environment variables for the target environment vs test defaults | A guard that is on in dev and off in tests |
| Dependencies at deployed versions | Lockfile vs image; the version of a sibling service actually deployed | The gateway in dev runs image `4e5f6a7b8`, which predates the response field the chat app expects |
| Model and data | Stub model vs real model output (models reword, translate, wrap in markdown/LaTeX); synthetic vs real-shaped inputs | A real model wraps its answer in a fenced code block; the stub returns the fixture verbatim |
| Stored data | Fixtures created by the new code vs records written by the old code | Old messages without the new metadata field |
| Roles and tenants | Compare tests run with elevated permissions against a regular member in a different test tenant | A route that checks role but not tenant |

Write each gap as a risk with a planned test at a layer that actually runs production conditions. Usually that is a
render through the real pipeline, an API call against the deployed build, or a browser pass.

## 4. Neighbours: other PRs, branches and issues

`scope.py` lists them; reading them is your job:

- **Overlapping open PRs**:
  - Will they conflict textually or semantically, e.g. both change how a field is interpreted?
  - Does one assume behaviour the other removes?
  - Test in the merge order the team agreed. Say which results depend on a PR that has not merged yet.
- **Unmerged branches with commits on the same paths** may be abandoned or in progress. Mention them; do not test
  them unless asked.
- **Recently merged PRs in the same area** are often the real cause of what you will see, and may not be deployed
  yet.
- **Open issues in the area**:
  - Does the change claim to fix any (`Fixes #N`)? Each of those gets its How-to-verify scenario run as a case.
  - Does it touch code an open issue names as the cause? Re-verify that issue too.

## 5. Rank and write `scope.md`

Rank surfaces by **reach × likelihood × severity**:

- **Reach**: how many users or requests pass through it.
- **Likelihood**: how directly the change alters its behaviour.
- **Severity**:
  - Apply the standing rules in the product map when ranking affected roles.
  - Privacy failures, such as PII leaving the perimeter, and missing policy reports outrank cosmetic defects.

Sections of `scope.md`:

1. Change set: repos, PRs, commits, authors, merged/deployed state.
2. Blast-radius map: a table of surface | reached via (`path:line` chain) | roles | what failure looks like | risk.
3. Parity gaps: each with its planned test.
4. Neighbours: PRs, branches and issues, with what each means for this run.
5. Out of scope, and why.

## 6. Worked example: `acme/chat-app` PR #314

**The change.** The chat app lets members set a monthly spending quota and shows each answer's cost in their own
locale. The PR made three changes:

- `api/src/routes/usage/quota.ts:84` stores the quota as a decimal and rejects values above the plan limit.
- `client/src/usage/formatCost.ts:57` formats each answer's cost with the member's locale.
- `client/src/settings/QuotaInput.tsx:31` parses what the member types with `parseLocaleNumber`, which reads the
  locale's separators from `Intl.NumberFormat.formatToParts`, and sends `{"quota": 1.5}`. The settings page and
  the quota prompt in the chat header both use it.

**Expansion.**

- `parseLocaleNumber` feeds both entry points, so every role that can set a quota is reached.
- `formatCost` runs in every assistant message footer and in the usage page.
- Admins set quotas for members through a separate form that posts raw numbers.
- Stored data: quotas saved before the change are strings and are parsed by the new code on load.

**Parity gap that mattered.**

- `client/vite.config.ts` aliases `@formatjs/intl-numberformat` to `client/src/i18n/lite-number.ts`, a small build
  that knows only English separators.
- `client/jest.config.cjs` has no such alias, so Jest uses the full module.
- So `1,5` typed with locale `de-DE` parsed as 1.5 in Jest and as 15 in the Vite build. Members saw a quota ten times
  what they set.
- A plan with the parity row "number formatting: Vite aliases vs Jest" would have required one of two tests: a unit
  test under the production alias, or a browser check with a decimal-comma locale. Either catches it before merge.

**Other rows the map should have carried.**

- **Right-to-left locales.** The currency sign moves and the cost line wraps under the message (`acme/chat-app#317`).
- **Admin form.** It posts raw numbers and bypasses the parser; it needs its own case.
- **Old quotas.** Quotas stored as strings before the change must load as the same value after it.
