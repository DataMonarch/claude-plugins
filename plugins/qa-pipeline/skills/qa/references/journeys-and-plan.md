# Journeys and the test plan

## Contents

1. Journeys
2. Choosing the layer
3. Case format
4. Neighbouring cases: prove the class, not the instance
5. CI-crucial selection
6. Plan layout and review

## 1. Journeys

A journey is what a real person does to get a result, written so that someone else can walk it. Write one per
surface × role in the blast-radius map. For a full test, write one per feature × role.

```markdown
### J3 — A member sets a monthly quota with a decimal comma and sees it applied
- Persona: member, Acme test tenant, browser locale `de-DE`
- Start: signed in at `chat.dev.example.com`, Usage settings open
- Goal: set a quota of one and a half euros and read it back everywhere it is shown
- Steps: 1) type the quota below  2) save  3) reload  4) open a new chat  5) read the quota in the chat header
- Data: `1,5` typed into the quota field (verbatim)
- Terminal outcome (observable): settings and the chat header both show `1,50 €`; `GET /api/usage/quota` returns
  `{"quota": 1.5}`.
- Measures: clicks to the result (target ≤ 3), waits with no feedback (target 0)
- Crosses: client number parsing, quota API, chat header, admin console usage view
```

Some properties every journey should have:

- **It ends in an observable outcome with a number** (a count, a status, a value, a time), never "works".
- **Its data is exact**: the prompt verbatim, or the file with a one-line way to make it.
- **It names the persona and role.** For role coverage, apply the standing rules in
  the product map (`$QA_PIPELINE_PRODUCTS`, default `~/.config/qa-pipeline/products.md`).
- **It names what it crosses**, so a failure can be located. In Acme, follow the request from the chat app UI through
  its API, the gateway and the detection service, then verify the record in the admin console.
- **Decisions are checked where they are reported, too.** Policy decisions (allow, redact, block, flag) are reported
  onward. Check that the backend record (admin console incident, gateway report, audit row) matches what the user saw.
  Apply the standing rules in the product map to determine the expected policy decision and where it should appear.

For every journey, also write the **naive-user variant**: what someone who does not know the intended path would do.
They take the obvious button, upload the wrong file type, reload halfway, press send twice. This variant is walked in
the exploratory browser pass.

## 2. Choosing the layer

Pick the cheapest layer that can actually catch the defect **under production conditions**:

| Layer | What it is | Catches | Cannot catch |
|---|---|---|---|
| code | Unit, contract and integration tests in the repo's suite (Jest, Vitest, pytest), run with the production config | Logic, edge cases, regressions, contract shapes; fast, so they belong in CI | Anything the test environment does differently from production (see the parity gaps) |
| API | Real requests to the deployed API with real auth (and the cheapest real model when needed), checking status, body and side effects (admin console records, stored rows) | Wiring, auth and roles, tenant isolation, error contracts, cross-service decisions | Rendering, browser behaviour |
| UI | Components rendered through the real render pipeline (the real markdown plugins and aliases, real providers), asserting text or yes/no | Rendering logic, states that are hard to reach in a browser | Real network, real browser APIs, layout |
| browser | Playwright or a real browser against the deployed stack: scripted journey + exploratory pass, screenshots at reading size | What a person actually sees; the full chain | Fine-grained causes (pair it with a lower layer) |

Rules of thumb:

- Every parity gap from Phase 1 gets at least one case at a layer that runs the production side of the gap.
- Every journey gets one browser run of its main path. A fix to UI rendering always gets a real-browser check before
  it is called done.
- A contract between two services gets a code-level contract test on **both** sides, plus one API case that crosses
  the real wire.
- Do not duplicate a case across layers unless the layers catch different things. Say what each layer adds.

## 3. Case format

One table or YAML block per case:

| Field | Content |
|---|---|
| id | `C<n>` (stable through the run; findings reference it) |
| journey / risk | `J3`, or the parity gap or blast-radius row it closes |
| layer | code, API, UI, browser |
| data | exact input: prompt text verbatim, request body such as `{"quota":1.5}` (what the client sends after parsing `1,5`), or file plus generator command |
| steps | numbered, executable by someone else |
| expected | yes/no checks grounded in code (`path:line`). In the Acme chat app, `api/src/routes/usage/quota.ts:84` returns HTTP 200 and stores `quota: 1.5`, and the chat header shows `1,50 €`. |
| fails before? | for regression cases: must fail on the base; say so |
| CI-crucial | yes/no, and the suite it goes into |
| cost | paid model calls (count × cheapest model), environment needs, accounts |

## 4. Neighbouring cases: prove the class, not the instance

A fix that passes only the reported example is not proven. For each risk, add neighbours that vary one dimension at a
time:

- another entity type,
- another language or encoding,
- another file type or size,
- another role or tenant,
- an empty, a huge and a malformed input,
- the value inside code, a link, bold text, a table or math,
- the same flow after a reload,
- the same record written by the old code.

Three to five neighbours per risk is usually enough. Pick the ones most likely to take a different code path.

## 5. CI-crucial selection

Mark a case CI-crucial when all of these hold:

- it guards a defect that reached users or a journey that a priority role depends on (apply the standing rules in the
  product map);
- it runs at code or UI level without a live model or GPU;
- it is deterministic.

Each one goes into the repo's normal suite, named with the issue reference (`acme/chat-app#315: …`), and runs on every
pull request and every merge to the deployed branch. Run cases that need a live model or GPU in post-deploy smoke
tests on the smoke environment the product map names for that product (section 2).

## 6. Plan layout and review

`plan.md` sections:

1. Journeys (J…).
2. Cases (C…), grouped by lane.
3. Lanes. Each lane is an area × role and lists its accounts, its share of the budget, and who runs it: you, or a
   delegated agent with the model chosen for the work.
4. Dependency graph. State what starts at once, what blocks what, and the longest chain, as events, not times.
5. CI-crucial list.
6. What is not tested, and what it needs.

Before executing anything bigger than a one-file change, have a reviewer with a fresh context read `scope.md` and
`plan.md` against the code. Brief the reviewer with pointers, not conclusions. Ask them to check:

- that the causes and expectations match the code,
- that the cases cover the class and their pass criteria are observable,
- that the parity gaps each have a production-side test,
- that the CI selection is right.

Keep the findings and your answers in `plan-review.md`.
