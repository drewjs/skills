---
name: repo-doctor
description: Audit a repository for agent docs, CI, lint, and local skills without editing files.
disable-model-invocation: true
metadata:
  internal: true
---

# repo-doctor

Diagnose the target repository. Default the target to the current directory.

## Diagnose

1. Stay read-only. Do not edit files, create files, or run mutating git commands.
2. Resolve this skill directory. A global install lives under `~/.agents/skills/repo-doctor/`. Run the bundled script by a path relative to that directory:

   `scripts/audit-repo.sh <target>`

   Do not assume the script is on `PATH`.
3. Read every finding line and the `summary:` line. Each finding is `STATUS check-id: message`. `STATUS` is `PASS`, `WARN`, or `FAIL`.
4. Summarize `FAIL` findings first, then `WARN` findings, in plain words.
5. Ask the user before applying any fix. Never auto-edit files during a diagnosis run.

## After the user asks for a fix

Apply only the fixes the user named. If the user wants a verification skill, point them to `create-verification-skill`. If the user wants pstack, point them to `setup-pstack`. Do not recreate those skills here.
