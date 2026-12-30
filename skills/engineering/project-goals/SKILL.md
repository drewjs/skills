---
name: project-goals
description: Write or update GOALS.md of measurable project and subsystem goals in priority order.
disable-model-invocation: true
---

# project-goals

Write or update one `GOALS.md` in the target repository. Default the target to the current directory.

Later agents read `GOALS.md` to judge tradeoffs. This skill only defines those goals.

## Write

1. Read the repository: README, CI, package scripts, source, and any existing `GOALS.md`. Run only local, reversible commands: tests, lint, build, help, and running the program locally. Read deploy, publish, migrate, paid, and other side-effecting commands. Remove any files those probes create.
2. Take goals from that evidence. Ask when the repo does not show the intended outcome. Cite only commands and features the repo already supports.
3. Keep a small set of goals: the project, then each subsystem that can fail on its own. Merge goals that describe the same outcome, even when their check is missing.
4. Cover the behavior the project exists for. A goal that only checks that a stub, heading, or file exists is not enough.
5. Each goal names an observable outcome, a verification bar, and the command or check that proves it. That check must fail while the goal is unmet. Record the measured baseline with the date and the command that produced it, or say it isn't measured yet.
6. If a goal does not pass yet, mark it not met. Confirm yourself that the check fails when that command is safe to run. If you do not run it, say it was not run. If no failing check exists yet, say the check is missing.
7. Put the goals in priority order. A `## Priority` list of goal ids is optional. File order is the default.
8. Refuse a vague goal. Ask for the command or threshold. Do not write better, faster, high quality, or similar wording without a number and a check.
9. Each command must prove its own goal. Two goals must not share a command. A bullet list is optional. One possible shape:

   ```markdown
   # Goals

   ## Project

   - `tests-pass`: `npm test` exits 0 with 0 failures. `npm test`

   ## cli

   - `help-exits-zero`: `node src/index.js --help` exits 0 and prints usage. `node src/index.js --help`
   ```

10. Run `scripts/check-goals.py <target>` from this skill directory. Fix every error before finishing.
11. Do not write design principles or research notes.

When pstack is present, leave app-driving checks to `create-verification-skill` and bug regressions to `tdd`. Cite those commands in `GOALS.md` when they already exist. Do not recreate those skills.
