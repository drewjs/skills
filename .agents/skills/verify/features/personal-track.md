# Personal track

The personal track lets a maintainer keep `skills/personal/` in the tree while it is empty, and keeps any later personal skill hidden from a bare `npx skills add`.

## Sub-features

- `personal-dir` requires `skills/personal/` to exist.
- `personal-empty-ok` lets `scripts/check-skills.sh` pass while that directory has no skills.
- `personal-hidden` keeps personal skill names off public `--list` when any exist.

## How to get to it (user POV)

- List `skills/personal/` from the repository root.
- Run `npx skills add . --list --no-telemetry`.
- Install one personal skill with `npx skills add drewjs/skills --skill <name> -g`.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.

- **Confirm the track directory.** Run `.agents/skills/verify/helpers/drive.sh personal-track`. The helper requires `skills/personal/` and runs public `--list`. Public `--list` names `pr` and does not name a personal skill.
- **Empty directory.** If `skills/personal/` has no `SKILL.md`, the drive still exits 0.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/personal-track.txt`. The transcript shows the directory listing and the public list.

## Gotchas

- A personal skill without `metadata.internal: true` appears in public `--list`. The CLI hides only internal skills.
