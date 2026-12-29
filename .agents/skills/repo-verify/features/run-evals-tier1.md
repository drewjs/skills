# Tier 1 evals

Tier 1 evals let a maintainer run `scripts/run-evals.sh` and see the deterministic baseline pass, then see `evals/repo-doctor/run-tier1.sh`, `evals/setup-repo/run-tier1.sh`, `evals/shift-left/run-tier1.sh`, `evals/create-eval/run-tier1.sh`, `evals/project-goals/run-tier1.sh`, `evals/design-principles/run-tier1.sh`, `evals/empirical-research/run-tier1.sh`, `evals/evolve-skill/run-tier1.sh`, `evals/independent-review/run-tier1.sh`, `evals/rank-backlog/run-tier1.sh`, `evals/ask-drew/run-tier1.sh`, and `evals/tier2-harness/run-tier1.sh` pass.

## Sub-features

- `tier1-baseline` checks the `AGENTS.md` cap, the reserved-name file, and current skill names.
- `tier1-repo-doctor` runs `evals/repo-doctor/run-tier1.sh` and requires `ok: repo-doctor tier 1`.
- `tier1-setup-repo` runs `evals/setup-repo/run-tier1.sh` and requires `ok: setup-repo tier 1`.
- `tier1-shift-left` runs `evals/shift-left/run-tier1.sh` and requires `ok: shift-left tier 1`.
- `tier1-create-eval` runs `evals/create-eval/run-tier1.sh` and requires `ok: create-eval tier 1`.
- `tier1-project-goals` runs `evals/project-goals/run-tier1.sh` and requires `ok: project-goals tier 1`.
- `tier1-design-principles` runs `evals/design-principles/run-tier1.sh` and requires `ok: design-principles tier 1`.
- `tier1-empirical-research` runs `evals/empirical-research/run-tier1.sh` and requires `ok: empirical-research tier 1`.
- `tier1-evolve-skill` runs `evals/evolve-skill/run-tier1.sh` and requires `ok: evolve-skill tier 1`.
- `tier1-independent-review` runs `evals/independent-review/run-tier1.sh` and requires `ok: independent-review tier 1`.
- `tier1-rank-backlog` runs `evals/rank-backlog/run-tier1.sh` and requires `ok: rank-backlog tier 1`.
- `tier1-ask-drew` runs `evals/ask-drew/run-tier1.sh` and requires `ok: ask-drew tier 1`.
- `tier1-tier2-harness` runs `evals/tier2-harness/run-tier1.sh` and requires `ok: tier2-harness tier 1`.

## How to get to it (user POV)

- Run `scripts/run-evals.sh` from the repository root.
- Open a pull request and wait for the `check` workflow.

## Driving it with verify helpers

Preconditions:

- Launch printed `ready`.
- Doctor exited 0.

- **Run Tier 1.** Run `.agents/skills/repo-verify/helpers/drive.sh run-evals-tier1`. The helper runs `scripts/run-evals.sh`. Exit code `0` and stdout contain `ok: repo-doctor tier 1`, `ok: setup-repo tier 1`, `ok: shift-left tier 1`, `ok: create-eval tier 1`, `ok: project-goals tier 1`, `ok: design-principles tier 1`, `ok: empirical-research tier 1`, `ok: evolve-skill tier 1`, `ok: independent-review tier 1`, `ok: rank-backlog tier 1`, `ok: ask-drew tier 1`, `ok: tier2-harness tier 1`, and `ok: tier 1 evals passed`.
- **Proof.** Read `.scratch/verify-evidence/<run-id>/run-evals-tier1.txt`. The transcript shows the command, `ok: tier 1 baseline`, `ok: repo-doctor tier 1`, `ok: setup-repo tier 1`, `ok: shift-left tier 1`, `ok: create-eval tier 1`, `ok: project-goals tier 1`, `ok: design-principles tier 1`, `ok: empirical-research tier 1`, `ok: evolve-skill tier 1`, `ok: independent-review tier 1`, `ok: rank-backlog tier 1`, `ok: ask-drew tier 1`, `ok: tier2-harness tier 1`, and the final ok line.

## Gotchas

- Live Tier 2 needs `--tier 2 --skill <name>` or `--all` and a configured Grok CLI. Do not run a live Tier 2 model call as part of this feature.
- The Tier 1 harness already runs `--tier 2 --all --dry-run` and the mock runner cases.
- Version comparison uses `scripts/run-tier2.py --baseline-ref` or `--ablate` with `--change`. Default remains with-skill against without-skill. Do not run a live model call for that comparison in this feature.
