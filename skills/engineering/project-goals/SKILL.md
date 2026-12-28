---
name: project-goals
description: Write or update a short GOALS.md of measurable project and subsystem goals.
disable-model-invocation: true
---

# project-goals

Write or update one `GOALS.md` in the target repository. Default the target to the current directory.

Later agents read `GOALS.md` to judge tradeoffs. This skill only defines those goals.

## Write

1. Read the repository: README, CI, package scripts, and any existing `GOALS.md`.
2. Keep a small set of goals: the project, then each subsystem that can fail on its own.
3. Each goal names an observable outcome and the command or check that proves it.
4. Refuse a vague goal. Ask for the command or threshold. Do not write better, faster, high quality, or similar wording without a number and a check.
5. Keep `GOALS.md` at or under 32 lines. Each command must prove its own goal. Two goals must not share a command. Use this shape:

   ```markdown
   # Goals

   ## Project

   - `tests-pass`: `npm test` passes. `npm test`

   ## cli

   - `help-exits-zero`: `node src/index.js --help` exits 0 and prints usage. `node src/index.js --help`
   ```

6. Resolve this skill directory. A public install lives under `.agents/skills/project-goals/`. Run the bundled checker by a path relative to that directory:

   `scripts/check-goals.py <target>`

   Do not assume the script is on `PATH`. Fix every error before finishing. Print the checker result.
7. Do not write design principles or research notes.

When pstack is present, leave app-driving checks to `create-verification-skill` and bug regressions to `tdd`. Cite those commands in `GOALS.md` when they already exist. Do not recreate those skills.
