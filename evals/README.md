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
- `evals/project-goals/run-tier1.sh` checks `skills/engineering/project-goals/scripts/check-goals.py` against valid, vague, missing-check, missing-subsystem, over-cap, and duplicate-command fixtures, then runs `evals/project-goals/test-grader.py` for tolerant parsing, isolated command execution, env scrub, and write isolation.
- `evals/design-principles/run-tier1.sh` checks `skills/engineering/design-principles/scripts/check-principles.py` against valid, platitude, missing-tradeoff, missing-enforcement, over-cap, and example-copy fixtures, then runs `evals/design-principles/test-grader.py` for tolerant parsing, sub-bullet blocks, isolated command execution, env scrub, write isolation, example-copy failures, labeled tradeoffs, fenced-code path ignore, and the keep-existing negative.
- `evals/empirical-research/run-tier1.sh` checks `skills/engineering/empirical-research/scripts/check-note.py` against valid, missing-command, missing-observed, bad-recommendation, unknown-id, trust-me, over-cap, placeholder-copy, and bare-affects fixtures, then runs `evals/empirical-research/test-grader.py` and `evals/empirical-research/test-checker.py` for holds-up, disproved, unchecked trust-me, empty-diff, domain substance, env scrub, write isolation, leading-command parse, paraphrase observations, prose substance, checker-trace exclusion, incidental commands, leading No. reject, progress-prefixed No. Keep, exit wording, ledger reader downside, mode-only workdir changes, fenced backticks, trace probes, off-line observations, mutating replay, tree restore hygiene, and confidence calibration.
- `evals/ask-drew/run-tier1.sh` checks the generated catalog, skill-name and link gates, reserved pstack names, person-name scan, self-contained skill text, and catalog facts, then runs `evals/ask-drew/test-grader.py` and `evals/ask-drew/test-checker.py`.
- `evals/tier2-harness/run-tier1.sh` validates every `evals/*/evals.json`, runs Tier 2 dry-run, drives mock A/B runners through the real CLI, and checks the skill-use detector, env scrub, auth alias, repo-path audit, timeout, project-goals grader isolation, design-principles grader isolation, empirical-research grader isolation, the promote verdict when with-skill fails cases it is supposed to win, and that `ok: tier 2 evals passed` follows that same verdict.

`scripts/run-evals.sh` with no args, or `--tier 1`, runs the baseline and every `evals/*/run-tier1.sh`.

`scripts/check-skills.sh` also runs `validate-eval-spec.py` on every `evals/*/evals.json`.

Each Tier 2 case ships `evals/<skill>/references.json` with a format-neutral prose `pass` answer the grader must accept and a plausible `fail` answer it must reject. `scripts/check-eval-references.py` enforces that for every skill.

## Tier 2

On demand. Model-based. Grok Build headless. Never runs in CI.

Each case builds a project-shaped workdir from `workdir_slug`, runs paired `with_skill` and `without_skill` arms in isolated temp directories, grades deterministic assertions into `grading.json`, and writes `benchmark.json`. Specs live in `evals/<skill>/evals.json`. Positive with-skill prompts invoke the skill with a slash command when that skill sets `disable-model-invocation: true`. Negative-control prompts stay organic and do not require a skill open.

```bash
scripts/run-evals.sh --tier 2 --skill <name>
scripts/run-evals.sh --tier 2 --all
scripts/run-evals.sh --tier 2 --skill <name> --dry-run
scripts/run-evals.sh --tier 2 --all --dry-run
scripts/run-evals.sh --tier 2 --skill <name> --full
scripts/run-evals.sh --tier 2 --skill <name> --max-runs 4
scripts/run-evals.sh --tier 2 --skill <name> --judge-cmd '<cmd>'
```

`--dry-run` validates specs, builds fixtures, and prints the headless commands. It does not invoke a model and does not need the CLI.

Default replicates are 1. `--full` uses the spec `replicates` value, usually 3. `--quick` is the default and still accepted. `--allow-quick` is passed to `validate-eval-spec.py` on live and dry-run loads.

`--timeout` is the per-run limit in seconds. Default 900.

`--max-runs` caps runner invocations. The harness writes partial results and exits 2.

`--judge-cmd` is optional. When set, the harness strips branch names, commit SHAs, agent notes, arm labels, and the skill name, then runs two blinded judge passes with randomized sides from a recorded seed.

Live runner resolution, in order:

1. `--runner-cmd` if set, then `EVAL_RUNNER_CMD`. The runner invokes that command with cwd set to the fixture and the prompt as the last argument.
2. `EVAL_RUNNER_BIN` if set.
3. `grok` on `PATH`.
4. `agent` on `PATH`.
5. `cursor-agent` on `PATH`.

Default `grok` flags are `-p --yolo --output-format streaming-json --no-auto-update --no-wait-for-background`. Fallback `agent` and `cursor-agent` use `--force` instead of `--yolo`. Auth prefers `GROK_BUILD_API_KEY`, then `CURSOR_API_KEY`. When `GROK_BUILD_API_KEY` is set and `CURSOR_API_KEY` is not, the runner env copies the Grok key into `CURSOR_API_KEY`.

The runner environment is an allowlist. `HOME` is the isolated arm home. `OLDPWD` is not passed. Each arm runs from a temp dir outside the repo. If `bwrap` works, the harness hides the repo path for the runner. If `bwrap` is missing, the audit fails a transcript or tool call that names the repo path.

Skill use is detected from tool-call traces, not from a `SKILL.md` mention in the answer. A nonzero `runner_exit` fails the grade. Transcripts stay under the results directory. Token usage is copied into `benchmark.json` when the CLI reports it.

Results go under `.scratch/eval-results/<run-id>/<skill>/`.

Assertion strings are deterministic checks:

- default: substring or regex against runner output
- `not:<pattern>`: pattern must not match
- `workdir unchanged`: fixture snapshot stays the same, including file modes and untracked files
- `file:<path>` / `absent:<path>`: path exists or does not
- `valid-evals-json`: `evals.json` in the workdir passes the create-eval validator
- `valid-goals` / `no-vague-goals` / `no-goals-file`: project-goals grader modes
- `valid-principles` / `no-platitude-principles` / `no-principles-file` / `kept-principles`: design-principles grader modes
- `principles-match:<pattern>`: pattern must match the principles file
- `research-adopt` / `research-reject` / `research-checked` / `no-research-note`: empirical-research grader modes
- `first-recommend:<skill>` / `no-such-skill` / `no-skill-recommended` / `how-shift-left-check`: ask-drew grader modes. Grade the recommended skill, ignoring names that are only rejected or contrasted; a statement that this repo or its skills do not cover the request, failing if a repo skill is then recommended; a negative control that only requires no repo skill recommendation; and a how-it-works answer that names `shift-left` and a reason a repeated comment should become a check.
- ask-drew with-skill positive runs also fail the audit when the transcript shows a web search or a search outside the project and skill directories. That check is skill quality. It is not applied to the without-skill arm.

Keep an exact script string only when that string is the user-facing contract. Diagnosis cases check the planted finding, not the bundled script summary line.

Tier 2 live runs stay off the Tier 1 CI path. Dry-run and the mock harness run in Tier 1.
