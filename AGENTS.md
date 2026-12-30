# drewjs/skills

Read `PRINCIPLES.md` for the repo rules.
`scripts/check-skills.sh` enforces those rules.
Keep this file at or under 32 lines.

## Vocabulary

- **Skill**: a `SKILL.md` directory invoked by name or by the model.
- **Public**: `skills/engineering/` or `skills/misc/`. Listed in `README.md`. Bare `npx skills add drewjs/skills` installs these.
- **Personal**: `skills/personal/`. `metadata.internal: true`. Listed in `README.md`. Hidden from bare add and `--list`. Install with `--skill <name> -g`.
- **Experimental**: `skills/experimental/`. Internal drafts. Never listed in `README.md`.
- **Repo-local**: `.agents/skills/`. Internal. Loads only while working in this repo.

## Layout

`skills/<bucket>/<skill-name>/SKILL.md`. Vendored skills pin in `sources.json`. Refresh with `scripts/sync-skills.sh`. `.agents/skills/pr`, `.agents/skills/create-eval`, `.agents/skills/project-goals`, `.agents/skills/design-principles`, `.agents/skills/empirical-research`, `.agents/skills/rank-backlog`, `.agents/skills/planted-bugs`, `.agents/skills/ask-drew`, `.agents/skills/ui-cleanup`, and `.agents/skills/writing-for-agents` symlink to the matching shipped skills.

## Invariants

- Every public and personal skill appears in the generated `README.md` index. Experimental drafts do not. Public skills are not internal.
- Personal, experimental, and repo-local skills set `metadata.internal: true`, except a symlink to a public skill.
- No skill name matches `reserved.txt` or a `principle-*` prefix.
- Every `sources.json` entry has matching `dest/SOURCE.json` and `dest/LICENSE`.

## Workflow

- After touching a skill, `sources.json`, `index-overrides.json`, `README.md`, or evals, run `scripts/generate-readme-index.py`, then `scripts/check-skills.sh`.
- Run `scripts/run-evals.sh` for Tier 1 evals. Skills default to `disable-model-invocation: true`.
