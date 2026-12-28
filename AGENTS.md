# drewjs/skills

Read `PRINCIPLES.md` for the three pillars.
`scripts/check-skills.sh` enforces those rules.
Keep this file at or under 32 lines.

## Vocabulary

- **Skill**: a `SKILL.md` directory invoked by name or by the model.
- **Public**: `skills/engineering/` or `skills/misc/`. Listed in `README.md`. Bare `npx skills add drewjs/skills` installs these.
- **Personal**: `skills/personal/`. `metadata.internal: true`. Hidden from bare add and `--list`. Install with `--skill <name> -g`.
- **Experimental**: `skills/experimental/`. Internal drafts. Never listed in `README.md`.
- **Repo-local**: `.agents/skills/`. Internal. Loads only while working in this repo.

## Layout

`skills/<bucket>/<skill-name>/SKILL.md`. Vendored public skills pin in `sources.json`. Refresh with `scripts/sync-skills.sh`. `.agents/skills/pr`, `.agents/skills/shift-left`, `.agents/skills/create-eval`, and `.agents/skills/project-goals` symlink to the matching public skills.

## Invariants

- Every public skill appears in `README.md` and is not internal.
- Personal, experimental, and repo-local skills set `metadata.internal: true`, except a symlink to a public skill.
- No skill name matches `pstack-reserved.txt` or a `principle-*` prefix.
- Every `sources.json` entry has matching `dest/SOURCE.json` and `dest/LICENSE`.

## Workflow

- Run `scripts/check-skills.sh` after touching a skill, `sources.json`, `README.md`, or evals.
- Run `scripts/run-evals.sh` for Tier 1 evals. Skills default to `disable-model-invocation: true`.
