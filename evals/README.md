# evals

Two tiers.

## Tier 1

Every PR. Free. Deterministic.

- Repo-wide structural checks live in `scripts/check-skills.sh` and the baseline inside `scripts/run-evals.sh`.
- Per-skill checks live in `evals/<skill>/run-tier1.sh` when a skill has fixtures.
- `evals/repo-doctor/run-tier1.sh` builds healthy and drifting fixture repos in temp dirs and checks `skills/personal/repo-doctor/scripts/audit-repo.sh`.
- `evals/setup-repo/run-tier1.sh` builds blank and healthy fixture repos in temp dirs and checks `skills/personal/setup-repo/scripts/plan-setup.sh`.
- `evals/shift-left/run-tier1.sh` builds tight and leaky fixture repos in temp dirs and checks `skills/engineering/shift-left/scripts/scan-shift-left.sh`.
- `evals/tier2-harness/run-tier1.sh` validates every `evals/*/tier2.json`, runs `scripts/run-evals.sh --tier 2 --all --dry-run`, and proves the mock runner pass, mutate, and missing-include cases.

`scripts/run-evals.sh` with no args, or `--tier 1`, runs the baseline and every `evals/*/run-tier1.sh`.

## Tier 2

On demand. Model-based. Grok headless.

Specs live in `evals/<skill>/tier2.json`. Each case builds a temp fixture, installs the skill, snapshots the tree, runs the prompt, and grades `must_include` and `must_not_include`.

```bash
scripts/run-evals.sh --tier 2 --skill <name>
scripts/run-evals.sh --tier 2 --all
scripts/run-evals.sh --tier 2 --all --dry-run
```

`--dry-run` builds fixtures, validates specs, prints the headless commands, and exits 0 without calling a model.

The default runner is `agent -p --force --output-format text`. If `agent` is missing, the runner tries `cursor-agent`. Override the binary with `EVAL_RUNNER_BIN`. Override the whole command with `EVAL_RUNNER_CMD`. The runner invokes that command with cwd set to the fixture and the prompt as the last argument.

Results land under `.scratch/eval-results/`.

Live Tier 2 exits with a CLI install and auth hint when `agent` and `cursor-agent` are missing. That failure stays off the Tier 1 CI path.
