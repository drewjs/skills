---
name: empirical-research
description: Investigate a new ask or idea against this repository's evidence and return one checked recommendation.
disable-model-invocation: true
---

# empirical-research

Investigate one ask or idea in the target repository. Default the target to the current directory.

Return one checked recommendation. Do not plan the work. Do not implement the idea.

## Investigate

1. Read the ask. Restate it as one question.
2. Read `GOALS.md`, `DESIGN-PRINCIPLES.md`, and any relevant existing skills when they are present. Cite the goal and principle ids the idea helps or hurts, and give a short reason after each id. Do not treat those files as proof. Do not write or edit them.
3. Snapshot the tree before probing: content, file modes, and untracked files. Keep the snapshot outside the target.
4. Probe to disprove the idea. Run the relevant command, measure, or prototype in a scratch copy or branch. A read-only lookup of a primary source is allowed. Report what ran and what happened. Never present an unchecked claim as fact. If no probe is possible, say so and use `low` confidence.
5. Compare the tree to the snapshot, including content, file modes, and untracked files. Restore anything probes changed. If restore is impossible, say so in the evidence. Do not install packages unless the user asks. Use the network only for a read-only lookup of a primary source.
6. Set confidence from the evidence. Use `high` when direct probes agree with the docs and the code. Use `medium` when docs and code conflict, or a probe is indirect. Use `low` when no probe ran. A flag that works is not evidence that the flag is used.
7. Name a concrete next command that is not already in the evidence, unless confidence is `high`. `none` is allowed only with `high`.
8. When a probe shows the current behavior works and removing or changing it breaks something, recommend `reject`. Put any remaining unknown, such as external callers, in the next probe. Use `needs-more` only when probes cannot tell whether the idea helps. Keep any prose verdict and the recommendation the same.
9. Print the recommendation. Layout is optional. Write a file only when the user asks.

When pstack is present, defer proof work to `principle-prove-it-works`. Do not restate that skill.
