# Principles

- Keep agent instructions short. `scripts/check-skills.sh` fails when `AGENTS.md` exceeds 32 lines.
- Skills stay lean by default; a longer one is fine when it measures better.
- Skip comment slop. Scripts and skills keep a comment only when the constraint is not already in the code.
- Prove the real artifact. `/repo-verify` drives `npx skills` and the repo helpers before a PR.
- Encode a repeated rule as a check. `scripts/check-skills.sh` owns layout, README, provenance, and track rules.
- Every skill stays measurable. Fixtures live under `evals/<skill>/`. `scripts/run-evals.sh --tier 1` runs on every PR.
- A skill stays only when it beats the model without it; otherwise remove it.
- Keep names distinct across installed stacks. `reserved.txt` and the `principle-*` prefix fail CI on a collision.
- Public skills live in `skills/engineering/` and `skills/misc/`. Bare `npx skills add drewjs/skills` installs only those.
- Personal skills live in `skills/personal/` with `metadata.internal: true`. The generated `README.md` index lists them. Bare `--list` hides them. Install with `--skill <name> -g`.
- Experimental drafts live in `skills/experimental/` with `metadata.internal: true`. Test them locally with `scripts/link-skills.sh`.
- Vendored copies match `sources.json`, including `dest/SOURCE.json` and `dest/LICENSE`. Each pin has a Credits link to its original.
- Tier 2 evals stay on demand. Specs live in `evals/<skill>/evals.json`. Run `scripts/run-evals.sh --tier 2 --skill <name>` or `--all` when a Grok Build headless runner is configured.
