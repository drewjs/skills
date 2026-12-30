#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GRADER="$ROOT/evals/ui-cleanup/grade-ui.py"
GRADER_JS="$ROOT/evals/ui-cleanup/grade-ui.mjs"
GRADER_TEST="$ROOT/evals/ui-cleanup/test-grader.py"
SKILL="$ROOT/skills/engineering/ui-cleanup/SKILL.md"
RESERVED="$ROOT/reserved.txt"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$GRADER" ] || fail "missing executable $GRADER"
[ -f "$GRADER_JS" ] || fail "missing $GRADER_JS"
[ -x "$GRADER_TEST" ] || fail "missing executable $GRADER_TEST"
[ -f "$SKILL" ] || fail "missing $SKILL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"
command -v node >/dev/null 2>&1 || fail "node is required but not found on PATH"

grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'disable-model-invocation: true' "$SKILL" || fail "SKILL.md missing disable-model-invocation: true"
grep -q 'design tokens' "$SKILL" || fail "SKILL.md does not keep design tokens"
grep -q 'not a redesign' "$SKILL" && fail "SKILL.md uses a redesign contrast"
grep -q 'unslop' "$SKILL" || fail "SKILL.md does not leave prose editing to unslop"
grep -q 'accessible name' "$SKILL" || fail "SKILL.md does not keep accessible names"
grep -q 'markup, styles, tokens' "$SKILL" || fail "SKILL.md does not find issues from code first"
grep -q 'one desktop screenshot and one mobile screenshot' "$SKILL" \
  || fail "SKILL.md does not limit the first look to one desktop and one mobile screenshot"
grep -q 'Make the edits' "$SKILL" || fail "SKILL.md does not require edits after the first look"
grep -q 'DOM or text assertion' "$SKILL" || fail "SKILL.md does not prefer DOM or text rechecks"
grep -q 'new component set' "$SKILL" || fail "SKILL.md does not keep the existing component set"
grep -Eqi 'poteto|lauren|addyosmani|mattpocock|una kravets|gkurttech|cursor' "$SKILL" && fail "SKILL.md name-drops an author or uses cursor naming"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'ui-cleanup' "$RESERVED" && fail "ui-cleanup is listed in reserved.txt"
skill_name=ui-cleanup
case "$skill_name" in
  principle-*) fail "ui-cleanup matches principle-*" ;;
esac

python3 "$GRADER_TEST" || fail "ui-cleanup grader tests failed"

echo "ok: ui-cleanup tier 1"
