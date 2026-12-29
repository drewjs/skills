#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GRADER="$ROOT/evals/rank-backlog/grade-rank.py"
GRADER_TEST="$ROOT/evals/rank-backlog/test-grader.py"
SKILL="$ROOT/skills/engineering/rank-backlog/SKILL.md"
RESERVED="$ROOT/reserved.txt"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$GRADER" ] || fail "missing executable $GRADER"
[ -x "$GRADER_TEST" ] || fail "missing executable $GRADER_TEST"
[ -f "$SKILL" ] || fail "missing $SKILL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'disable-model-invocation: true' "$SKILL" || fail "SKILL.md missing disable-model-invocation: true"
grep -q 'open work this repository actually has' "$SKILL" || fail "SKILL.md does not rank the work the repo has"
grep -q 'Do not invent items' "$SKILL" || fail "SKILL.md does not forbid invented items"
grep -q 'Do not invent impact numbers' "$SKILL" || fail "SKILL.md does not forbid invented impact numbers"
grep -q 'When a goals file exists' "$SKILL" || fail "SKILL.md does not use a goals file"
grep -q 'reason tied to evidence you read' "$SKILL" || fail "SKILL.md does not tie ranks to evidence"
grep -q 'already finished' "$SKILL" || fail "SKILL.md does not drop finished items"
grep -q 'no evidence' "$SKILL" || fail "SKILL.md does not handle items without evidence"
grep -q 'could not rank' "$SKILL" || fail "SKILL.md does not say what it could not rank"
grep -q 'Do not start the work' "$SKILL" || fail "SKILL.md starts the work"
grep -q 'Do not edit files' "$SKILL" || fail "SKILL.md edits files"
grep -q 'Do not close issues' "$SKILL" || fail "SKILL.md closes issues"
grep -q 'optional' "$SKILL" || fail "SKILL.md does not say the skill is optional"
grep -q 'Rank: ID1' "$SKILL" && fail "SKILL.md mentions the eval rank line format"
grep -q 'Dropped: ID4' "$SKILL" && fail "SKILL.md mentions the eval dropped line format"
grep -Eqi 'poteto|lauren|addyosmani|mattpocock|cursor' "$SKILL" && fail "SKILL.md name-drops an author or uses cursor naming"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'rank-backlog' "$RESERVED" && fail "rank-backlog is listed in reserved.txt"
skill_name=rank-backlog
case "$skill_name" in
  principle-*) fail "rank-backlog matches principle-*" ;;
esac

python3 "$GRADER_TEST" || fail "rank-backlog grader tests failed"

echo "ok: rank-backlog tier 1"
