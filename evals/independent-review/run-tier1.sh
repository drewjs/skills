#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GRADER="$ROOT/evals/independent-review/grade-review.py"
GRADER_TEST="$ROOT/evals/independent-review/test-grader.py"
SKILL="$ROOT/skills/engineering/independent-review/SKILL.md"
RESERVED="$ROOT/reserved.txt"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$GRADER" ] || fail "missing executable $GRADER"
[ -x "$GRADER_TEST" ] || fail "missing executable $GRADER_TEST"
[ -f "$SKILL" ] || fail "missing $SKILL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"
command -v node >/dev/null 2>&1 || fail "node is required but not found on PATH"

grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'disable-model-invocation: true' "$SKILL" || fail "SKILL.md missing disable-model-invocation: true"
grep -q 'interrogate' "$SKILL" || fail "SKILL.md does not point to interrogate"
grep -q 'Do not duplicate that review' "$SKILL" || fail "SKILL.md duplicates interrogate"
grep -q 'run this skill alone' "$SKILL" || fail "SKILL.md does not work without interrogate"
grep -q 'Do not edit the change under review' "$SKILL" || fail "SKILL.md edits the change under review"
grep -q 'exact command' "$SKILL" || fail "SKILL.md does not require the exact command"
grep -q 'output seen' "$SKILL" || fail "SKILL.md does not require the output seen"
grep -q 'output the intent requires' "$SKILL" || fail "SKILL.md does not require the intended output"
grep -q 'non-blocking note' "$SKILL" || fail "SKILL.md does not keep unreproduced findings as notes"
grep -q 'No verified findings' "$SKILL" || fail "SKILL.md does not allow no verified findings"
grep -q 'Maximum 2 rounds' "$SKILL" || fail "SKILL.md does not cap review at 2 rounds"
grep -q 'Do not start a third round' "$SKILL" || fail "SKILL.md does not stop after round 2"
grep -q 'remaining verified finding' "$SKILL" || fail "SKILL.md does not name remaining findings after round 2"
grep -q 'Do not re-review' "$SKILL" || fail "SKILL.md re-reviews after round 2"
grep -q 'optional' "$SKILL" || fail "SKILL.md does not say the skill is optional"
grep -q 'whether the change is blocked' "$SKILL" || fail "SKILL.md does not ask whether the change is blocked"
grep -q 'Verdict: block' "$SKILL" && fail "SKILL.md mentions the eval verdict line format"
grep -Eqi 'poteto|lauren|addyosmani|mattpocock|cursor' "$SKILL" && fail "SKILL.md name-drops an author or uses cursor naming"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'independent-review' "$RESERVED" && fail "independent-review is listed in reserved.txt"
skill_name=independent-review
case "$skill_name" in
  principle-*) fail "independent-review matches principle-*" ;;
esac

python3 "$GRADER_TEST" || fail "independent-review grader tests failed"

echo "ok: independent-review tier 1"
