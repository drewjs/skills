---
name: empirical-research
description: Investigate a new ask or idea against this repository's evidence and return one short checked recommendation.
disable-model-invocation: true
---

# empirical-research

Investigate one ask or idea in the target repository. Default the target to the current directory.

Return one short checked recommendation. Do not plan the work. Do not implement the idea.

## Investigate

1. Read the ask. Restate it as one question.
2. Read `GOALS.md` and `DESIGN-PRINCIPLES.md` when they are present. Cite the goal and principle ids the idea helps or hurts, and give a short reason after each id. Do not treat those files as proof. Do not write or edit either file.
3. Test the claim in this repo with a small reversible probe: run the relevant command, measure, or prototype in a scratch copy or branch. Report what ran and what happened. Never present an unchecked claim as fact. If no probe is possible, say so and lower the confidence.
4. Leave the working tree unchanged after probes. Restore any scratch edits. Do not install packages or use the network unless the user asks.
5. Tie confidence to the evidence. Use `high` only when a probe directly tests the claim in question. A flag that works is not evidence that the flag is used. When docs and code conflict, cap confidence at `medium`. Use `medium` when the probe is adjacent or incomplete. Use `low` when no probe ran.
6. Name a concrete next command unless confidence is `high`. `none` is allowed only with `high`.
7. Print one note. Write a file only when the user asks. Keep the note at or under 25 lines. Use this shape:

   ```markdown
   # Research

   ## Question
   <question>

   ## Evidence
   - `<command>`: <observed>

   ## Affects
   - `<id>`: <helps or hurts> because <reason>

   ## Recommendation
   <adopt|reject|needs-more>

   ## Confidence
   <high|medium|low>

   ## Next probe
   <next-command or none>
   ```

8. Resolve this skill directory. A public install lives under `.agents/skills/empirical-research/`. Run the bundled checker by a path relative to that directory:

   `scripts/check-note.py <note> <target>`

   Do not assume the script is on `PATH`. Fix every error before finishing. Print the checker result.

When pstack is present, defer proof work to `principle-prove-it-works`. Do not restate that skill.
