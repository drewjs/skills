---
name: repo-verify
description: Drive this repo's skill checks, public skill list, temp-directory install, personal skill install, line cap, reserved-name gate, personal track, and Tier 1 evals including the Tier 2 harness.
disable-model-invocation: true
metadata:
  internal: true
---

# repo-verify

This repo is a skills aggregator. Users run `npx skills add`. There is no long-running server.

Work from the repository root. Helpers live in `.agents/skills/repo-verify/helpers/` and are executable.

## Launch

1. Confirm you are at the repository root (`sources.json` and `scripts/check-skills.sh` exist).
2. Run `.agents/skills/repo-verify/helpers/launch.sh`.
3. Ready means the helper prints `ready` and exits 0. That helper checks `git`, `jq`, `python3`, `node`, and `npx`, then runs `npx --yes skills --help`.

There is no process to keep alive. Each drive is a short CLI command.

## Doctor

Run `.agents/skills/repo-verify/helpers/doctor.sh`.

It is read-only. It fails unless:

- `sources.json` is valid JSON
- `skills/engineering/pr/SKILL.md` exists
- `skills/engineering/create-eval/SKILL.md` exists
- `skills/engineering/project-goals/SKILL.md` exists
- `skills/engineering/design-principles/SKILL.md` exists
- `skills/engineering/empirical-research/SKILL.md` exists
- `skills/engineering/rank-backlog/SKILL.md` exists
- `skills/engineering/planted-bugs/SKILL.md` exists
- `skills/engineering/ask-drew/SKILL.md` exists
- `skills/engineering/ui-cleanup/SKILL.md` exists
- `skills/personal/writing-for-agents/SKILL.md` and `SKILL-MECHANICS.md` exist
- `.agents/skills/pr/SKILL.md` resolves to that public skill
- `.agents/skills/create-eval/SKILL.md` resolves to the public create-eval skill
- `.agents/skills/project-goals/SKILL.md` resolves to the public project-goals skill
- `.agents/skills/design-principles/SKILL.md` resolves to the public design-principles skill
- `.agents/skills/empirical-research/SKILL.md` resolves to the public empirical-research skill
- `.agents/skills/rank-backlog/SKILL.md` resolves to the public rank-backlog skill
- `.agents/skills/planted-bugs/SKILL.md` resolves to the public planted-bugs skill
- `.agents/skills/ask-drew/SKILL.md` resolves to the public ask-drew skill
- `.agents/skills/ui-cleanup/SKILL.md` resolves to the public ui-cleanup skill
- `.agents/skills/writing-for-agents/SKILL.md` resolves to the personal writing-for-agents skill
- `skills/personal/` exists
- `PRINCIPLES.md`, `reserved.txt`, and `evals/README.md` exist
- `skills/engineering/create-eval/scripts/validate-eval-spec.py`, `evals/create-eval/run-tier1.sh`, `skills/engineering/project-goals/scripts/check-goals.py`, `evals/project-goals/run-tier1.sh`, `skills/engineering/design-principles/scripts/check-principles.py`, `evals/design-principles/run-tier1.sh`, `evals/empirical-research/run-tier1.sh`, `evals/empirical-research/grade-research.py`, `evals/rank-backlog/run-tier1.sh`, `evals/planted-bugs/run-tier1.sh`, `skills/engineering/planted-bugs/scripts/run-planted-bugs.py`, `evals/ask-drew/run-tier1.sh`, `evals/ui-cleanup/run-tier1.sh`, `evals/ui-cleanup/grade-ui.py`, `evals/writing-for-agents/run-tier1.sh`, `skills/personal/setup-repo/scripts/plan-setup.sh`, `skills/personal/setup-repo/scripts/check-comments.mjs`, `skills/personal/setup-repo/scripts/install-comments.sh`, `evals/setup-repo/run-tier1.sh`, `evals/setup-repo/grade-setup.py`, `evals/setup-repo/test-comments.py`, `evals/tier2-harness/run-tier1.sh`, and `scripts/run-tier2.py` are executable
- `evals/setup-repo/evals.json`, `evals/create-eval/evals.json`, `evals/project-goals/evals.json`, `evals/design-principles/evals.json`, `evals/empirical-research/evals.json`, `evals/rank-backlog/evals.json`, `evals/planted-bugs/evals.json`, `evals/ask-drew/evals.json`, `evals/ui-cleanup/evals.json`, and `evals/writing-for-agents/evals.json` exist
- `scripts/check-skills.sh`, `scripts/sync-skills.sh`, `scripts/smoke-install.sh`, and `scripts/run-evals.sh` are executable

If doctor fails, fix the checkout before driving.

## Drive

Read `features/README.md`, then drive one mapped feature.

- Repo checks: `scripts/check-skills.sh`
- Public list: `npx skills add . --list --no-telemetry`
- Temp install: `scripts/smoke-install.sh`
- Personal install: `npx skills add . --skill setup-repo -g` and `npx skills add . --skill writing-for-agents -g` into a temp HOME
- AGENTS.md line cap
- reserved-name collision gate
- Personal track hiding
- Tier 1 evals: `scripts/run-evals.sh`
- Tier 2 dry-run: `scripts/run-evals.sh --tier 2 --all --dry-run`
- Version comparison dry-run: `scripts/run-tier2.py --skill setup-repo --baseline-ref HEAD --change rewrite --dry-run`

`.agents/skills/repo-verify/helpers/drive.sh <feature>` runs one feature and writes evidence. Feature ids: `check-skills`, `list-public-skills`, `install-public-skills`, `install-personal-skill`, `agents-line-cap`, `reserved-collision`, `personal-track`, `run-evals-tier1`.

One drive at a time. Do not install into this checkout. The install smoke test uses a temp directory. The personal install uses a temp HOME.

## Evidence

Helpers write transcripts under `.scratch/verify-evidence/<run-id>/`.

Each proof keeps the command, stdout, stderr, and exit code. Install proof also lists the skill directories created in the temp project.

Pass means the real CLI or script succeeded and the observable result matches the feature file.

## Cleanup

Run `.agents/skills/repo-verify/helpers/cleanup.sh`.

Cleanup removes temp install directories created by the run. It does not delete `.scratch/verify-evidence/`. After cleanup, the evidence files from the drive must still exist.

Never kill processes by name. This skill starts no background server.

## Helpers

```bash
.agents/skills/repo-verify/helpers/launch.sh
.agents/skills/repo-verify/helpers/doctor.sh
.agents/skills/repo-verify/helpers/drive.sh check-skills
.agents/skills/repo-verify/helpers/drive.sh list-public-skills
.agents/skills/repo-verify/helpers/drive.sh install-public-skills
.agents/skills/repo-verify/helpers/drive.sh install-personal-skill
.agents/skills/repo-verify/helpers/drive.sh agents-line-cap
.agents/skills/repo-verify/helpers/drive.sh reserved-collision
.agents/skills/repo-verify/helpers/drive.sh personal-track
.agents/skills/repo-verify/helpers/drive.sh run-evals-tier1
.agents/skills/repo-verify/helpers/cleanup.sh
```
