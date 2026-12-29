# Repo checks

Repo checks let a maintainer run `scripts/check-skills.sh` and see whether skills, provenance, tracks, the reserved-name gate, the `AGENTS.md` line cap, shell and Python syntax, and the install smoke test still hold.

## Sub-features

- `check-run` runs the repo check script from the root.
- `check-pass` exits 0 and prints `ok: all skill checks passed`.

## How to get to it (user POV)

- Run `scripts/check-skills.sh` from the repository root.
- Open a pull request or push to `main` and wait for the `check` workflow.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.

- **Run checks.** Run `.agents/skills/repo-verify/helpers/drive.sh check-skills`. The helper runs `scripts/check-skills.sh`. Exit code `0` and stdout contain `ok: all skill checks passed`.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/check-skills.txt`. The transcript shows the command, the smoke-install success line, and the final ok line.

## Gotchas

- `check-skills.sh` also runs `scripts/smoke-install.sh`. A smoke failure fails this feature.
- The script needs network for `npx skills`.
