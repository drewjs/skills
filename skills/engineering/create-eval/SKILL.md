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

1. Name the skill under test and the two arms. Pair with-skill against without-skill, or v2 against v1.
2. Write `promote_prune_rule` before any run. Keep a change only when the scoreboard and the holdout split both improve. Revert when either is worse.
3. Default `replicates` to 3. Use `--allow-quick` only for a local smoke check with `replicates` 1.
4. Use real work samples: real repos or pull requests with known issues. Add clean negative samples so false positives show up.
5. Hold out at least 20% of cases. Do not tune on holdout cases.
6. Add at least one `negative_control` case that should not trigger the skill.

## Author

1. Write organic prompts. State the user goal. Do not name the measurement.
2. Give each case a project-shaped `workdir_slug`.
3. Keep these words out of every prompt and `workdir_slug`: eval, test, judge, experiment, rubric, score, compare, benchmark, candidate, arena.
4. Resolve this skill directory. A public install lives under `.agents/skills/create-eval/`. Run the bundled validator by a path relative to that directory:

   `scripts/validate-eval-spec.py evals.json`

   For a local smoke check:

   `scripts/validate-eval-spec.py --allow-quick evals.json`

   Do not assume the script is on `PATH`. Fix every error before a candidate run.
5. Write `evals.json` with `skill_name`, `promote_prune_rule`, `replicates`, and `cases`. Each case needs `id`, `split` (`train` or `holdout`), `kind` (`positive` or `negative_control`), `workdir_slug`, `prompt`, and `assertions`.

## Run

1. Give each arm the same organic tasks. Plant the project files an organic task would have.
2. Strip diffs and outputs of branch names, commit SHAs, and agent notes before grading.
3. Grade deterministic assertions first. Write `grading.json` with `expectations` entries that use `text`, `passed`, and `evidence`.
4. Use `--judge-cmd` only for a subjective dimension the deterministic checks cannot decide. The judge is cross-vendor and blinded. Use 3 to 6 criteria. Swap A/B order across two passes.
5. Audit transcripts for skill open on the treatment arm, no sibling-arm reads, and zero leaks of the forbidden words.
6. Write `benchmark.json` with pass rate mean and stddev, delta versus the control arm, train versus holdout split, and duration.

## Hill-climb

Change one thing at a time. Keep the change when the scoreboard and the holdouts improve. Revert it when they get worse.
