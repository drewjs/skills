---
name: create-eval
description: Build a blinded skill eval with a preregistered promote bar, a control arm, a holdout split, and a negative-control task.
disable-model-invocation: true
---

# create-eval

Build a blinded eval for one skill. Default the skill to the one the user names.

This skill is standalone. It has zero pstack dependency.

When pstack is present, follow the poteto-mode eval playbook and `no-prose`. Do not restate those playbooks here.

## Frame

1. Name the skill under test. Default pair is with-skill against without-skill. Compare two skill versions with `--baseline-ref` or `--ablate`.
2. Write `promote_prune_rule` and a machine-readable `promote_rule` before any run. With-skill against without-skill is PROMOTE only when k>=2, the skill median beats the plain arm, holdout is better, total passes are at least the plain arm, no case loses to the plain arm, every with-skill positive case passes, every counted audit passes, deterministic checks have zero regressions, and token cost is not materially worse. Otherwise the harness prints PRUNE or INCONCLUSIVE. A single run never yields PROMOTE. `promote_rule.cases` may name a committed subset; running exactly those cases is complete. An addition or rewrite must improve the scoreboard and must not make holdout worse. A removal passes when neither gets worse. If both versions already score full marks, report no measurable difference. A removal still passes in that case, because nothing got worse; those cases can't detect a difference. An addition or rewrite does not pass. A slash command alone is not skill use. Count a with-skill run only when the reassembled transcript shows a skill read or load, or a `SKILL.md` marker that is absent from the case prompt and the plain instructions. Prompt echoes and negated steps are not evidence. A crash, timeout, unused skill arm, contaminated plain arm, or audit failure makes the verdict inconclusive. Show a contaminated run as excluded. Rerun those runs. A finished run with a wrong answer is still a loss.
3. Spec `replicates` is the `--full` count, usually 3. The default run is k=2 (`--runs-per-arm 2`). `--replicates N` is the same override. Use `--quick` only for a local smoke check with k=1, which stays INCONCLUSIVE. Each case cap defaults to about 1.2 times that case's historical max, with a floor. `--total-budget` refuses to start when the planned caps do not fit.
4. Use real work samples: real repos or pull requests with known issues. A negative control is a case that should not trigger the skill. Add those so false positives show up.

## Author

1. Write organic prompts. State the user goal. Do not name the measurement.
2. Give each case a project-shaped `workdir_slug`.
3. Run `scripts/validate-eval-spec.py evals.json` from this skill directory. For a local smoke check, add `--allow-quick`. Fix every error before a candidate run.
4. Write `evals.json` with `skill_name`, `promote_prune_rule`, `promote_rule`, `replicates`, and `cases`.

## Run

1. Give each arm the same organic tasks. Plant the project files an organic task would have.
2. Strip diffs and outputs of branch names, commit SHAs, and agent notes before grading.
3. Grade deterministic assertions first. Write `grading.json` with `expectations` entries that use `text`, `passed`, and `evidence`.
4. Use `--judge-cmd` only for a subjective dimension the deterministic checks cannot decide. The caller chooses the judge vendor. The harness blinds the pair, omits order, randomizes sides from a recorded seed, and redacts the skill name. Use 3 to 6 criteria.
5. Audit transcripts and token samples for skill open or load on the treatment arm, no sibling-arm reads, and zero leaks of the forbidden words. A treatment run that did not use the skill is invalid and is not scored.
6. Write `benchmark.json` with pass rate mean and stddev, token totals, delta versus the control arm, train versus holdout split, duration, and `PROMOTE`, `PRUNE`, or `INCONCLUSIVE`.

## Hill-climb

Change one thing at a time. Pass `--change addition`, `--change rewrite`, or `--change removal`. Keep an addition or rewrite when the scoreboard improves and holdout does not get worse. Keep a removal when neither gets worse. Revert when those bars fail. If both versions score full marks, that is no measurable difference. A removal still passes then; an addition or rewrite does not. A crash, timeout, or audit failure is inconclusive; rerun those runs. Do not tune on holdout cases. If a holdout case itself was wrong and gets fixed, treat it as train and add a fresh holdout.
