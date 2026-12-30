---
name: planted-bugs
description: Show whether this repo's checks would catch a bug by planting patches in a disposable copy.
disable-model-invocation: true
---

# planted-bugs

Show whether this repository's checks would catch a bug. Default the target to the current directory.

This skill is optional. It is not a required step.

1. Read `GOALS.md`, the tests, and the README. Pick a small set of behaviors the project cares about.
2. For each behavior, write one patch that breaks only that behavior, plus a probe command that passes now and fails after the patch. Keep the patches and `manifest.json` outside the repository.
3. Name the check command from the user or the repo. Run only that command. The runner guards against deploy, publish, and migrate. That guard is not a guarantee.
4. Run `scripts/run-planted-bugs.py --repo <target> --check <command> --bugs <dir>` from this skill directory. The working tree, index, branches, and stashes stay untouched.
5. The runner copies the repo and runs the check unpatched first. If that check fails, stop.
6. Zero planted bugs, a patch that does not apply, and a check that never ran are errors. A timeout is a timeout, not a catch.
7. A bug is caught only when the probe shows the behavior broke and the check then fails. A broken copy or missing dependency is not a catch. An ambiguous failure is inconclusive, not a catch.
8. Report each survivor with the behavior and the missing check. The runner exits nonzero when any bug survives.
9. Offer `templates/ci.yml` only when the user asks. Do not install it by default.

Do not edit the target repository. Do not start a fix unless the user asks.
