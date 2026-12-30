# drewjs/skills verification map

This directory is the maintained source for verifying the user-facing behavior of this skills repo. Read the index before driving, then use the matching feature file as the recipe.

## Baseline preconditions

- Work from the repository root.
- Run `.agents/skills/repo-verify/helpers/launch.sh` and require `ready`.
- Run `.agents/skills/repo-verify/helpers/doctor.sh` and require exit 0.
- Keep `INSTALL_INTERNAL_SKILLS` unset unless a step sets it.
- Do not install skills into this checkout.

## Driving conventions

- Start every recipe from the baseline state unless its preconditions say otherwise.
- Treat every command as literal.
- Run drives through `.agents/skills/repo-verify/helpers/drive.sh <feature>`.
- Keep proof artifacts under `.scratch/verify-evidence/`. Cleanup does not remove them.

## Proof and skip reporting

- Capture the command and the resulting state, not only the exit code.
- CLI proof includes stdout, stderr, and exit code.
- Install proof includes the skill directory names created in the temp project.
- Report an unreachable path with the attempted command and the unmet precondition.
- Do not report a skipped entry point as verified through a different path.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph describing the user-visible behavior. It then uses exactly four H2 sections in this order.

1. `Sub-features` lists short IDs with one line for each behavior.
2. `How to get to it (user POV)` lists every user entry point.
3. `Driving it with <harness>` starts with `Preconditions:` and uses labeled bullets that pair each user action with an exact command and observable result.
4. `Gotchas` lists traps that can waste or invalidate a verification run.

## Features

- [Repo checks](./check-skills.md) covers `scripts/check-skills.sh`.
- [List public skills](./list-public-skills.md) covers `npx skills add . --list --no-telemetry` for `pr`, `create-eval`, `project-goals`, `design-principles`, `empirical-research`, `rank-backlog`, `planted-bugs`, `ask-drew`, and `ui-cleanup`.
- [Install public skills](./install-public-skills.md) covers a temp-directory bare `-y` install of `pr`, `create-eval`, `project-goals`, `design-principles`, `empirical-research`, `rank-backlog`, `planted-bugs`, `ask-drew`, and `ui-cleanup`.
- [Install personal skill](./install-personal-skill.md) covers a temp-HOME global install of `setup-repo` and `writing-for-agents`.
- [AGENTS.md line cap](./agents-line-cap.md) covers the 32-line `AGENTS.md` cap.
- [Reserved-name collision gate](./reserved-collision.md) covers reserved-name rejection.
- [Personal track](./personal-track.md) covers `skills/personal/setup-repo`, `skills/personal/writing-for-agents`, and CLI hiding while public `--list` still names `pr`, `create-eval`, `project-goals`, `design-principles`, `empirical-research`, `rank-backlog`, `planted-bugs`, `ask-drew`, and `ui-cleanup`.
- [Tier 1 evals](./run-evals-tier1.md) covers `scripts/run-evals.sh`, `evals/setup-repo/run-tier1.sh`, `evals/create-eval/run-tier1.sh`, `evals/project-goals/run-tier1.sh`, `evals/design-principles/run-tier1.sh`, `evals/empirical-research/run-tier1.sh`, `evals/rank-backlog/run-tier1.sh`, `evals/planted-bugs/run-tier1.sh`, `evals/ask-drew/run-tier1.sh`, `evals/ui-cleanup/run-tier1.sh`, `evals/writing-for-agents/run-tier1.sh`, and `evals/tier2-harness/run-tier1.sh`.
