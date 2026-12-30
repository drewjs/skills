# Routing

Name one skill, or an ordered flow. Answer from the bundled references. Read that skill's `SKILL.md` only when it is already in an installed skill directory and the question needs more detail.

## Situations

- How these skills work, or which one to run: `ask-drew`.
- Measurable project or subsystem goals in priority order: `project-goals`.
- Project-specific tradeoffs, defaults, and hard invariants with checks: `design-principles`.
- A new ask or idea that needs a checked recommendation: `empirical-research`.
- A blinded skill measurement: `create-eval`.
- A repeated mistake a check would catch: when pstack is installed, `correct`. Otherwise add the check.
- A repeated skill failure: when pstack is installed, `reflect`, then `create-eval` to measure the edit.
- A review of a change you did not write: when pstack is installed, `interrogate`. Without pstack, this repo has no review skill. Suggest a fresh agent that did not write the change.
- Rank the open work the repo already has: `rank-backlog`.
- Whether this repo's checks would catch a bug: `planted-bugs`.
- A finished screen that looks generic, while keeping the current brand: `ui-cleanup`.
- A PR body: `pr`.
- Bootstrap agent docs, lint, and CI, or add a local verification skill: `setup-repo`.
- Writing or tightening a skill, `AGENTS.md`, or `CLAUDE.md`: `writing-for-agents`. When pstack is installed and the ask is to replace prose with checks, `no-prose`.

## Order

When the user wants the optional workflow, the usual order is `project-goals`, then `design-principles`, then `empirical-research` for a specific ask. After a human evaluates goals and principles, delegate the build. `pr` comes after the work. None of that order is required.

## Choosing between similar skills

- `project-goals` writes goals. `design-principles` writes tradeoffs, defaults, and hard invariants. `empirical-research` investigates one ask. Do not swap them.
- `create-eval` measures a skill. It does not write `GOALS.md` or `DESIGN-PRINCIPLES.md`.
- A repeated skill failure is a skill edit, then `create-eval` to measure it. A repeated mistake a check would catch is a check, not a skill edit.
- This repo has no review skill. When pstack is installed, send reviewers to `interrogate`. Without pstack, suggest a fresh agent that did not write the change.
- `rank-backlog` ranks open work from evidence. `project-goals` writes the goals that ranking reads. Do not swap them.
- `planted-bugs` shows whether a named check would catch a planted bug. `project-goals` writes the goals those bugs come from. Do not swap them.
- `ui-cleanup` cleans one finished screen inside the current brand. `design-principles` writes project tradeoffs. Do not swap them.
- `ask-drew` routes. It does not do the target skill's work unless the user asks.
- `writing-for-agents` writes or tightens agent documents. When pstack is installed, `no-prose` replaces enforceable prose with checks. Do not swap them.

## Missing work

This repo does not provide a grilling interview, a spec writer, a ticket splitter, an implementer, a bug diagnoser, or a test-first driver. Say that plainly when asked for those, then stop.
