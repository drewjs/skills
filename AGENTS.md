# drewjs/skills

## Vocabulary

- **Skill**: a `SKILL.md` directory invoked by name or by the model.
- **Bucket**: a top-level grouping under `skills/`: `engineering/`, `misc/`, or `experimental/`.
- **Public**: lives in `engineering/` or `misc/`, listed in `README.md`, installed by `npx skills add drewjs/skills`.
- **Experimental**: lives in `skills/experimental/`, marked `metadata.internal: true`, never listed, never installed by a bare `npx skills add`.
- **Repo-local skill**: lives in `.agents/skills/`, surfaced via the `.claude/skills` symlink, marked `metadata.internal: true`, loads only when working in this repo.

## Layout

`skills/<bucket>/<skill-name>/SKILL.md`.

Vendored public skills are pinned in `sources.json`. Run `scripts/sync-skills.sh` to refresh the copies under each entry's `dest`.

`.agents/skills/pr` is a symlink to `../../skills/engineering/pr` so the public `pr` skill is usable while working in this repo. Do not copy `pr` into `.agents/skills/`.

## Invariants

- Every public skill appears in `README.md`.
- Nothing from `experimental/` or `.agents/skills/` appears in `README.md`.
- Every skill under `.agents/skills/` and `skills/experimental/` has `metadata.internal: true`, except a symlink whose real path is a public skill.
- Public skills are not internal.
- Every `sources.json` entry has matching `dest/SOURCE.json` and `dest/LICENSE`.

## Install

Public install is `npx skills add drewjs/skills`. A bare `-y` installs only public skills. Internal skills stay hidden unless `INSTALL_INTERNAL_SKILLS=1`.

## Workflow

- Run `scripts/sync-skills.sh` after changing `sources.json`.
- Run `scripts/check-skills.sh` after touching a skill, `sources.json`, or the README.
- Test an experimental skill locally with `scripts/link-skills.sh`.
- Skills default to user-invoked (`disable-model-invocation: true`) unless the agent must reach them autonomously.
