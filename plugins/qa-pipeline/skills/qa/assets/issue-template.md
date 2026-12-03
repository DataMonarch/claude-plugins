<Layer, as the product map names it, if it requires one>. <If split: "Depends on the work in #N." / "The other part is tracked in #N.">

## What happens
<Observable symptom in user terms, with the exact text shown or the response received. Environment and build where it
was seen: e.g. "chat.dev.example.com, v0.4.2, bundle assets/index.a1b2c3d4.js, 2026-04-08".>

## Cause (at `<sha>`)
- `<path>:<line>`: <what this line does wrong>
- <the chain from the entry point to the cause, one bullet per hop>
- <if not pinned: what was ruled out and how, and what remains probable>
<Introduced by #<PR> (<author>, merged <date>), if known.>

## Fix direction
<Optional. One or two bullets on the change that removes the class, not the instance.>

## How to verify
**Environment:** <environment, build and how to confirm it, e.g. footer version + served bundle hash, image tag>
**Account / role:** <role; any account with that role, or how to create one>

### <Finding id>: <one line>
Steps:
1. <step>
2. <step>

Test data:
- <prompt verbatim in backticks, or request body, or file + the one-liner that writes it>

Pass criteria (all must hold):
- <observable yes/no check: what appears, where, which value or status>
- <neighbouring case that proves the class, not only the instance>

**Failure looks like:** <what the broken behaviour shows. Local provenance (evidence paths, request ids) may go here.>

Automated check: `<command to run the regression test>`; test name contains `<repo>#<this issue>`.
