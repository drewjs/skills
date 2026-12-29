# Personal track

The personal track keeps `skills/personal/repo-doctor` and `skills/personal/setup-repo` in the tree and hides those skills from a bare `npx skills add`.

## Sub-features

- `personal-dir` requires `skills/personal/` to exist.
- `personal-skill` requires `skills/personal/repo-doctor/SKILL.md` and `skills/personal/setup-repo/SKILL.md`.
- `personal-hidden` keeps personal skill names off public `--list`.

## How to get to it (user POV)

- List `skills/personal/` from the repository root.
- Run `npx skills add . --list --no-telemetry`.
- Install one personal skill with `npx skills add drewjs/skills --skill <name> -g`.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.

- **Confirm the track directory.** Run `.agents/skills/repo-verify/helpers/drive.sh personal-track`. The helper requires `skills/personal/`, `skills/personal/repo-doctor/SKILL.md`, and `skills/personal/setup-repo/SKILL.md`, then runs public `--list`. Public `--list` names `pr`, `shift-left`, `create-eval`, `project-goals`, `design-principles`, `empirical-research`, `evolve-skill`, `independent-review`, `rank-backlog`, and `ask-drew` and does not name a personal skill.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/personal-track.txt`. The transcript shows the directory listing and the public list.

## Gotchas

- A personal skill without `metadata.internal: true` appears in public `--list`. The CLI hides only internal skills.
