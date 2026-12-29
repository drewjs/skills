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

1. Run `scripts/plan-setup.sh <target>` from this skill directory.
2. Read every step line and the `summary:` line. Each step is `STATUS step-id: message`. `STATUS` is `SKIP` or `TODO`.
3. Leave every `SKIP` step unchanged. Apply the `TODO` steps below. Re-run the planner after each change.

## Set up

1. Run `repo-doctor` `scripts/audit-repo.sh` first if that skill is installed. Use the findings to see what is missing versus already healthy.
2. If pstack is available, you may use `setup-pstack`. If it is not, continue without pstack. Never copy pstack skills into the repo.
3. Ensure a repo-local `/pr` skill exists. If it is missing, install it with `npx skills add drewjs/skills --skill pr`.
4. Create or trim `AGENTS.md` to 32 lines or fewer. Create `CLAUDE.md` as a symlink to `AGENTS.md` when `CLAUDE.md` is absent. Leave a short `CLAUDE.md` that already points at `AGENTS.md`. Ask before deleting custom `CLAUDE.md` content.
5. Ensure stack-appropriate linter or formatter config, a minimal no-comments guardrail, and a GitHub Actions CI workflow. Ask before overwriting existing configs.
6. If pstack is available, hand `/verify` creation to `create-verification-skill`. If it is not, add a repo-local `verify` or `repo-verify` skill that drives this repo's real checks. Do not require pstack.
7. Finish by running `repo-doctor` `scripts/audit-repo.sh` to prove the repo passes cleanly.
