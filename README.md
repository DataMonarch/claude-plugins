# Claude Code team plugins

Team workflows for Claude Code.

### qa-pipeline

Skill: `qa`, run as `/qa-pipeline:qa`. It tests a PR, a branch, the changes since the last deploy, or a whole product. It
finds the blast radius, writes user journeys and a layered test plan (code, API, UI, browser), and runs the plan against
real systems. It then files GitHub issues with no duplicates and publishes a visual report.

## Install

Run these once in Claude Code:

```
/plugin marketplace add DataMonarch/claude-plugins
/plugin install qa-pipeline@datamonarch
```

`gh auth login` must already work on your machine: the scripts read and write GitHub through it, as you.

A repo can also offer the plugin automatically. Add the following to its `.claude/settings.json`, and Claude Code
offers the install the first time someone trusts that repo:

```json
{
  "extraKnownMarketplaces": {
    "datamonarch": { "source": { "source": "github", "repo": "DataMonarch/claude-plugins" } }
  },
  "enabledPlugins": { "qa-pipeline@datamonarch": true }
}
```

To update, run `/plugin marketplace update datamonarch`. If you installed before 0.4.0 and the update fails, remove the
marketplace (`/plugin marketplace remove datamonarch`) and run the two install commands again.

## Your product map

The skill knows how to test; it does not know your products. Facts it cannot guess live in a private file you keep:
which repos deploy where, how each environment shows the build it runs, and the team rules that change what counts as a
defect. It reads `$QA_PIPELINE_PRODUCTS`, default `~/.config/qa-pipeline/products.md`. The format is in
[`references/products-template.md`](plugins/qa-pipeline/skills/qa/references/products-template.md). Keep the map in a
private repo your team clones to that path. With no map, the skill drafts one from your repos and asks you to confirm it.

## Use

Ask in plain words. The skill triggers on testing and QA requests:

- "Test PR #314 in chat-app before I merge it."
- "What did today's merges to admin-console change, and what could they break? Test it on dev."
- "Run a full product test of the chat app on dev."
- "/qa-pipeline:qa ai-gateway#58"

The skill works in five phases and writes its files to a run folder, `~/qa-runs/<date>-<slug>/` by default; set
`QA_PIPELINE_ROOT` to change it:

1. **Scope**: the change set, the blast radius, and where tests and production differ.
2. **Plan**: journeys per role, then cases per layer, CI-crucial ones marked.
3. **Execute**: against the real deployed build, with a pinned build, test accounts and a dollar budget.
4. **Triage**: cause at `path:line`, a verdict (not built, not deployed, or deployed defect), a duplicate search, then
   one issue per defect with a `## How to verify` section.
5. **Report**: one self-contained HTML page, figures first.

It asks before it files issues, comments or touches PRs.

## Scripts

The scripts are standard-library Python 3 and need `git` and an authenticated `gh`. Run any of them with `--help`.

| Script | Purpose |
|---|---|
| `scope.py` | Change set of PRs, a branch or a range. Also lists open PRs, branches and recent merges on the same files, source changed without tests, and build-vs-test config divergences |
| `dupes.py` | Ranked candidate duplicates across repos (issues and PRs, open and recently closed) |
| `issue_check.py` | Refuses an issue body without cause and How to verify, or with local paths. Files or appends only when the body passes |
| `verdict.py` | Places commits and PRs against `main` and the deployed sha: not built, built but not deployed, or deployed |
| `report.py` | Renders `findings.json` as the visual report |

## Contributing

- Change the skill in a PR. Keep `SKILL.md` short; detail goes in `references/`.
- Nothing about a particular company goes in this repo: product names, hosts, deploy layout and team rules belong in
  the product map. Examples use the fictional Acme and `example.com`.
- Bump `version` in `plugins/qa-pipeline/.claude-plugin/plugin.json` and `.claude-plugin/marketplace.json` when you
  release.
