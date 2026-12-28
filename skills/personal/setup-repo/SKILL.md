---
name: setup-repo
description: Bootstrap agent docs, local skills, lint, and CI for a repository.
disable-model-invocation: true
metadata:
  internal: true
---

# setup-repo

Bootstrap the target repository. Default the target to the current directory. Re-running skips work that is already healthy.

## Plan

1. Resolve this skill directory. A global install lives under `~/.agents/skills/setup-repo/`. Run the bundled script by a path relative to that directory:

   `scripts/plan-setup.sh <target>`

   Do not assume the script is on `PATH`.
2. Read every step line and the `summary:` line. Each step is `STATUS step-id: message`. `STATUS` is `SKIP` or `TODO`.
3. Leave every `SKIP` step unchanged. Apply the `TODO` steps below. Re-run the planner after each change.

## Set up

1. Run `repo-doctor` `scripts/audit-repo.sh` first if that skill is installed. Use the findings to see what is missing versus already healthy.
2. Check whether pstack is available as a plugin. If it is not, tell the user to install and run `setup-pstack`. Never copy pstack skills into the repo.
3. Ensure a repo-local `/pr` skill exists. If it is missing, install it with `npx skills add drewjs/skills --skill pr`.
4. Create or trim `AGENTS.md` to 32 lines or fewer. Create `CLAUDE.md` as a symlink to `AGENTS.md` when `CLAUDE.md` is absent. Leave a short `CLAUDE.md` that already points at `AGENTS.md`. Ask before deleting custom `CLAUDE.md` content.
5. Ensure stack-appropriate linter or formatter config, a minimal no-comments guardrail, and a GitHub Actions CI workflow. Ask before overwriting existing configs.
6. Hand `/verify` creation to `create-verification-skill`. Do not hand-roll a `/verify` template in this skill.
7. Finish by running `repo-doctor` `scripts/audit-repo.sh` to prove the repo passes cleanly.
