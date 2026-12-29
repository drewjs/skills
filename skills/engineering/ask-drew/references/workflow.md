# Optional workflow

This workflow is optional. This repo provides building blocks. Skip any step. Skip the whole flow.

A human stays in the loop early.

## Why goals and principles come first

`project-goals` writes `GOALS.md` with measurable goals in priority order. Each goal names a proving command. `design-principles` writes `DESIGN-PRINCIPLES.md` with project-specific tradeoffs, defaults, and hard invariants, each tied to an existing check.

Guidance: a human should read those files before delegating. Confirm each goal is measurable and ordered by priority, each proving command actually proves that goal, and each principle states a real tradeoff, default, or invariant for this project. Principles that would apply to any project are not ready.

## Research verdicts

`empirical-research` investigates one ask and returns adopt, reject, or needs-more. It does not plan or implement.

Guidance: adopt only after a human agrees with the evidence. Reject when probes show no benefit. When the verdict is needs-more, or confidence is low, do not delegate the build. Run the named next probe or stop.

## Why checks beat prose

Guidance: types, lint, tests, and CI hold for every agent. Written rules are easy to miss and go stale. Prefer the earliest check that would catch the problem: a type or schema before a lint, a lint before a unit test, a unit test before CI, and CI before a human review.

## Improvement loop

A problem is caught late. `shift-left` proposes an earlier check. The user approves it. After the check exists, delete the matching prose rule.

## Proof before review

Guidance: prove the work with a repo-local verification skill that drives the real product. Then use `pr` to write the PR body with that evidence. This repo's `repo-verify` skill is one such local skill. When one is missing, `setup-repo` adds a local `verify` or `repo-verify` skill. Install with `npx skills add drewjs/skills --skill setup-repo -g`.

`rank-backlog` is optional when the user wants the open work ordered. It ranks only items the repo already has, uses a goals file when one exists, and does not start the work.

`independent-review` is optional after proof. A reviewer who did not write the change tries to break it. A finding blocks only when a run reproduces it. After round 2, stop and hand remaining verified findings to the user. When pstack is installed, send reviewers to `interrogate` instead.

## Measuring a skill

Use `create-eval` when the user wants a blinded measurement of one skill. A skill edit should be measured because a wording change can help one case and hurt another. An addition or rewrite must improve the scoreboard and must not make holdout worse. A removal passes when neither gets worse. If both versions already score full marks, that is no measurable difference. A removal still passes in that case; an addition or rewrite does not. A crash, timeout, or audit failure is inconclusive; rerun those runs.

## Evolving a skill

Use `evolve-skill` when the same skill failure shows up more than once and the user wants one measured edit. Quote the evidence. If a check would catch the failure, use `shift-left` instead. Keep on keep. Revert on reject. On no measurable difference, revert an addition or rewrite; a removal may stay. On inconclusive, rerun the named runs and never keep or revert. k=1 is a smoke check, not proof. When pstack is installed, `reflect` mines this conversation for skill edits and waits for approval, and `correct` makes a repeated mistake impossible with a check.

## Common misuse

- Adopting every step at once.
- Writing principles that apply to any project.
- Using many agents before checks are trustworthy.

After a human evaluates goals and principles, delegate the build to whatever the user already runs. This repo does not ship an implement skill. Do not start a later step unless the user asks.
