---
name: design-principles
description: Write or update a short DESIGN-PRINCIPLES.md of project-specific design tradeoffs with enforceable checks.
disable-model-invocation: true
---

# design-principles

Write or update one `DESIGN-PRINCIPLES.md` in the target repository. Default the target to the current directory.

Later agents read `DESIGN-PRINCIPLES.md` to decide tradeoffs. This skill only writes those principles.

## Write

1. Read the repository: README, CI, package scripts, lint config, any existing `DESIGN-PRINCIPLES.md`, and `GOALS.md` if present. Leave `PRINCIPLES.md` untouched.
2. Keep a small set of principles that are specific to this project. Each principle names a real choice this repo already makes.
3. Each principle states the tradeoff it decides: what we pick over what.
4. Each principle points to a check, lint rule, command, or concrete path that already exists in the repo.
5. If `GOALS.md` is present, cite the goal ids those principles serve. Do not write or edit `GOALS.md`.
6. Refuse a platitude. Ask for the tradeoff and the check. Do not write "write clean code", "keep it simple", or similar wording with no tradeoff.
7. Keep `DESIGN-PRINCIPLES.md` at or under 32 lines. Use this shape:

   ```markdown
   # Design principles

   - `help-over-silence`: Print `--help` usage over a silent success, serving `help-exits-zero`. `node src/index.js --help`
   - `start-over-readme`: Keep `npm start` exiting 0 over README claims, serving `start-exits-zero`. `npm start`
   ```

8. Resolve this skill directory. A public install lives under `.agents/skills/design-principles/`. Run the bundled checker by a path relative to that directory:

   `scripts/check-principles.py <target>`

   Do not assume the script is on `PATH`. Fix every error before finishing. Print the checker result.
9. Do not write goals or research notes.

When pstack is present, cite an existing `principle-*` skill by name when a project principle is the same decision. Do not recreate those skills.
