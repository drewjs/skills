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
2. Write `promote_prune_rule` before any run. With-skill against without-skill keeps the skill when it beats the control on the scoreboard and on holdout. An addition or rewrite must improve the scoreboard and must not make holdout worse. A removal passes when neither gets worse. If both versions already score full marks, report no measurable difference. A removal still passes in that case, because nothing got worse; those cases can't detect a difference. An addition or rewrite does not pass. A crash, timeout, or audit failure makes the verdict inconclusive. Rerun those runs. A finished run with a wrong answer is still a loss.
3. Spec `replicates` is the `--full` count, usually 3. The default run is k=1. Use `--allow-quick` only for a local smoke check with `replicates` 1.
4. Use real work samples: real repos or pull requests with known issues. A negative control is a case that should not trigger the skill. Add those so false positives show up.

## Author

1. Write organic prompts. State the user goal. Do not name the measurement.
2. Give each case a project-shaped `workdir_slug`.
3. Run `scripts/validate-eval-spec.py evals.json` from this skill directory. For a local smoke check, add `--allow-quick`. Fix every error before a candidate run.
4. Write `evals.json` with `skill_name`, `promote_prune_rule`, `replicates`, and `cases`.

## Run

1. Give each arm the same organic tasks. Plant the project files an organic task would have.
2. Strip diffs and outputs of branch names, commit SHAs, and agent notes before grading.
3. Grade deterministic assertions first. Write `grading.json` with `expectations` entries that use `text`, `passed`, and `evidence`.
4. Use `--judge-cmd` only for a subjective dimension the deterministic checks cannot decide. The caller chooses the judge vendor. The harness blinds the pair, omits order, randomizes sides from a recorded seed, and redacts the skill name. Use 3 to 6 criteria.
5. Audit transcripts for skill open on the treatment arm, no sibling-arm reads, and zero leaks of the forbidden words.
6. Write `benchmark.json` with pass rate mean and stddev, delta versus the control arm, train versus holdout split, and duration.

## Hill-climb

Change one thing at a time. Pass `--change addition`, `--change rewrite`, or `--change removal`. Keep an addition or rewrite when the scoreboard improves and holdout does not get worse. Keep a removal when neither gets worse. Revert when those bars fail. If both versions score full marks, that is no measurable difference. A removal still passes then; an addition or rewrite does not. A crash, timeout, or audit failure is inconclusive; rerun those runs. Do not tune on holdout cases. If a holdout case itself was wrong and gets fixed, treat it as train and add a fresh holdout.
