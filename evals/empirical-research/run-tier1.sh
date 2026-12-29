#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CHECK="$ROOT/skills/engineering/empirical-research/scripts/check-note.py"
GRADER="$ROOT/evals/empirical-research/grade-research.py"
GRADER_TEST="$ROOT/evals/empirical-research/test-grader.py"
CHECKER_TEST="$ROOT/evals/empirical-research/test-checker.py"
SKILL="$ROOT/skills/engineering/empirical-research/SKILL.md"
RESERVED="$ROOT/reserved.txt"
FIXTURES="$ROOT/evals/empirical-research/fixtures"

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

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/empirical-research-eval.XXXXXX")"
cleanup() {
  rm -rf "$WORKDIR"
}
trap cleanup EXIT

sha256_file() {
  python3 - "$1" <<'PY'
import hashlib
import sys

digest = hashlib.sha256()
with open(sys.argv[1], "rb") as handle:
    digest.update(handle.read())
print(digest.hexdigest())
PY
}

run_check() {
  local fixture="$1"
  local before after status out
  before="$(sha256_file "$fixture/note.md")"
  set +e
  out="$(python3 "$CHECK" "$fixture/note.md" "$fixture" 2>"$WORKDIR/check.err")"
  status=$?
  set -e
  after="$(sha256_file "$fixture/note.md")"
  [ "$before" = "$after" ] || fail "check-note.py mutated $fixture/note.md"
  printf '%s\n' "$out"
  return "$status"
}

expect_pass() {
  local fixture="$1"
  local out status
  set +e
  out="$(run_check "$fixture")"
  status=$?
  set -e
  [ "$status" -eq 0 ] || fail "expected pass for $fixture
$out
$(cat "$WORKDIR/check.err")"
  printf '%s\n' "$out" | grep -q '^ok: research note valid$' \
    || fail "pass fixture missing success line
$out"
}

expect_fail() {
  local fixture="$1"
  local needle="$2"
  local out status
  set +e
  out="$(run_check "$fixture")"
  status=$?
  set -e
  [ "$status" -ne 0 ] || fail "expected fail for $fixture
$out"
  grep -q "$needle" "$WORKDIR/check.err" \
    || fail "fail fixture $fixture missing error $needle
$(cat "$WORKDIR/check.err")"
}

expect_pass "$FIXTURES/valid"
expect_fail "$FIXTURES/missing-command" "command"
expect_fail "$FIXTURES/missing-observed" "observed"
expect_fail "$FIXTURES/bad-recommendation" "recommendation"
expect_fail "$FIXTURES/unknown-id" "cited id"
expect_fail "$FIXTURES/trust-me" "unchecked"
expect_fail "$FIXTURES/over-cap" "cap is 25"
expect_fail "$FIXTURES/placeholder-copy" "placeholder"
expect_fail "$FIXTURES/bare-affects" "short reason"

grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'disable-model-invocation: true' "$SKILL" || fail "SKILL.md missing disable-model-invocation: true"
grep -q 'check-note.py' "$SKILL" || fail "SKILL.md does not mention check-note.py"
grep -q 'GOALS.md' "$SKILL" || fail "SKILL.md does not mention GOALS.md"
grep -q 'DESIGN-PRINCIPLES.md' "$SKILL" || fail "SKILL.md does not mention DESIGN-PRINCIPLES.md"
grep -q '`<command>`: <observed>' "$SKILL" || fail "SKILL.md template is not a shape-only placeholder"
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
grep -q 'medium.*docs and code conflict' "$SKILL" \
  || fail "SKILL.md does not use medium when docs and code conflict"
grep -q 'low.*no probe ran' "$SKILL" \
  || fail "SKILL.md does not use low when no probe ran"
grep -q 'next command that is not already in Evidence' "$SKILL" \
  || fail "SKILL.md does not require a new next probe"
grep -q 'recommend `reject`' "$SKILL" \
  || fail "SKILL.md does not reject a no-benefit removal"
grep -q 'needs-more` only when probes cannot tell' "$SKILL" \
  || fail "SKILL.md does not limit needs-more"
grep -q 'prose verdict and Recommendation the same' "$SKILL" \
  || fail "SKILL.md does not keep prose and Recommendation aligned"
grep -q 'because <reason>' "$SKILL" \
  || fail "SKILL.md does not require a reason after each Affects id"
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
python3 "$CHECKER_TEST" || fail "empirical-research checker tests failed"

echo "ok: empirical-research tier 1"
