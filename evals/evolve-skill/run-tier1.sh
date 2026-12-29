#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GRADER="$ROOT/evals/evolve-skill/grade-evolve.py"
GRADER_TEST="$ROOT/evals/evolve-skill/test-grader.py"
SKILL="$ROOT/skills/engineering/evolve-skill/SKILL.md"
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
grep -q 'One incident is not enough' "$SKILL" || fail "SKILL.md does not refuse a one-off"
grep -q 'quotes from the evidence' "$SKILL" || fail "SKILL.md does not require quotes from the evidence"
grep -q 'shift-left' "$SKILL" || fail "SKILL.md does not point to shift-left"
grep -q 'vendored skill' "$SKILL" || fail "SKILL.md does not refuse vendored skills"
grep -q 'Never tune on holdout cases' "$SKILL" || fail "SKILL.md does not forbid tuning on holdout cases"
grep -q 'Ask before any live run' "$SKILL" || fail "SKILL.md does not ask before a live run"
grep -q -- '--baseline-ref' "$SKILL" || fail "SKILL.md does not mention --baseline-ref"
grep -q -- '--ablate' "$SKILL" || fail "SKILL.md does not mention --ablate"
grep -q 'k=1 is a smoke check' "$SKILL" || fail "SKILL.md does not say k=1 is a smoke check"
grep -q 'Keep on `keep`' "$SKILL" || fail "SKILL.md does not keep on keep"
grep -q 'Revert on `reject`' "$SKILL" || fail "SKILL.md does not revert on reject"
grep -q 'no measurable difference' "$SKILL" || fail "SKILL.md does not handle no measurable difference"
grep -q 'inconclusive' "$SKILL" || fail "SKILL.md does not handle inconclusive"
grep -q 'Never keep or revert an inconclusive result' "$SKILL" \
  || fail "SKILL.md does not forbid keep or revert on inconclusive"
grep -q 'reflect' "$SKILL" || fail "SKILL.md does not mention reflect"
grep -q 'correct' "$SKILL" || fail "SKILL.md does not mention correct"
grep -q 'unmeasured' "$SKILL" || fail "SKILL.md does not say when an edit is unmeasured"
grep -Eqi 'smallest edit' "$SKILL" \
  || fail "SKILL.md does not say to make the smallest edit"
grep -qi 'reread' "$SKILL" \
  || fail "SKILL.md does not reread the edited instruction"
grep -Eqi 'would have prevented|would prevent' "$SKILL" \
  || fail "SKILL.md does not confirm the edit would have prevented each quoted failure"
grep -qi 'condition that let the failure happen' "$SKILL" \
  || fail "SKILL.md does not keep editing while the failure condition remains"
grep -qi 'edit is not done' "$SKILL" \
  || fail "SKILL.md does not say the edit is unfinished while the condition remains"
grep -Eqi 'poteto|lauren|addyosmani|mattpocock' "$SKILL" && fail "SKILL.md name-drops an author"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'evolve-skill' "$RESERVED" && fail "evolve-skill is listed in reserved.txt"
skill_name=evolve-skill
case "$skill_name" in
  principle-*) fail "evolve-skill matches principle-*" ;;
esac

python3 "$GRADER_TEST" || fail "evolve-skill grader tests failed"

echo "ok: evolve-skill tier 1"
