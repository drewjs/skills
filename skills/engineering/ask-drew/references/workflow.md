# Optional workflow

This workflow is optional. This repo provides building blocks. Skip any step. Skip the whole flow.

A human stays in the loop early.

1. `project-goals` writes `GOALS.md` with measurable goals and the command that proves each one.
2. `design-principles` writes `DESIGN-PRINCIPLES.md` with project-specific tradeoffs, defaults, hard invariants, and existing checks.
3. `empirical-research` investigates one ask against repo evidence and returns a short recommendation. It does not plan or implement.

Evaluate those files before later work. After that evaluation, delegate the build to whatever the user already runs. This repo does not ship an implement skill.

Later optional steps:

- `shift-left` runs a retro and proposes earlier checks. Stay read-only until the user approves a change.
- `pr` writes a PR body. It is model-invoked.
- `create-eval` builds a skill eval when the user wants a measurement.
- `setup-repo` and `repo-doctor` set up or audit a repository. Both are personal skills.

Do not start a later step unless the user asks.
