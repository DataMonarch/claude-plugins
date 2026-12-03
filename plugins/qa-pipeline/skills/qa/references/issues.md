# Triage, dedupe and filing

## Contents

1. Cause first
2. Verdict: unbuilt, undeployed or a real defect
3. Dedupe protocol
4. Writing the issue
5. Folding and splitting
6. Regression tests in CI
7. Updating existing issues

## 1. Cause first

A finding is ready to file when it names its cause in code: `path:line` at a sha, plus the chain that leads there.
Where the cause cannot be pinned, write what was ruled out (and how) and what remains probable. "The button does not
work" is a symptom, not an investigation.

Useful moves:

- `git log -S '<string>' --oneline -- <path>` to find the commit that introduced a string;
- `git blame -L <line>,<line> <path>` on the cause line;
- `gh pr list --search <sha>` to find the PR, its author and its review state.

For a change test, attribute each finding to the PR that introduced it.

## 2. Verdict: unbuilt, undeployed or a real defect

Assign exactly one verdict to each finding and gap. Base it on code and build state, and apply the standing rules in
the product map (`$QA_PIPELINE_PRODUCTS`, default `~/.config/qa-pipeline/products.md`) (section 3).

| Verdict | Meaning | What to do |
|---|---|---|
| `deployed_defect` | The code on the deployed build has the defect | File or extend an issue |
| `built_not_deployed` | Fixed or built on `main` (or the deployed branch), but the environment runs an older build | Do not file a defect. Note which deploy is pending, and check the deploy job |
| `not_built` | The feature or fix exists only on a branch or open PR, or nowhere | If a PR exists, link it and record it as "pending PR #N". If nothing exists, file a feature or defect issue that says so |
| `v1_retired` | Only affects a retired release line listed in the product map (the key name is kept for compatibility) | Record as "not filed: retired" |
| `client_env` | Seen only in a client's environment | Reproduce in a team-controlled environment first and file only what reproduces |
| `on_hold` | Touches work the product map lists as on hold | Record, do not file |

Check commit placement with:

```bash
python3 scripts/verdict.py --clone <clone> --deployed <sha> --main origin/main --commit <fix sha> [--pr <N> …]
```

Report verdicts per layer when they differ (UI built and deployed, API built but not deployed).

## 3. Dedupe protocol

Run this for every finding, before writing a word of a new issue:

1. **Search issues and PRs across every repo the finding touches**, open and closed in the last 90 days, by:
   - symptom words, in the user's terms and the code's terms,
   - error text,
   - the cause file's basename,
   - the function or route name.

   ```bash
   python3 scripts/dupes.py --repos acme/chat-app,acme/ai-gateway --terms "cost line" "€0.00" "rounding" --paths client/src/usage/formatCost.ts
   ```
2. **Read the top candidates' bodies and comments**, not just their titles. Two issues are duplicates when they share
   a cause or a code path in the same layer, even if the symptoms differ.
3. **Decide and record** the decision in `findings.json` (`issue_action`):
   - `extend`: an open issue covers it. Append the new evidence and a scenario for this finding (section 7).
   - `link_pr`: an open PR fixes it. Comment on the PR with the scenario if the PR lacks it. File nothing.
   - `reopen`: a closed issue's fix did not hold. Reopen it, or file a new one that links the old, citing the build
     where it recurs.
   - `new`: nothing covers it. File one issue.
   - `none`: the verdict says not to file (retired release line, built not deployed, on hold).
4. **Check your own run, too.** Two lanes often find the same defect from different journeys. Merge them before
   filing, as one issue with two scenarios.

## 4. Writing the issue

Start from `assets/issue-template.md`. The body has:

- **First line**: the layer, named as the product map names it, when the map requires one; and links to the sibling
  issue if the work is split ("<Layer>. Depends on the work in #N.").
- **What happens**: the observable symptom, with the exact text or screenshot description. Name the environment and
  build.
- **Cause**: `path:line` at a sha, and the chain. Or what was ruled out and what is probable.
- **`## How to verify`**: one scenario per finding. Each scenario holds:
  - **Environment**: which one, the build, and how to confirm it.
  - **Account / role**.
  - **Steps**, numbered.
  - **Test data**: the prompt verbatim, or the file with a one-liner or short generator to make it, or the request
    body.
  - **Pass criteria**: observable yes/no checks.
  - **Failure looks like**.

  Everything a developer runs is in the body or on GitHub. A path on your machine (a QA folder, a worktree, a local
  credentials file, a kubectl wrapper) may appear only under "Failure looks like", as provenance.
- **Automated check**: the regression test's name and the command to run it, once it exists.

Apply the labels and boards in the product map (section 4) and use its filing destinations. Ask the user before making
any GitHub writes, including creating or updating an issue, commenting, reopening or changing labels or boards.
Gate the body before creating or updating:

```bash
# labels and flags come from the product map (section 4)
python3 scripts/issue_check.py body.md --repo acme/chat-app --labels bug,billing \
    --require-one-of-labels billing,accounts --require-layer-line --layer-names billing,accounts
python3 scripts/issue_check.py body.md --repo acme/chat-app --labels bug,billing \
    --require-one-of-labels billing,accounts --require-layer-line --layer-names billing,accounts \
    --create --title "Chat shows €0.00 for positive answer costs below half a cent" \
    --searched "cost line; €0.00; rounding; formatCost.ts"
```

The check refuses a body that:

- lacks a How-to-verify part;
- names no cause;
- points at local paths in the runnable part;
- exceeds GitHub's size limit.

Titles describe the symptom in user terms plus where it happens, for example, "Chat shows €0.00 for positive
answer costs below half a cent".

## 5. Folding and splitting

- **Fold** defects that share a cause or code path in the same layer into one issue, with one scenario each.
- **Split** by layer when different people or teams will do the work. Apply any layer-specific split rules in the
  product map (section 4).
- **Split** by repo: one issue per repo whose code must change, linked in their first lines.
- **Do not fold** across severities when it would hide a critical inside a cosmetic issue. Lead with the most severe.

## 6. Regression tests in CI

Each fixed defect gets its reported case plus the neighbouring case that proves the class, in the repo's normal
suite:

- Put the issue reference as literal text in the test name or on the line above it (`acme/chat-app#46: …`).
- The test runs on every PR and every merge to the deployed branch.
- Live-model or GPU cases go into the post-deploy smoke on the smoke environment the product map names (section 2).
- An issue is done only when its test is on the default branch and the fix has been operated on the real deployed
  stack.

When you write the test, run it against the old code first and record that it fails there.

## 7. Updating existing issues

When extending, append; do not rewrite someone else's text. An appended section is headed
`### <date> — <finding id>: <one line>` and holds:

- the new evidence,
- the build,
- its own How-to-verify scenario.

Run `issue_check.py` on the **combined** body (current plus append) and check it still fits GitHub's limit. If a
closed issue's fix regressed, say in which build and which PR likely regressed it.
