---
name: design-principles
description: Write or update DESIGN-PRINCIPLES.md of project-specific tradeoffs, defaults, and hard invariants with enforceable checks.
disable-model-invocation: true
---

# design-principles

Write or update one `DESIGN-PRINCIPLES.md` in the target repository. Default the target to the current directory.

Later agents read `DESIGN-PRINCIPLES.md` to decide tradeoffs. This skill only writes those principles.

## Write

1. Read the repository: README, CI, package scripts, lint config, source, any existing `DESIGN-PRINCIPLES.md`, and `GOALS.md` if present. Leave `PRINCIPLES.md` untouched. Run only local, reversible commands: tests, lint, build, help, and running the program locally. When a command writes data, record whether it overwrites or appends. Read deploy, publish, migrate, paid, and other side-effecting commands. Remove any files those probes create.
2. Keep a small set of principles that are specific to this project. Each principle must come from evidence in this repo, including surprising current behavior a later agent would trip on. Skip low-value principles about where files live.
3. Each principle states a tradeoff, a default, or a hard invariant. Name the real alternative found in this repo to the same behavior and what this choice gives up. Help versus a no-argument run is not that alternative.
4. Each principle points to a check, lint rule, command, or path that already exists in the repo. When that check writes project data, say whether it overwrites or appends. A test or a temp file does not count.
5. If `GOALS.md` is present, cite a goal id only when the principle actually serves that goal. Do not write or edit `GOALS.md`.
6. If `DESIGN-PRINCIPLES.md` already exists and still matches the repo, keep it. Preserve existing ids and wording that still hold. Change only what is wrong.
7. Refuse a platitude. Ask for the decision and the check. Do not write "write clean code", "keep it simple", or similar wording with no decision.
8. One heading per principle is enough. Tradeoff, cost, check, and path can sit on separate lines under that heading:

   ```markdown
   # Design principles

   ## <decision>
   Tradeoff: <choice> over <real alternative found in this repo>, serving `<goal-id>`
   Cost: <what this choice gives up>
   Check: `<command>`
   Path: `<path>`
   ```

9. Run `scripts/check-principles.py <target>` from this skill directory. Fix every error before finishing.
10. Do not write goals or research notes.

When pstack is present, cite an existing `principle-*` skill by name when a project principle is the same decision. Do not recreate those skills.
