# evals

Two tiers.

## Tier 1

Every PR. Free. Deterministic.

- Repo-wide structural checks live in `scripts/check-skills.sh` and the baseline inside `scripts/run-evals.sh`.
- Per-skill checks live in `evals/<skill>/run-tier1.sh` when a skill has fixtures.
- `evals/repo-doctor/run-tier1.sh` builds healthy and drifting fixture repos in temp dirs and checks `skills/personal/repo-doctor/scripts/audit-repo.sh`.
- `evals/setup-repo/run-tier1.sh` builds blank, healthy, and short-pointer fixture repos in temp dirs and checks `skills/personal/setup-repo/scripts/plan-setup.sh`.
- `evals/shift-left/run-tier1.sh` builds tight, leaky, and quoted-fixture repos in temp dirs and checks `skills/engineering/shift-left/scripts/scan-shift-left.sh`.
- `evals/create-eval/run-tier1.sh` checks `skills/engineering/create-eval/scripts/validate-eval-spec.py` against valid, blinding-leak, underscore-slug, holdout, negative-control, and replicates fixtures.
- `evals/tier2-harness/run-tier1.sh` validates every `evals/*/evals.json`, runs Tier 2 dry-run, and drives mock A/B runners through the real CLI.

`scripts/run-evals.sh` with no args, or `--tier 1`, runs the baseline and every `evals/*/run-tier1.sh`.

`scripts/check-skills.sh` also runs `validate-eval-spec.py` on every `evals/*/evals.json`.

## Tier 2

On demand. Model-based. Grok headless. Never runs in CI.

Each case builds a project-shaped workdir from `workdir_slug`, runs paired `with_skill` and `without_skill` arms in isolated temp directories, grades deterministic assertions into `grading.json`, and writes `benchmark.json`. Specs live in `evals/<skill>/evals.json`.

```bash
scripts/run-evals.sh --tier 2 --skill <name>
scripts/run-evals.sh --tier 2 --all
scripts/run-evals.sh --tier 2 --skill <name> --dry-run
scripts/run-evals.sh --tier 2 --all --dry-run
scripts/run-evals.sh --tier 2 --skill <name> --quick
scripts/run-evals.sh --tier 2 --skill <name> --judge-cmd '<cmd>'
```

`--dry-run` validates specs, builds fixtures, and prints the headless commands. It does not invoke a model and does not need the CLI.

`--quick` overrides replicates to 1 and passes `--allow-quick` to `validate-eval-spec.py`.

`--judge-cmd` is optional. When set, the harness strips branch names, commit SHAs, agent notes, and arm labels, then runs swapped AB and BA judge passes.

Live runner resolution, in order:

1. `--runner-cmd` if set, then `EVAL_RUNNER_CMD`. The runner invokes that command with cwd set to the fixture and the prompt as the last argument.
2. `EVAL_RUNNER_BIN` if set, then `-p --force --output-format text`.
3. `agent` on `PATH`.
4. `cursor-agent` on `PATH`.

`--force` is required so a mutating run can fail a `workdir unchanged` assertion.

Results go under `.scratch/eval-results/<run-id>/<skill>/`.

Assertion strings are deterministic checks:

- default: substring or regex against runner output
- `not:<pattern>`: pattern must not match
- `workdir unchanged`: fixture snapshot stays the same
- `file:<path>` / `absent:<path>`: path exists or does not
- `valid-evals-json`: `evals.json` in the workdir passes the create-eval validator

Tier 2 live runs stay off the Tier 1 CI path. Dry-run and the mock harness run in Tier 1.
