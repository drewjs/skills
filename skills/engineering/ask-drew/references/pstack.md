# pstack

pstack is optional. This repo does not ship pstack skills. Names below are pstack skills. They must stay in `reserved.txt`.

## With pstack

- Route a full pstack run through `poteto-mode`.
- Configure models with `setup-pstack`.
- Write a verification skill with `create-verification-skill`. Keep it current with `maintain-verification-skill`.
- Drive a bug fix test-first with `tdd`.
- Sketch module shape with `architect`. Compare designs with `arena` or `interrogate`.
- Encode recurring mistakes with `correct`. Cut comment slop with `no-comments`. Cut prose rules with `no-prose`. Check ship impact with `blast-radius`.
- Project principles may cite a matching `principle-prove-it-works` or other `principle-*` skill. Do not recreate those skills.

## Without pstack

- `setup-pstack`: not provided. `setup-repo` continues without pstack.
- `create-verification-skill` and `maintain-verification-skill`: not provided. Add a repo-local `verify` or `repo-verify` skill that drives the repo's real checks.
- `tdd`: not provided.
- `poteto-mode`: not provided. `ask-drew` only routes skills from this repo.
- `principle-*`: not provided. `design-principles` writes project principles.
- `architect`, `arena`, `interrogate`, `swarm`: not provided.
- `correct`, `no-comments`, `no-prose`, `blast-radius`: not provided as skills. `shift-left` can propose encodings. It does not recreate those skills.
- `unslop`, `technical-writing`, `no-prose`: not provided.

If pstack is absent, say so and use the fill-in from this repo. Do not invent a pstack skill.
