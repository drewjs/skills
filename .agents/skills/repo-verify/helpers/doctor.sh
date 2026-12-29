#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $1" >&2
  exit 1
}

jq empty "$ROOT/sources.json" >/dev/null 2>&1 || fail "sources.json is missing or invalid"
[ -f "$ROOT/skills/engineering/pr/SKILL.md" ] || fail "missing skills/engineering/pr/SKILL.md"
[ -f "$ROOT/skills/engineering/create-eval/SKILL.md" ] || fail "missing skills/engineering/create-eval/SKILL.md"
[ -f "$ROOT/skills/engineering/project-goals/SKILL.md" ] || fail "missing skills/engineering/project-goals/SKILL.md"
[ -f "$ROOT/skills/engineering/design-principles/SKILL.md" ] || fail "missing skills/engineering/design-principles/SKILL.md"
[ -f "$ROOT/skills/engineering/empirical-research/SKILL.md" ] || fail "missing skills/engineering/empirical-research/SKILL.md"
[ -f "$ROOT/skills/engineering/rank-backlog/SKILL.md" ] || fail "missing skills/engineering/rank-backlog/SKILL.md"
[ -f "$ROOT/skills/engineering/ask-drew/SKILL.md" ] || fail "missing skills/engineering/ask-drew/SKILL.md"
[ -f "$ROOT/skills/engineering/ask-drew/references/catalog.md" ] || fail "missing skills/engineering/ask-drew/references/catalog.md"
[ -f "$ROOT/skills/engineering/ask-drew/references/facts.md" ] || fail "missing skills/engineering/ask-drew/references/facts.md"
[ -f "$ROOT/.agents/skills/pr/SKILL.md" ] || fail "missing .agents/skills/pr/SKILL.md"
[ -f "$ROOT/.agents/skills/create-eval/SKILL.md" ] || fail "missing .agents/skills/create-eval/SKILL.md"
[ -f "$ROOT/.agents/skills/project-goals/SKILL.md" ] || fail "missing .agents/skills/project-goals/SKILL.md"
[ -f "$ROOT/.agents/skills/design-principles/SKILL.md" ] || fail "missing .agents/skills/design-principles/SKILL.md"
[ -f "$ROOT/.agents/skills/empirical-research/SKILL.md" ] || fail "missing .agents/skills/empirical-research/SKILL.md"
[ -f "$ROOT/.agents/skills/rank-backlog/SKILL.md" ] || fail "missing .agents/skills/rank-backlog/SKILL.md"
[ -f "$ROOT/.agents/skills/ask-drew/SKILL.md" ] || fail "missing .agents/skills/ask-drew/SKILL.md"
[ -d "$ROOT/skills/personal" ] || fail "missing skills/personal"
[ -f "$ROOT/PRINCIPLES.md" ] || fail "missing PRINCIPLES.md"
[ -f "$ROOT/reserved.txt" ] || fail "missing reserved.txt"
[ -f "$ROOT/evals/README.md" ] || fail "missing evals/README.md"
[ -x "$ROOT/skills/engineering/create-eval/scripts/validate-eval-spec.py" ] || fail "missing executable skills/engineering/create-eval/scripts/validate-eval-spec.py"
[ -x "$ROOT/evals/create-eval/run-tier1.sh" ] || fail "missing executable evals/create-eval/run-tier1.sh"
[ -x "$ROOT/skills/engineering/project-goals/scripts/check-goals.py" ] || fail "missing executable skills/engineering/project-goals/scripts/check-goals.py"
[ -x "$ROOT/evals/project-goals/run-tier1.sh" ] || fail "missing executable evals/project-goals/run-tier1.sh"
[ -x "$ROOT/skills/engineering/design-principles/scripts/check-principles.py" ] || fail "missing executable skills/engineering/design-principles/scripts/check-principles.py"
[ -x "$ROOT/evals/design-principles/run-tier1.sh" ] || fail "missing executable evals/design-principles/run-tier1.sh"
[ -x "$ROOT/skills/engineering/empirical-research/scripts/check-note.py" ] || fail "missing executable skills/engineering/empirical-research/scripts/check-note.py"
[ -x "$ROOT/evals/empirical-research/run-tier1.sh" ] || fail "missing executable evals/empirical-research/run-tier1.sh"
[ -x "$ROOT/evals/rank-backlog/run-tier1.sh" ] || fail "missing executable evals/rank-backlog/run-tier1.sh"
[ -x "$ROOT/evals/ask-drew/run-tier1.sh" ] || fail "missing executable evals/ask-drew/run-tier1.sh"
[ -x "$ROOT/skills/personal/setup-repo/scripts/plan-setup.sh" ] || fail "missing executable skills/personal/setup-repo/scripts/plan-setup.sh"
[ -x "$ROOT/evals/setup-repo/run-tier1.sh" ] || fail "missing executable evals/setup-repo/run-tier1.sh"
[ -x "$ROOT/scripts/run-tier2.py" ] || fail "missing executable scripts/run-tier2.py"
[ -x "$ROOT/evals/tier2-harness/run-tier1.sh" ] || fail "missing executable evals/tier2-harness/run-tier1.sh"
[ -f "$ROOT/evals/setup-repo/evals.json" ] || fail "missing evals/setup-repo/evals.json"
[ -f "$ROOT/evals/create-eval/evals.json" ] || fail "missing evals/create-eval/evals.json"
[ -f "$ROOT/evals/project-goals/evals.json" ] || fail "missing evals/project-goals/evals.json"
[ -f "$ROOT/evals/design-principles/evals.json" ] || fail "missing evals/design-principles/evals.json"
[ -f "$ROOT/evals/empirical-research/evals.json" ] || fail "missing evals/empirical-research/evals.json"
[ -f "$ROOT/evals/rank-backlog/evals.json" ] || fail "missing evals/rank-backlog/evals.json"
[ -f "$ROOT/evals/ask-drew/evals.json" ] || fail "missing evals/ask-drew/evals.json"

realpath_py() {
  python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$1"
}

public_pr="$(realpath_py "$ROOT/skills/engineering/pr/SKILL.md")"
local_pr="$(realpath_py "$ROOT/.agents/skills/pr/SKILL.md")"
[ "$public_pr" = "$local_pr" ] || fail ".agents/skills/pr/SKILL.md does not resolve to the public pr skill"
public_eval="$(realpath_py "$ROOT/skills/engineering/create-eval/SKILL.md")"
local_eval="$(realpath_py "$ROOT/.agents/skills/create-eval/SKILL.md")"
[ "$public_eval" = "$local_eval" ] || fail ".agents/skills/create-eval/SKILL.md does not resolve to the public create-eval skill"
public_goals="$(realpath_py "$ROOT/skills/engineering/project-goals/SKILL.md")"
local_goals="$(realpath_py "$ROOT/.agents/skills/project-goals/SKILL.md")"
[ "$public_goals" = "$local_goals" ] || fail ".agents/skills/project-goals/SKILL.md does not resolve to the public project-goals skill"
public_principles="$(realpath_py "$ROOT/skills/engineering/design-principles/SKILL.md")"
local_principles="$(realpath_py "$ROOT/.agents/skills/design-principles/SKILL.md")"
[ "$public_principles" = "$local_principles" ] || fail ".agents/skills/design-principles/SKILL.md does not resolve to the public design-principles skill"
public_research="$(realpath_py "$ROOT/skills/engineering/empirical-research/SKILL.md")"
local_research="$(realpath_py "$ROOT/.agents/skills/empirical-research/SKILL.md")"
[ "$public_research" = "$local_research" ] || fail ".agents/skills/empirical-research/SKILL.md does not resolve to the public empirical-research skill"
public_rank="$(realpath_py "$ROOT/skills/engineering/rank-backlog/SKILL.md")"
local_rank="$(realpath_py "$ROOT/.agents/skills/rank-backlog/SKILL.md")"
[ "$public_rank" = "$local_rank" ] || fail ".agents/skills/rank-backlog/SKILL.md does not resolve to the public rank-backlog skill"
public_ask="$(realpath_py "$ROOT/skills/engineering/ask-drew/SKILL.md")"
local_ask="$(realpath_py "$ROOT/.agents/skills/ask-drew/SKILL.md")"
[ "$public_ask" = "$local_ask" ] || fail ".agents/skills/ask-drew/SKILL.md does not resolve to the public ask-drew skill"

for script in scripts/check-skills.sh scripts/sync-skills.sh scripts/smoke-install.sh scripts/run-evals.sh; do
  [ -x "$ROOT/$script" ] || fail "missing executable $script"
done

echo "ok: doctor"
