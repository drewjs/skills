# Install public skills

Install public skills lets a user run a bare `npx skills add` in a fresh project and receive only public skills.

## Sub-features

- `install-public` installs `pr`, `shift-left`, `create-eval`, `project-goals`, `design-principles`, `empirical-research`, `evolve-skill`, `independent-review`, `rank-backlog`, and `ask-drew` into `.agents/skills/`.
- `install-no-leak` leaves `new-skill`, `repo-verify`, `hello`, experimental skills, and personal skills uninstalled.

## How to get to it (user POV)

- Run `npx skills add drewjs/skills` in a project.
- Run `npx skills add drewjs/skills -y --agent cursor` to skip prompts.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.
- The install target is a temp directory, not this checkout.

- **Install into a temp project.** Run `.agents/skills/repo-verify/helpers/drive.sh install-public-skills`. The helper runs `scripts/smoke-install.sh`, which creates a temp directory and runs `npx skills add <repo> -y --no-telemetry --agent cursor`.
- **Confirm installed set.** The temp project's `.agents/skills/` contains exactly the public skills under `skills/engineering/` and `skills/misc/`, including `pr`, `shift-left`, `create-eval`, `project-goals`, `design-principles`, `empirical-research`, `evolve-skill`, `independent-review`, `rank-backlog`, and `ask-drew`. It contains executable `.agents/skills/shift-left/scripts/scan-shift-left.sh`, `.agents/skills/create-eval/scripts/validate-eval-spec.py`, `.agents/skills/project-goals/scripts/check-goals.py`, `.agents/skills/design-principles/scripts/check-principles.py`, and `.agents/skills/empirical-research/scripts/check-note.py`. It contains `.agents/skills/ask-drew/references/catalog.md`. It does not contain `repo-doctor` or `setup-repo`.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/install-public-skills.txt`. The transcript shows the smoke command and `ok: smoke install passed`.

## Gotchas

- Installing into this checkout would write `.agents/skills/` beside repo-local skills. Always use the temp directory.
- Project installs land in `.agents/skills/`.
