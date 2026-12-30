#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
GRADER="$ROOT/evals/empirical-research/grade-research.py"
GRADER_TEST="$ROOT/evals/empirical-research/test-grader.py"
SKILL="$ROOT/skills/engineering/empirical-research/SKILL.md"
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
grep -q 'check-note.py' "$SKILL" && fail "SKILL.md still requires check-note.py"
grep -q 'GOALS.md' "$SKILL" || fail "SKILL.md does not mention GOALS.md"
grep -q 'DESIGN-PRINCIPLES.md' "$SKILL" || fail "SKILL.md does not mention DESIGN-PRINCIPLES.md"
grep -q 'Layout is optional' "$SKILL" || fail "SKILL.md does not make note layout optional"
grep -q 'Never present an unchecked claim as fact' "$SKILL" \
  || fail "SKILL.md does not refuse unchecked claims"
grep -q 'Probe to disprove the idea' "$SKILL" \
  || fail "SKILL.md does not frame probes as disproof"
grep -q 'read-only lookup of a primary source' "$SKILL" \
  || fail "SKILL.md does not allow read-only primary-source lookup"
grep -q 'Use the network only for a read-only lookup of a primary source' "$SKILL" \
  || fail "SKILL.md does not limit network use to read-only primary-source lookup"
grep -q 'Do not install packages unless the user asks' "$SKILL" \
  || fail "SKILL.md does not forbid installs unless asked"
grep -q 'relevant existing skills' "$SKILL" \
  || fail "SKILL.md does not read relevant existing skills"
grep -q 'file modes' "$SKILL" \
  || fail "SKILL.md does not require comparing file modes"
grep -q 'untracked files' "$SKILL" \
  || fail "SKILL.md does not require comparing untracked files"
grep -q 'Restore anything probes changed' "$SKILL" \
  || fail "SKILL.md does not require restoring probe side effects"
grep -q 'restore is impossible' "$SKILL" \
  || fail "SKILL.md does not say to note when restore is impossible"
grep -q 'high.*direct probes agree with the docs and the code' "$SKILL" \
  || fail "SKILL.md does not tie high confidence to consistent direct probes"
grep -q 'flag is used' "$SKILL" \
  || fail "SKILL.md does not say a working flag is not usage evidence"
grep -q 'aimed at the open question' "$SKILL" \
  || fail "SKILL.md does not target the next probe at the open question"
grep -q 'medium.*docs and code conflict' "$SKILL" \
  || fail "SKILL.md does not use medium when docs and code conflict"
grep -q 'low.*no probe ran' "$SKILL" \
  || fail "SKILL.md does not use low when no probe ran"
grep -q 'recommend `reject`' "$SKILL" \
  || fail "SKILL.md does not reject a no-benefit removal"
grep -q 'needs-more` only when probes cannot tell' "$SKILL" \
  || fail "SKILL.md does not limit needs-more"
grep -q 'principle-prove-it-works' "$SKILL" || fail "SKILL.md does not compose with principle-prove-it-works"
grep -q 'usage: harbor-cli' "$SKILL" && fail "SKILL.md still contains a copyable example"
grep -q 'batch mode is not implemented' "$SKILL" && fail "SKILL.md still contains a copyable example"
grep -Eqi 'poteto|lauren|addyosmani|mattpocock' "$SKILL" && fail "SKILL.md name-drops an author"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'empirical-research' "$RESERVED" && fail "empirical-research is listed in reserved.txt"
skill_name=empirical-research
case "$skill_name" in
  principle-*) fail "empirical-research matches principle-*" ;;
esac

python3 "$GRADER_TEST" || fail "empirical-research grader tests failed"

echo "ok: empirical-research tier 1"
