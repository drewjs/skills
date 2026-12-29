# AGENTS.md line cap

The line cap lets a maintainer confirm `AGENTS.md` stays at or under 32 lines and that `scripts/check-skills.sh` enforces that cap.

## Sub-features

- `cap-count` reports the current `AGENTS.md` line count.
- `cap-pass` keeps the count at or under 32.

## How to get to it (user POV)

- Run `wc -l AGENTS.md` from the repository root.
- Run `scripts/check-skills.sh` and watch for a line-cap failure.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.

- **Count lines.** Run `.agents/skills/repo-verify/helpers/drive.sh agents-line-cap`. The helper prints `wc -l AGENTS.md`. The count is at most 32.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/agents-line-cap.txt`. The transcript shows the count and `ok: AGENTS.md line cap`.

## Gotchas

- `wc -l` on macOS pads the count with spaces. The helper strips that padding.
