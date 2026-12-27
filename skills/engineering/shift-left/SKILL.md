---
name: shift-left
description: Run a structured engineering retro and propose moving late-caught bugs, manual checks, and prose rules into earlier deterministic checks.
disable-model-invocation: true
---

# shift-left

Run a structured engineering retro on the target repository. Default the target to the current directory.

Find mistakes, manual checks, prose rules, and late-caught bugs that should move earlier into fast deterministic structural checks: types, lint rules, static checks, CI gates, or real behavior tests.

This skill is standalone. It has zero pstack dependency.

## Scan

1. Stay read-only until the user approves a change. Do not edit files during the scan.
2. Resolve this skill directory. A public install lives under `.agents/skills/shift-left/`. Run the bundled script by a path relative to that directory:

   `scripts/scan-shift-left.sh <target>`

   Do not assume the script is on `PATH`.
3. Read every finding line and the `summary:` line. Each finding is `STATUS check-id: message`. `STATUS` is `OK` or `OPPORTUNITY`.
4. Inspect recent git history and pull requests if they are available.
5. Rank concrete shift-left proposals from highest leverage to lowest.

## Encode

Apply only the encodings the user approved, or open a small focused PR.

When pstack is available, defer specialized passes to pstack:

- `correct` for recurring agent mistakes
- `no-prose` for enforceable prose in `AGENTS.md`
- `no-comments` for comment slop
- `blast-radius` for pre-ship impact
- `maintain-verification-skill` for `/verify` drift
