# List public skills

List public skills lets a user run `npx skills add . --list --no-telemetry` from the repo root and see only public skills.

## Sub-features

- `list-public` shows `pr`, `shift-left`, `create-eval`, `project-goals`, `design-principles`, `empirical-research`, `evolve-skill`, `independent-review`, `rank-backlog`, and `ask-drew` and hides internal skills, including every skill under `skills/personal/`.
- `list-internal` with `INSTALL_INTERNAL_SKILLS=1` also shows `new-skill`, `repo-verify`, and any personal skills.

## How to get to it (user POV)

- Run `npx skills add drewjs/skills --list` against the published repo.
- Run `npx skills add . --list --no-telemetry` from a local checkout.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.
- `INSTALL_INTERNAL_SKILLS` is unset.

- **List public skills.** Run `.agents/skills/repo-verify/helpers/drive.sh list-public-skills`. The helper runs `npx skills add . --list --no-telemetry`. Stdout names `pr`, `shift-left`, `create-eval`, `project-goals`, `design-principles`, `empirical-research`, `evolve-skill`, `independent-review`, `rank-backlog`, and `ask-drew`. Stdout does not name `new-skill`, `repo-verify`, `hello`, or any directory under `skills/personal/` that contains `SKILL.md`.
- **List internal skills.** The same drive then runs `INSTALL_INTERNAL_SKILLS=1 npx skills add . --list --no-telemetry`. Stdout names `pr`, `shift-left`, `create-eval`, `project-goals`, `design-principles`, `empirical-research`, `evolve-skill`, `independent-review`, `rank-backlog`, `ask-drew`, `new-skill`, `repo-verify`, and every personal skill directory that contains `SKILL.md`.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/list-public-skills.txt`. The transcript shows both commands and both lists.

## Gotchas

- `--json` cannot be combined with `--list`.
- The `.agents/skills/pr` symlink must not make `--list` report `pr` twice.
