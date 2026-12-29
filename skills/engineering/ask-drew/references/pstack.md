# pstack

pstack is optional. This repo does not ship pstack skills. Names below are pstack skills. They must stay in `reserved.txt`.

## With pstack

- `poteto-mode` is the pstack agent style and playbook router. Use it for a full pstack run.
- `setup-pstack` configures which models pstack uses per role and at what reasoning budget.
- `create-verification-skill` generates a project-local verification skill that drives the real app. `maintain-verification-skill` keeps that skill and its feature map honest.
- `tdd` drives a bug fix test-first when the user asks or a cheap local test exists.
- `architect` sketches types, signatures, and module structure before code.
- `arena` runs parallel candidates on the same task, picks a base, and grafts useful parts from the losers.
- `interrogate` is an adversarial multi-model review. Findings survive only when a run proves them. Send reviewers here.
- `swarm` fans out parallel workers and returns one report.
- `correct` finds mistakes agents keep repeating and makes each one impossible, preferring architecture, then types, then lint, then tests, then docs.
- `reflect` mines the active transcript for durable learnings and routes each to a skill edit. It waits for approval before writing.
- `no-comments` reviews comments and offers encodings for claimed constraints.
- `no-prose` replaces enforceable prose rules with code, types, lints, and tests.
- `blast-radius` finds what a change could break somewhere else before it ships.
- Project principles may cite a matching `principle-prove-it-works` or other `principle-*` skill. Do not recreate those skills.

## Without pstack

- `setup-pstack`: not provided. `setup-repo` continues without pstack.
- `create-verification-skill` and `maintain-verification-skill`: not provided. `setup-repo` adds a repo-local `verify` or `repo-verify` skill. Install with `npx skills add drewjs/skills --skill setup-repo -g`.
- `tdd`: not provided.
- `poteto-mode`: not provided. `ask-drew` only routes skills from this repo.
- `principle-*`: not provided. `design-principles` writes project principles.
- `architect`, `arena`, `swarm`: not provided.
- `interrogate`: not provided. This repo has no review skill. Suggest a fresh agent that did not write the change.
- `correct`, `no-comments`, `no-prose`, `blast-radius`: not provided as skills. `shift-left` can propose encodings. It does not recreate those skills.
- `reflect`: not provided. `evolve-skill` turns a repeated evidenced skill failure into one measured edit.
- `unslop`, `technical-writing`: not provided.

If pstack is absent, say so and use the fill-in from this repo. Do not invent a pstack skill.
