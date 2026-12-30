#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CHECK="$ROOT/skills/engineering/design-principles/scripts/check-principles.py"
GRADER="$ROOT/evals/design-principles/grade-principles.py"
GRADER_TEST="$ROOT/evals/design-principles/test-grader.py"
CHECKER_TEST="$ROOT/evals/design-principles/test-checker.py"
SKILL="$ROOT/skills/engineering/design-principles/SKILL.md"
RESERVED="$ROOT/reserved.txt"
FIXTURES="$ROOT/evals/design-principles/fixtures"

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

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/design-principles-eval.XXXXXX")"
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
  shift
  local before after status out
  before="$(sha256_file "$fixture/DESIGN-PRINCIPLES.md")"
  set +e
  out="$(python3 "$CHECK" "$fixture" "$@" 2>"$WORKDIR/check.err")"
  status=$?
  set -e
  after="$(sha256_file "$fixture/DESIGN-PRINCIPLES.md")"
  [ "$before" = "$after" ] || fail "check-principles.py mutated $fixture/DESIGN-PRINCIPLES.md"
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
  printf '%s\n' "$out" | grep -q '^ok: DESIGN-PRINCIPLES.md valid$' \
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
expect_pass "$FIXTURES/over-cap"
expect_fail "$FIXTURES/platitude" "platitude"
expect_fail "$FIXTURES/missing-tradeoff" "tradeoff"
expect_fail "$FIXTURES/missing-enforcement" "enforcement"
expect_fail "$FIXTURES/example-copy-id" "example id"
expect_fail "$FIXTURES/example-copy-sentence" "example sentence"

missing_dir="$WORKDIR/missing"
mkdir -p "$missing_dir"
set +e
python3 "$CHECK" "$missing_dir" >/dev/null 2>"$WORKDIR/missing.err"
missing_status=$?
set -e
[ "$missing_status" -ne 0 ] || fail "missing DESIGN-PRINCIPLES.md should fail"
grep -q 'missing' "$WORKDIR/missing.err" || fail "missing DESIGN-PRINCIPLES.md error was unclear
$(cat "$WORKDIR/missing.err")"

grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'disable-model-invocation: true' "$SKILL" || fail "SKILL.md missing disable-model-invocation: true"
grep -q 'Refuse a platitude' "$SKILL" || fail "SKILL.md does not refuse platitudes"
grep -q 'Preserve existing ids and wording that still hold' "$SKILL" \
  || fail "SKILL.md does not preserve existing principle ids and wording"
grep -q 'what this choice gives up' "$SKILL" || fail "SKILL.md does not ask what the choice gives up"
grep -q 'accepting that' "$SKILL" && fail "SKILL.md still teaches the grader phrase accepting that"
grep -q 'at the cost of' "$SKILL" && fail "SKILL.md still teaches the grader phrase at the cost of"
grep -q 'real alternative' "$SKILL" || fail "SKILL.md does not ask for the real alternative"
grep -q 'same behavior' "$SKILL" || fail "SKILL.md does not require an alternative to the same behavior"
grep -q 'overwrites or appends' "$SKILL" || fail "SKILL.md does not record overwrite or append"
grep -q 'where files live' "$SKILL" || fail "SKILL.md does not skip path-only principles"
grep -q 'local, reversible commands' "$SKILL" || fail "SKILL.md does not limit probes to local reversible commands"
grep -q 'Run the commands those files name' "$SKILL" && fail "SKILL.md still tells the agent to run every named command"
grep -q 'surprising current behavior' "$SKILL" \
  || fail "SKILL.md does not ask for surprising current behavior"
grep -q 'cite a goal id only when the principle actually serves that goal' "$SKILL" \
  || fail "SKILL.md does not require a real goal connection"
grep -q 'at or under 32 lines' "$SKILL" && fail "SKILL.md still has a DESIGN-PRINCIPLES.md line cap"
grep -q 'default, or a hard invariant' "$SKILL" \
  || fail "SKILL.md does not allow defaults and hard invariants"
grep -q 'defaults, and hard invariants' "$SKILL" \
  || fail "SKILL.md description does not mention defaults and hard invariants"
grep -q 'check-principles.py' "$SKILL" || fail "SKILL.md does not mention check-principles.py"
grep -q 'DESIGN-PRINCIPLES.md' "$SKILL" || fail "SKILL.md does not mention DESIGN-PRINCIPLES.md"
grep -q 'GOALS.md' "$SKILL" || fail "SKILL.md does not mention GOALS.md"
grep -q 'PRINCIPLES.md' "$SKILL" || fail "SKILL.md does not mention PRINCIPLES.md"
grep -q 'Tradeoff: <choice> over <real alternative found in this repo>' "$SKILL" \
  || fail "SKILL.md template is not a shape-only placeholder"
grep -q '`<id>`: <pick> over <rejected>' "$SKILL" && fail "SKILL.md still has the one-line example"
grep -q 'Each principle must come from evidence in this repo' "$SKILL" \
  || fail "SKILL.md does not require principles from repo evidence"
python3 - "$ROOT/evals/design-principles/evals.json" <<'PY' || fail "holdout prompts must state the check-or-path rule"
import json
import sys

spec = json.load(open(sys.argv[1], encoding="utf-8"))
needed = "points to a check or path in the repo"
for case in spec["cases"]:
    if case["id"] in {"ledger-app-holdout", "queue-mailer-holdout", "harbor-cli-principles"}:
        if needed not in case["prompt"]:
            raise SystemExit("%s prompt missing check-or-path rule" % case["id"])
PY
grep -q 'help-over-silence' "$SKILL" && fail "SKILL.md still contains the copied example id"
grep -q 'start-over-readme' "$SKILL" && fail "SKILL.md still contains the copied example id"
grep -q 'principle-\*' "$SKILL" || fail "SKILL.md does not compose with principle-* skills"
grep -Eqi 'poteto|lauren|addyosmani|mattpocock' "$SKILL" && fail "SKILL.md name-drops an author"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'design-principles' "$RESERVED" && fail "design-principles is listed in reserved.txt"
skill_name=design-principles
case "$skill_name" in
  principle-*) fail "design-principles matches principle-*" ;;
esac

python3 "$GRADER_TEST" || fail "design-principles grader tests failed"
python3 "$CHECKER_TEST" || fail "design-principles checker tests failed"

echo "ok: design-principles tier 1"
