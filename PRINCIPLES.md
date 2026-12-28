# Principles

- Boris Cherny: keep agent instructions short. `scripts/check-skills.sh` fails when `AGENTS.md` exceeds 32 lines.
- Boris Cherny: skip comment slop. Scripts and skills keep a comment only when the constraint is not already in the code.
- poteto / Lauren Tan: prove the real artifact. `/verify` drives `npx skills` and the repo helpers before a PR.
- poteto / Lauren Tan: encode a repeated rule as a check. `scripts/check-skills.sh` owns layout, README, provenance, and track rules.
- Addy Osmani: every skill stays measurable. Fixtures live under `evals/<skill>/`. `scripts/run-evals.sh --tier 1` runs on every PR.
- Addy Osmani: keep names distinct across installed stacks. `pstack-reserved.txt` and the `principle-*` prefix fail CI on a collision.
- Public skills live in `skills/engineering/` and `skills/misc/`. Bare `npx skills add drewjs/skills` installs only those.
- Personal skills live in `skills/personal/` with `metadata.internal: true`. Bare `--list` hides them. Install with `--skill <name> -g`.
- Experimental drafts live in `skills/experimental/` with `metadata.internal: true`. Test them locally with `scripts/link-skills.sh`.
- Vendored copies match `sources.json`, including `dest/SOURCE.json` and `dest/LICENSE`.
- Tier 2 evals stay on demand. Specs live in `evals/<skill>/evals.json`. Run `scripts/run-evals.sh --tier 2 --skill <name>` or `--all` when a Grok headless runner is configured.
