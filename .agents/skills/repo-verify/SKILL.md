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
- `skills/engineering/shift-left/SKILL.md` exists
- `skills/engineering/create-eval/SKILL.md` exists
- `skills/engineering/project-goals/SKILL.md` exists
- `skills/engineering/design-principles/SKILL.md` exists
- `skills/engineering/empirical-research/SKILL.md` exists
- `skills/engineering/evolve-skill/SKILL.md` exists
- `skills/engineering/independent-review/SKILL.md` exists
- `skills/engineering/rank-backlog/SKILL.md` exists
- `.agents/skills/pr/SKILL.md` resolves to that public skill
- `.agents/skills/shift-left/SKILL.md` resolves to the public shift-left skill
- `.agents/skills/create-eval/SKILL.md` resolves to the public create-eval skill
- `.agents/skills/project-goals/SKILL.md` resolves to the public project-goals skill
- `.agents/skills/design-principles/SKILL.md` resolves to the public design-principles skill
- `.agents/skills/empirical-research/SKILL.md` resolves to the public empirical-research skill
- `.agents/skills/evolve-skill/SKILL.md` resolves to the public evolve-skill skill
- `.agents/skills/independent-review/SKILL.md` resolves to the public independent-review skill
- `.agents/skills/rank-backlog/SKILL.md` resolves to the public rank-backlog skill
- `skills/personal/` exists
- `PRINCIPLES.md`, `reserved.txt`, and `evals/README.md` exist
- `skills/engineering/shift-left/scripts/scan-shift-left.sh`, `evals/shift-left/run-tier1.sh`, `skills/engineering/create-eval/scripts/validate-eval-spec.py`, `evals/create-eval/run-tier1.sh`, `skills/engineering/project-goals/scripts/check-goals.py`, `evals/project-goals/run-tier1.sh`, `skills/engineering/design-principles/scripts/check-principles.py`, `evals/design-principles/run-tier1.sh`, `skills/engineering/empirical-research/scripts/check-note.py`, `evals/empirical-research/run-tier1.sh`, `evals/evolve-skill/run-tier1.sh`, `evals/independent-review/run-tier1.sh`, `evals/rank-backlog/run-tier1.sh`, `skills/personal/repo-doctor/scripts/audit-repo.sh`, `evals/repo-doctor/run-tier1.sh`, `skills/personal/setup-repo/scripts/plan-setup.sh`, `evals/setup-repo/run-tier1.sh`, `evals/tier2-harness/run-tier1.sh`, and `scripts/run-tier2.py` are executable
- `evals/repo-doctor/evals.json`, `evals/setup-repo/evals.json`, `evals/shift-left/evals.json`, `evals/create-eval/evals.json`, `evals/project-goals/evals.json`, `evals/design-principles/evals.json`, `evals/empirical-research/evals.json`, `evals/evolve-skill/evals.json`, `evals/independent-review/evals.json`, and `evals/rank-backlog/evals.json` exist
- `scripts/check-skills.sh`, `scripts/sync-skills.sh`, `scripts/smoke-install.sh`, and `scripts/run-evals.sh` are executable

If doctor fails, fix the checkout before driving.

## Drive

Read `features/README.md`, then drive one mapped feature.

- Repo checks: `scripts/check-skills.sh`
- Public list: `npx skills add . --list --no-telemetry`
- Temp install: `scripts/smoke-install.sh`
- Personal install: `npx skills add . --skill repo-doctor -g` and `npx skills add . --skill setup-repo -g` into a temp HOME
- AGENTS.md line cap
- reserved-name collision gate
- Personal track hiding
- Tier 1 evals: `scripts/run-evals.sh`
- Tier 2 dry-run: `scripts/run-evals.sh --tier 2 --all --dry-run`
- Version comparison dry-run: `scripts/run-tier2.py --skill repo-doctor --baseline-ref HEAD --change rewrite --dry-run`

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
