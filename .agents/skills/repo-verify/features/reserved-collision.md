# Reserved-name collision gate

The collision gate lets a maintainer confirm this repo rejects a skill whose name matches a reserved slash-command or skill name.

## Sub-features

- `collision-reject` creates a temporary `poteto-mode` skill, runs `scripts/check-skills.sh`, and requires a non-zero exit.
- `collision-clean` removes the temporary skill and leaves the tree as it found it.

## How to get to it (user POV)

- Add a skill named after a reserved name and run `scripts/check-skills.sh`.
- Open a pull request and wait for the `check` workflow.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.
- `skills/personal/poteto-mode` does not already exist.

- **Reject a colliding name.** Run `.agents/skills/repo-verify/helpers/drive.sh reserved-collision`. The helper writes a temporary `skills/personal/poteto-mode/SKILL.md` with `metadata.internal: true`, runs `scripts/check-skills.sh`, and requires a non-zero exit whose output mentions `poteto-mode` and the reserved `pstack` source.
- **Clean up.** The same drive deletes the temporary skill directory. `skills/personal/poteto-mode` is gone.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/reserved-collision.txt`. The transcript shows the failing check and the cleanup.

## Gotchas

- The temporary skill must set `metadata.internal: true` so the only new failure is the name collision.
- Leave no `poteto-mode` directory behind, including after a failed drive.
