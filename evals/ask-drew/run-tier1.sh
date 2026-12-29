#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CHECK="$ROOT/scripts/check-ask-drew.py"
GRADER="$ROOT/evals/ask-drew/grade-ask.py"
GRADER_TEST="$ROOT/evals/ask-drew/test-grader.py"
CHECKER_TEST="$ROOT/evals/ask-drew/test-checker.py"
SKILL="$ROOT/skills/engineering/ask-drew/SKILL.md"
RESERVED="$ROOT/reserved.txt"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$CHECK" ] || fail "missing executable $CHECK"
[ -x "$GRADER" ] || fail "missing executable $GRADER"
[ -x "$GRADER_TEST" ] || fail "missing executable $GRADER_TEST"
[ -x "$CHECKER_TEST" ] || fail "missing executable $CHECKER_TEST"
[ -f "$SKILL" ] || fail "missing $SKILL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

python3 "$CHECK" || fail "ask-drew checks failed"

skill_lines="$(wc -l < "$SKILL" | tr -d ' ')"
[ "$skill_lines" -ge 25 ] && [ "$skill_lines" -le 35 ] \
  || fail "ask-drew SKILL.md has $skill_lines lines; need 25 to 35"
grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'disable-model-invocation: true' "$SKILL" || fail "SKILL.md missing disable-model-invocation: true"
grep -qi 'optional' "$SKILL" || fail "SKILL.md does not say the workflow is optional"
grep -qi 'nothing' "$SKILL" || fail "SKILL.md does not say when nothing fits"
grep -q 'unless the user asks' "$SKILL" || fail "SKILL.md starts work without an ask"
grep -q 'references/catalog.md' "$SKILL" || fail "SKILL.md does not point at catalog.md"
grep -q 'references/facts.md' "$SKILL" || fail "SKILL.md does not point at facts.md"
grep -q 'references/workflow.md' "$SKILL" || fail "SKILL.md does not point at workflow.md"
grep -qi 'do not search the web' "$SKILL" || fail "SKILL.md does not forbid web search for skill files"
catalog_hits="$(grep -c 'references/catalog.md' "$SKILL" || true)"
[ "$catalog_hits" -eq 1 ] || fail "SKILL.md mentions catalog.md $catalog_hits times; keep it once"
grep -Eqi 'poteto|lauren|addyosmani|mattpocock|cursor' "$SKILL" && fail "SKILL.md name-drops an author or uses cursor naming"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'ask-drew' "$RESERVED" && fail "ask-drew is listed in reserved.txt"
skill_name=ask-drew
case "$skill_name" in
  principle-*) fail "ask-drew matches principle-*" ;;
esac

python3 "$GRADER_TEST" || fail "ask-drew grader tests failed"
python3 "$CHECKER_TEST" || fail "ask-drew checker tests failed"

echo "ok: ask-drew tier 1"
