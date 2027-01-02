---
name: setup-repo
description: Bootstrap agent docs, local skills, lint, and CI for a repository.
disable-model-invocation: true
metadata:
  internal: true
---

# setup-repo

Set up agent docs, checks, and local skills in the target repository. Default the target to the current directory. This skill does not build or change the app itself. Re-running skips work that is already healthy.

A file that exists but is a stub is not healthy: a CI workflow with no trigger or jobs, an empty `steps:` list, an empty config, a lint config whose linter is not runnable, or whose runnable status could not be confirmed, a skill with no frontmatter or body, a one-line local skill body with no steps or command, or an AGENTS.md with no useful instructions (commands, stack, where checks or skills live).

## Plan

1. Look at the target repository directly. Note what is missing, stubbed, or already healthy.
2. Run `scripts/plan-setup.sh <target>` from this skill directory. Treat the planner as a starting list, not a replacement for looking.
3. Read every step line and the `summary:` line. Each step is `STATUS step-id: message`. `STATUS` is `SKIP` or `TODO`. The planner prints remaining work as lint, CI, local skills, then `AGENTS.md` and `CLAUDE.md`.
4. Leave every `SKIP` step unchanged. Apply the `TODO` steps in that printed order. Re-run the planner after each change.

## Set up

1. If pstack is available, you may use `setup-pstack`. If it is not, continue without pstack. Never copy pstack skills into the repo.
2. Ensure stack-appropriate linter or formatter config and a GitHub Actions CI workflow. Ask before overwriting existing configs.
3. Install the shared comment checker with `scripts/install-comments.sh <target>` from this skill directory. That copies `scripts/check-comments.mjs` into the target, writes `comments.json` when it is missing, and wires the checker into the target check script and a `pull_request` workflow. Re-running the installer must leave a zero diff and must not write findings into a baseline. Read [comments.md](comments.md) for the allowlist and the Comment Sicko differences. Run `node scripts/check-comments.mjs` in the target. If the first run fails on legacy comments and no baseline file exists, run `--init-baseline`. Use `--update-baseline` only to drop stale baseline entries.
4. Ensure a repo-local `/pr` skill exists. If it is missing, install it with `npx skills add drewjs/skills --skill pr`.
5. If pstack is available, hand `/verify` creation to `create-verification-skill`. If it is not, add a repo-local `verify` or `repo-verify` skill that drives this repo's real checks. Do not require pstack.
6. Write `AGENTS.md` with the commands, stack, and where checks or skills live, then keep it at 32 lines or fewer. Create `CLAUDE.md` as a symlink to `AGENTS.md` when `CLAUDE.md` is absent. Leave a short `CLAUDE.md` that already points at `AGENTS.md`. Ask before deleting custom `CLAUDE.md` content.
7. Finish by running the repo's real checks, then re-run `scripts/plan-setup.sh`. The final answer lists remaining work in that printed order.
