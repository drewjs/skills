---
name: evolve-skill
description: Turn a repeated evidenced skill failure into one measured edit, then keep or revert from the version comparison.
disable-model-invocation: true
---

# evolve-skill

Turn one repeated, evidenced problem in a named skill into one edit. Default the skill to the one the user names.

One incident is not enough unless the user says it is.

When pstack is installed, use `reflect` to mine this conversation for durable skill edits and wait for approval before writing. Use `correct` when a repeated mistake can be made impossible with architecture, types, lint, or a check. Use this skill when the remaining fix is a skill wording change.

When a deterministic check would catch the failure, stop and point to `shift-left`. Do not edit the skill. Do not edit a vendored skill.

## Edit

1. Name the failure with quotes from the evidence.
2. Add or pick a case that reproduces the failure. Never tune on holdout cases.
3. Ask before any live run that spends quota.
4. Make the smallest edit that would have prevented every quoted failure. Reread it against each quote: if the condition that let the failure happen is still there, the edit is not done.
5. Measure old against new. When `scripts/run-tier2.py` is present, pass `--baseline-ref` or `--ablate` and `--change addition`, `--change rewrite`, or `--change removal`. Otherwise use the repo's check command, or say the edit is unmeasured.
6. k=1 is a smoke check, not proof.
7. Keep on `keep`. Revert on `reject`. On `no measurable difference`, revert an addition or rewrite; a removal may stay. On `inconclusive`, rerun the named runs. Never keep or revert an inconclusive result.
8. Report the numbers.
