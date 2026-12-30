#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GRADER="$ROOT/evals/writing-for-agents/grade-writing.py"
GRADER_TEST="$ROOT/evals/writing-for-agents/test-grader.py"
SKILL="$ROOT/skills/personal/writing-for-agents/SKILL.md"
NEW_SKILL="$ROOT/.agents/skills/new-skill/SKILL.md"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$GRADER" ] || fail "missing executable $GRADER"
[ -x "$GRADER_TEST" ] || fail "missing executable $GRADER_TEST"
[ -f "$SKILL" ] || fail "missing $SKILL"
[ -f "$ROOT/skills/personal/writing-for-agents/SKILL-MECHANICS.md" ] \
  || fail "missing SKILL-MECHANICS.md"
[ -f "$NEW_SKILL" ] || fail "missing $NEW_SKILL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

grep -q 'internal: true' "$SKILL" || fail "SKILL.md missing metadata.internal: true"
grep -q 'disable-model-invocation: true' "$SKILL" && fail "SKILL.md is not model-invoked"
grep -q 'Writing documents for agents' "$SKILL" || fail "SKILL.md lost the upstream description"
grep -q 'writing-for-agents/SKILL.md' "$NEW_SKILL" || fail "new-skill does not read writing-for-agents"
grep -q 'SKILL-MECHANICS.md' "$NEW_SKILL" || fail "new-skill does not read SKILL-MECHANICS.md"
grep -q 'writing-great-skills' "$NEW_SKILL" && fail "new-skill still looks for writing-great-skills"
grep -q 'GLOSSARY.md' "$NEW_SKILL" && fail "new-skill still looks for GLOSSARY.md"
[ -f "$ROOT/.agents/skills/writing-for-agents/SKILL.md" ] \
  || fail "missing repo-local writing-for-agents link"

python3 "$GRADER_TEST" || fail "writing-for-agents grader tests failed"

echo "ok: writing-for-agents tier 1"
