# Routing

Name one skill, or an ordered flow. Answer from the bundled references. Read that skill's `SKILL.md` only when it is already in an installed skill directory and the question needs more detail.

## Situations

- How these skills work, or which one to run: `ask-drew`.
- Measurable project or subsystem goals in priority order: `project-goals`.
- Project-specific tradeoffs, defaults, and hard invariants with checks: `design-principles`.
- A new ask or idea that needs a checked recommendation: `empirical-research`.
- A retro that should move late findings into earlier checks: `shift-left`.
- A blinded skill measurement: `create-eval`.
- A repeated skill failure that needs one measured edit: `evolve-skill`.
- A review of a change you did not write: when pstack is installed, `interrogate`. Without pstack, this repo has no review skill. Suggest a fresh agent that did not write the change.
- Rank the open work the repo already has: `rank-backlog`.
- A PR body: `pr`.
- Audit a repo without editing: `repo-doctor`.
- Bootstrap agent docs, lint, and CI, or add a local verification skill: `setup-repo`.

## Order

When the user wants the optional workflow, the usual order is `project-goals`, then `design-principles`, then `empirical-research` for a specific ask. After a human evaluates goals and principles, delegate the build. `shift-left` and `pr` come after the work. None of that order is required.

## Choosing between similar skills

- `project-goals` writes goals. `design-principles` writes tradeoffs, defaults, and hard invariants. `empirical-research` investigates one ask. Do not swap them.
- `repo-doctor` stays read-only. `setup-repo` plans and applies setup.
- `create-eval` measures a skill. It does not write `GOALS.md` or `DESIGN-PRINCIPLES.md`.
- `evolve-skill` turns a repeated skill failure into one measured edit. `create-eval` only measures. `shift-left` is the right skill when a check would catch the failure.
- This repo has no review skill. When pstack is installed, send reviewers to `interrogate`. Without pstack, suggest a fresh agent that did not write the change.
- `rank-backlog` ranks open work from evidence. `project-goals` writes the goals that ranking reads. Do not swap them.
- `shift-left` proposes earlier checks. It does not write goals or principles.
- `ask-drew` routes. It does not do the target skill's work unless the user asks.

## Missing work

This repo does not provide a grilling interview, a spec writer, a ticket splitter, an implementer, a bug diagnoser, or a test-first driver. Say that plainly when asked for those, then stop.
