---
name: project-goals
description: Write or update GOALS.md of measurable project and subsystem goals in priority order.
disable-model-invocation: true
---

# project-goals

Write or update one `GOALS.md` in the target repository. Default the target to the current directory.

Later agents read `GOALS.md` to judge tradeoffs. This skill only defines those goals.

## Write

1. Read the repository: README, CI, package scripts, and any existing `GOALS.md`.
2. Keep a small set of goals: the project, then each subsystem that can fail on its own.
3. Cover the behavior the project exists for. A goal that only checks that a stub, heading, or file exists is not enough.
4. Each goal names an observable outcome, a verification bar, and the command or check that proves it.
5. Put the goals in priority order. A `## Priority` list of goal ids is optional. File order is the default.
6. If a goal does not pass yet, mark it not met.
7. Refuse a vague goal. Ask for the command or threshold. Do not write better, faster, high quality, or similar wording without a number and a check.
8. Each command must prove its own goal. Two goals must not share a command. A bullet list is optional. One possible shape:

   ```markdown
   # Goals

   ## Project

   - `tests-pass`: `npm test` exits 0 with 0 failures. `npm test`

   ## cli

   - `help-exits-zero`: `node src/index.js --help` exits 0 and prints usage. `node src/index.js --help`
   ```

9. Run `scripts/check-goals.py <target>` from this skill directory. Fix every error before finishing.
10. Do not write design principles or research notes.

When pstack is present, leave app-driving checks to `create-verification-skill` and bug regressions to `tdd`. Cite those commands in `GOALS.md` when they already exist. Do not recreate those skills.
