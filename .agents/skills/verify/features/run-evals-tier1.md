# Tier 1 evals

Tier 1 evals let a maintainer run `scripts/run-evals.sh` and see the deterministic baseline pass, then see `evals/repo-doctor/run-tier1.sh`, `evals/setup-repo/run-tier1.sh`, and `evals/shift-left/run-tier1.sh` pass.

## Sub-features

- `tier1-baseline` checks the `AGENTS.md` cap, the reserved-name file, and current skill names.
- `tier1-repo-doctor` runs `evals/repo-doctor/run-tier1.sh` and requires `ok: repo-doctor tier 1`.
- `tier1-setup-repo` runs `evals/setup-repo/run-tier1.sh` and requires `ok: setup-repo tier 1`.
- `tier1-shift-left` runs `evals/shift-left/run-tier1.sh` and requires `ok: shift-left tier 1`.

## How to get to it (user POV)

- Run `scripts/run-evals.sh` from the repository root.
- Open a pull request and wait for the `check` workflow.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.

- **Run Tier 1.** Run `.agents/skills/verify/helpers/drive.sh run-evals-tier1`. The helper runs `scripts/run-evals.sh`. Exit code `0` and stdout contain `ok: repo-doctor tier 1`, `ok: setup-repo tier 1`, `ok: shift-left tier 1`, and `ok: tier 1 evals passed`.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/run-evals-tier1.txt`. The transcript shows the command, `ok: tier 1 baseline`, `ok: repo-doctor tier 1`, `ok: setup-repo tier 1`, `ok: shift-left tier 1`, and the final ok line.

## Gotchas

- Tier 2 needs `--tier 2 --skill <name>` and a configured Grok CLI. Do not run Tier 2 as part of this feature.
