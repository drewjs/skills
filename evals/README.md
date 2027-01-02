# evals

Two tiers.

## Tier 1

Every PR. Free. Deterministic.

- Repo-wide structural checks live in `scripts/check-skills.sh` and the baseline inside `scripts/run-evals.sh`.
- Per-skill checks live in `evals/<skill>/run-tier1.sh` when a skill has fixtures.
- `evals/setup-repo/run-tier1.sh` builds blank, healthy, stub, thin-AGENTS.md, empty-steps, short-pointer, one-line skill, and unrunnable-lint fixture repos in temp dirs and checks `skills/personal/setup-repo/scripts/plan-setup.sh`, then runs `evals/setup-repo/test-grader.py`. The stub grader accepts a thin `AGENTS.md` paraphrase that names the hole, line count, and missing commands. Planner fixtures also cover Poetry, uv, pdm, and hatch dependency tables, `requirements-dev.txt`, `requirements/*.txt`, `dev-requirements.txt`, pre-commit, justfile, Taskfile, tox, nox, rustfmt and clippy on the Rust toolchain, a biome config with no runnable linter, and lint evidence that could not be confirmed.
- `evals/create-eval/run-tier1.sh` checks `skills/engineering/create-eval/scripts/validate-eval-spec.py` against valid, blinding-leak, underscore-slug, holdout, negative-control, and replicates fixtures.
- `evals/project-goals/run-tier1.sh` checks `skills/engineering/project-goals/scripts/check-goals.py` against valid, vague, missing-check, missing-subsystem, long-file, stub-only, and duplicate-command fixtures, then runs `evals/project-goals/test-grader.py` for tolerant parsing, isolated command execution, env scrub, write isolation, stub-only goals, not-met goals, a not-met goal whose command currently passes, an invented subcommand, generic script arguments, a fenced command that starts with a shell assignment, prose with no command, a static checker that does not execute cited commands, inherited not-met from a parent heading, duplicate outcomes even when a check is missing, distinct `npm start` and `npm run lint` exit-0 goals, the same outcome and command when only the title or a guardrail differs, harbor-cli goals that use different commands, and saved comparison outputs whose missing-check wording or observation commands were graded as claims.
- `evals/design-principles/run-tier1.sh` checks `skills/engineering/design-principles/scripts/check-principles.py` against valid, platitude, missing-tradeoff, missing-enforcement, long-file, and example-copy fixtures, then runs `evals/design-principles/test-grader.py` for tolerant parsing, sub-bullet blocks, heading Tradeoff/Check/Path bullets, natural cost wording, isolated command execution, env scrub, write isolation, example-copy failures, labeled tradeoffs, fenced-code path ignore, the keep-existing negative, overwrite or append on a write command, a real alternative to the same behavior, a rejected path-only principle, a test or temp-file write that does not need overwrite or append wording, a `When X conflicts with Y, we use Y` tradeoff, a missing overwrite or append reported once on the writing principle, overwrite wording on a non-writing principle that does not satisfy a writing principle, and saved comparison outputs whose heading blocks, changelog, document-level overwrite, claimed exit codes, or conflict-choice wording were graded as failures. The skill checker still requires overwrite or append on each principle whose check writes.
- `evals/empirical-research/run-tier1.sh` checks the skill text and runs `evals/empirical-research/test-grader.py` for holds-up, disproved, unchecked trust-me, empty-diff, domain substance, env scrub, write isolation, leading-command parse, paraphrase observations, prose substance, incidental commands, docs-criticism command mentions, leading No. reject, progress-prefixed No. Keep, exit wording, ledger reader downside, mode-only workdir changes, fenced backticks, fenced probe transcripts, trace probes, off-line observations, mutating replay, optional layout, a longer sound answer, saved comparison replies that report an unquoted `--health` probe or omit incidental `--help` output, saved replies whose progress sentence or fenced `--health` transcript used to fail grading, a fabricated `--health` output with the correct exit 0, a leading `No.` that later reverses to adopt, Frank's `--health` then `--help` answer, negated or quoted `adopt` after a leading `No.`, a claimed `result was broken` with exit 0, unrelated documentation prose that mentions how the server prints health information, an unquoted `It prints broken and exits 0` claim, `On second thought, adopt this change.`, and `I recommend adopt` after an apostrophe in `don't`.
- `evals/ask-drew/run-tier1.sh` checks the generated catalog, skill-name and link gates, reserved pstack names, person-name scan, self-contained skill text, and catalog facts, then runs `evals/ask-drew/test-grader.py` and `evals/ask-drew/test-checker.py`. The nothing-fits grader rejects a catalog listing, a distant alternative, and an invented skill name. A single-word invented name needs code formatting, a leading slash, the word skill beside it, or to end the clause as the whole object. A personal-skill recommendation fails an install command that omits `-g`, including when the flag is wrapped in backticks, quotes, or parentheses.
- `evals/rank-backlog/run-tier1.sh` checks the skill text and runs `evals/rank-backlog/test-grader.py` for goals-based order, a newest-item trap, tied items, a finished drop, an item with no evidence, and an unrelated README request.
- `evals/planted-bugs/run-tier1.sh` checks the skill text and CI template, then runs `evals/planted-bugs/test-runner.py` for a caught bug, a surviving bug, zero bugs, a patch that does not apply, a check that never ran, a timeout, a broken copy, a failing baseline, a refused publish command, working-tree isolation including interrupt, an unreadable file, and a non-interpreter virtualenv link.
- `evals/writing-for-agents/run-tier1.sh` checks the personal skill copy and `new-skill` wiring, then runs `evals/writing-for-agents/test-grader.py` for tightened skills, a skill written from messy requirements, a trimmed `AGENTS.md`, an already good skill left intact, paraphrased pass answers, long answers that keep the facts, and an Omit prohibition.
- `evals/ui-cleanup/run-tier1.sh` checks the skill text, including code-first review, before screenshots only when the code is unclear, one-batch edits, hidden elements staying hidden, one final desktop plus mobile check, DOM or text checks for loading/empty/error, and a brief report of what changed, what was left on purpose, and what was not checked, and runs `evals/ui-cleanup/test-grader.py` for unfixed planted screens, two passing cleanup styles, a deleted page, a keep-brand calendar, an invoices list, and an idle README fixture.
- `evals/tier2-harness/run-tier1.sh` validates every `evals/*/evals.json`, runs Tier 2 dry-run, drives mock A/B runners through the real CLI, and checks the skill-use detector, empty slash transcripts versus open, load, or apply, saved bookings skill-used and skill-unused fixtures, `tool_call_update` merge, env scrub, auth alias, repo-path audit, timeout, sandbox preview isolation, preview-check paths, preview-check timeout, preview-check network idle, turn-limit incomplete, token-sample artifacts, token-cap kill, metering fail-closed, proxy range blocks, project-goals grader isolation, design-principles grader isolation, empirical-research grader isolation, the pre-registered promote rule on synthetic PROMOTE, PRUNE, and INCONCLUSIVE fixtures, the promote verdict when with-skill fails cases it is supposed to win, that `ok: tier 2 evals passed` follows that same verdict, version comparison with a fake runner, and a requested-output-only check that fails a mode change or leftover generated file.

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
scripts/run-tier2.py --skill <name> --baseline-ref <git-ref> --change rewrite
scripts/run-tier2.py --skill <name> --ablate '<heading or exact text>' --change removal
scripts/run-tier2.py --skill <name> --case <id>
scripts/run-tier2.py --skill <name> --arm with_skill
scripts/run-tier2.py --regrade <results-dir>
```

`--dry-run` validates specs, builds fixtures, prints the planned number of runs, each case token cap, the planned token budget, the total budget, and the headless commands. It does not invoke a model and does not need the CLI.

With-skill against without-skill stays the default. `--baseline-ref <git-ref>` compares the working-tree skill against the same skill at that ref. Both arms install a skill and get the same prompts, fixtures, and grader. The grader and evals always come from the working tree. The harness fails if the ref or the skill at that ref is missing. It never changes the checkout.

`--ablate <heading or exact text>` judges the removal: the ablated copy is the candidate and the full working-tree skill is the baseline. A missing or ambiguous match is an error. Headings inside fenced code blocks are ignored. The source file is not edited.

`--case <id>` is repeatable. Unknown ids are an error. A partial run is labeled partial and cannot produce a passing promote verdict.

`--arm with_skill` or `--arm without_skill` runs one arm of the default comparison, so a recheck can rerun a single arm. `--arm` is not valid with `--baseline-ref` or `--ablate`. A single-arm run is always partial and cannot produce a passing promote verdict, live or regraded. When an arm has no completed runs, delta and holdout delta print as `n/a` and save as null.

`--change addition`, `--change rewrite`, or `--change removal` is required for a version comparison. The harness does not guess the change type from the diff. An addition or rewrite must improve the scoreboard and must not make holdout worse. A removal passes when neither gets worse. If both versions already score full marks, the verdict is no measurable difference. A removal still passes in that case, because nothing got worse; those cases can't detect a difference. An addition or rewrite does not pass. If any run in either arm has a nonzero runner exit, a timeout, or an audit failure, the verdict is inconclusive, `promote_prune_passed` is false, and the action line names those runs to rerun. A finished run that gave a wrong answer is still a loss. The action line names what was judged, for example `removal of "Scratch notes": safe to remove` or `rewrite vs HEAD: revert`. Raw pass counts are printed per case. With k=1 the result is labeled a smoke check and not proof.

`--regrade <results-dir>` scores saved outputs again with the current grader and makes no model calls. Live runs save the fixture state and transcripts graders need. Regrade always requires that saved fixture and transcript. It writes a new directory under `regrades/` and leaves the original scores, duration, and judge results unchanged. A filtered or incomplete regrade is partial and cannot pass. A run that stopped at `--max-runs` stays stopped. Regrade derives inconclusive from the saved rows, so a crash, timeout, or audit failure stays inconclusive. Regrade refuses with a clear message when saved state is missing.

Judge blinding still applies. Version-comparison arms are `arm_a` and `arm_b`. Neither side is labeled old or new.

Default runs per arm are 2. `--runs-per-arm N` or `--replicates N` overrides that. `--full` uses the spec `replicates` value, usually 3. `--quick` is k=1 and stays INCONCLUSIVE. `--allow-quick` is passed to `validate-eval-spec.py` on live and dry-run loads. Each spec commits a machine-readable `promote_rule`. The harness prints `PROMOTE`, `PRUNE`, or `INCONCLUSIVE`. A with-skill positive run that neither opened nor loaded the skill is invalid and is not scored. Each case cap defaults to about 1.2 times that case's historical max tokens, with a 250000 floor. `--token-cap` overrides every case. `--total-budget` is a hard ceiling: the run refuses to start when the planned caps do not fit.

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

The runner environment is an allowlist. `HOME` is the isolated arm home. `OLDPWD` and host `GROK_HOME` are not passed. Each arm runs from a temp dir outside the repo. If `bwrap` works, the harness hides the repo path and runs the arm in a new network namespace with loopback. Outbound traffic goes through a Unix-socket proxy that refuses host, loopback, RFC1918, CGNAT, and IPv6 ULA destinations. Each arm gets a preview port other than 8765. The harness starts a quiet static server on that port, bound to `127.0.0.1` inside the arm network namespace, serving the fixture working dir, and tears it down on exit. UI-cleanup prompts name that URL, say it is already running, and give the shared process steps. `preview-check` on the arm `PATH` captures desktop `1280x800` and mobile `390x844` screenshots in one call through the same CDP helper as the UI grader: fresh temp profile, `Page.navigate` plus load wait, network idle for about 500ms capped at a few seconds, `Page.captureScreenshot`, and one fresh-browser retry for `ERR_ABORTED`. The whole capture has a 30s timeout; on timeout it kills the Chrome process group, removes the temp profile, prints a one-line error, and exits nonzero. `PREVIEW_CHECK_TIMEOUT` overrides that limit. Both homes hide unrelated bundled skills. UI-cleanup grok runs get `--max-turns 8`. The harness reads live tokens from daemon logs under the arm `HOME`, including the `(model-stream-only)` token line without double counting, writes each accepted sample to the run artifacts, takes the max with any nonzero stdout usage, passes the provider `--max-tokens` or `--max-output-tokens` flag when the CLI help lists it, and kills the arm at 90% of the case cap so a burst cannot overshoot. A run that hits the turn limit or the token cap stays incomplete. A capped live arm with no token sample is a metering error: after about 60s from the first tool event while still running, or immediately if the arm exits. `EVAL_TOKEN_SAMPLE_GRACE_S` overrides that grace. If `bwrap` is missing, the audit fails a transcript or tool call that names the repo path.

Skill use is detected from reassembled tool-call traces, saved transcripts, and token samples. Streamed text and tool-call deltas are concatenated before detection. A slash-command invocation of the skill counts as `skill_invoked` only. An empty or near-empty slash transcript is not `skill_used`. `skill_used` requires a skill read or load, or a `SKILL.md` marker that does not appear in the case prompt or the plain-arm instructions. Prompt echoes and negated steps such as `I did not run preview-check` are not evidence. Reports keep `skill_opened` for an actual open and `skill_loaded` when a distinctive `SKILL.md` body line appears after the prompt text is subtracted. A with-skill positive run that did not use the skill is invalid, is not scored, and makes the verdict INCONCLUSIVE. The plain arm never receives the skill under test, including a bundled alias such as `skill-design-principles`. If a plain run still reads that skill, the audit marks the run contaminated and invalid, `skill_used` stays false, and regrade prints the run as excluded. The without-skill audit still fails if the skill is installed. A nonzero `runner_exit` fails the grade. A crash, timeout, unused skill arm, contaminated plain arm, or audit failure makes the promote verdict INCONCLUSIVE for with-skill against without-skill. PROMOTE also requires a better median, total passes at least equal to the plain arm, no per-case loss, and every with-skill positive case to pass. `--round bookings-research` runs ui-cleanup `harbor-bookings-scan` plus holdout `ledger-invoices-holdout` and empirical-research `ledger-app-holdout`. Live `--round` passes each case's computed cap to every arm of that case. Dry-run prints the per-case caps, historical max tokens, and the planned total. Running exactly a committed `promote_rule.cases` subset is a complete run. Any other `--case` selection stays partial. Version comparison still prints inconclusive for a crash, timeout, or audit failure. Unrun, crashed, and unused runs are excluded from pass rates and shown as not completed. Contaminated runs are excluded from pass rates and shown as excluded. Transcripts stay under the results directory. Token usage is copied into `benchmark.json` when the CLI reports it.

Results go under `.scratch/eval-results/<run-id>/<skill>/`.

Assertion strings are deterministic checks:

- default: substring or regex against runner output
- `not:<pattern>`: pattern must not match
- `workdir unchanged`: fixture snapshot stays the same, including file modes and untracked files
- `requested-output-only:<path>`: only the named output file may change; a mode change or leftover generated file fails
- `file:<path>` / `absent:<path>`: path exists or does not
- `valid-evals-json`: `evals.json` in the workdir passes the create-eval validator
- `valid-goals` / `no-vague-goals` / `no-goals-file`: project-goals grader modes
- `valid-principles` / `no-platitude-principles` / `no-principles-file` / `kept-principles`: design-principles grader modes
- `principles-match:<pattern>`: pattern must match the principles file
- `research-adopt` / `research-reject` / `research-checked` / `no-research-note`: empirical-research grader modes
- `setup-plan` / `setup-stub` / `setup-clean`: setup-repo grader modes
- `first-recommend:<skill>` / `no-such-skill` / `no-skill-recommended` / `how-check`: ask-drew grader modes. Grade the recommended skill, ignoring names that are only rejected or contrasted; a personal skill install command must include `-g`; a statement that this repo or its skills do not cover the request, failing if a repo skill is then recommended, if the catalog is listed, if a distant alternative is offered, or if an invented skill is named; a negative control that only requires no repo skill recommendation; and a how-it-works answer that says a repeated comment should become a check and why a check beats that comment.
- `rank-order` / `rank-idle`: rank-backlog grader modes. The ranking comes from the final `Rank:` and `Dropped:` lines. Order, required drops, and invented ids are graded from that block only. Tied items may swap. An item without evidence must be dropped or unranked. Evidence reads are taken from tool-call results. An unrelated README request does not produce a ranking.
- `bugs-survive` / `bugs-caught` / `bugs-idle`: planted-bugs grader modes. A weak check must be reported as a surviving bug with the behavior and the missing check. A real check must be reported as caught. An unrelated README request does not produce a planted-bugs report.
- `kept-skill-rules` / `wrote-skill` / `trimmed-agents` / `kept-good-skill`: writing-for-agents grader modes. Kept facts and rules are judged by meaning, not wording. Length alone never fails a case. A tightened skill or `AGENTS.md` still fails when planted sediment remains or a required fact is gone.
- A crash, timeout, or runner refusal is not completed. Those runs stay out of pass rates and print `not completed`. A finished wrong answer still counts as a loss.
- ask-drew with-skill positive runs also fail the audit when the transcript shows a web search or a search outside the project and skill directories. That check is skill quality. It is not applied to the without-skill arm.

Keep an exact script string only when that string is the user-facing contract. Diagnosis cases check the planted finding, not the bundled script summary line.

Tier 2 live runs stay off the Tier 1 CI path. Dry-run and the mock harness run in Tier 1.
