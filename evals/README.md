# evals

Two tiers.

## Tier 1

Every PR. Free. Deterministic.

- Repo-wide structural checks live in `scripts/check-skills.sh` and the baseline inside `scripts/run-evals.sh`.
- Per-skill checks live in `evals/<skill>/run-tier1.sh` when a skill has fixtures.
- `evals/repo-doctor/run-tier1.sh` builds healthy and drifting fixture repos in temp dirs and checks `skills/personal/repo-doctor/scripts/audit-repo.sh`.
- `evals/setup-repo/run-tier1.sh` builds blank, healthy, and short-pointer fixture repos in temp dirs and checks `skills/personal/setup-repo/scripts/plan-setup.sh`.
- `evals/shift-left/run-tier1.sh` builds tight, leaky, and quoted-fixture repos in temp dirs and checks `skills/engineering/shift-left/scripts/scan-shift-left.sh`.
- `evals/create-eval/run-tier1.sh` checks `skills/engineering/create-eval/scripts/validate-eval-spec.py` against valid, blinding-leak, holdout, negative-control, and replicates fixtures.
- `evals/tier2-harness/run-tier1.sh` validates every `evals/*/tier2.json`, runs Tier 2 dry-run, and drives mock runners through the real CLI.

`scripts/run-evals.sh` with no args, or `--tier 1`, runs the baseline and every `evals/*/run-tier1.sh`.

## Tier 2

On demand. Model-based. Grok headless.

Each case builds a fixture repo, installs the skill into the fixture and a temp `HOME`, then grades the runner output. Specs live in `evals/<skill>/tier2.json`.

```bash
scripts/run-evals.sh --tier 2 --skill <name>
scripts/run-evals.sh --tier 2 --all
scripts/run-evals.sh --tier 2 --skill <name> --dry-run
scripts/run-evals.sh --tier 2 --all --dry-run
```

`--dry-run` validates specs, builds fixtures, installs skills, and prints the headless commands. It does not invoke a model and does not need the CLI.

Live runner resolution, in order:

1. `EVAL_RUNNER_CMD` if set. The runner invokes that command with cwd set to the fixture and the prompt as the last argument.
2. `EVAL_RUNNER_BIN` if set, then `-p --force --output-format text`.
3. `agent` on `PATH`.
4. `cursor-agent` on `PATH`.

`--force` is required so a `read_only` case can fail when the model edits files.

Results go under `.scratch/eval-results/<run-id>/`.

Tier 2 live runs stay off the Tier 1 CI path. Dry-run and the mock harness run in Tier 1.
