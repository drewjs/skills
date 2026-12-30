#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CHECK="$ROOT/skills/engineering/project-goals/scripts/check-goals.py"
GRADER="$ROOT/evals/project-goals/grade-goals.py"
GRADER_TEST="$ROOT/evals/project-goals/test-grader.py"
SKILL="$ROOT/skills/engineering/project-goals/SKILL.md"
RESERVED="$ROOT/reserved.txt"
FIXTURES="$ROOT/evals/project-goals/fixtures"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$CHECK" ] || fail "missing executable $CHECK"
[ -x "$GRADER" ] || fail "missing executable $GRADER"
[ -x "$GRADER_TEST" ] || fail "missing executable $GRADER_TEST"
[ -f "$SKILL" ] || fail "missing $SKILL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/project-goals-eval.XXXXXX")"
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
  before="$(sha256_file "$fixture/GOALS.md")"
  set +e
  out="$(python3 "$CHECK" "$fixture" "$@" 2>"$WORKDIR/check.err")"
  status=$?
  set -e
  after="$(sha256_file "$fixture/GOALS.md")"
  [ "$before" = "$after" ] || fail "check-goals.py mutated $fixture/GOALS.md"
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
  printf '%s\n' "$out" | grep -q '^ok: GOALS.md valid$' \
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
expect_pass "$FIXTURES/priority"
expect_pass "$FIXTURES/over-cap"
expect_pass "$FIXTURES/no-subsystem"
expect_fail "$FIXTURES/vague" "vague"
expect_fail "$FIXTURES/missing-check" "command"
expect_fail "$FIXTURES/stub-only" "stubs"
expect_fail "$FIXTURES/duplicate-command" "share command"

missing_dir="$WORKDIR/missing"
mkdir -p "$missing_dir"
set +e
python3 "$CHECK" "$missing_dir" >/dev/null 2>"$WORKDIR/missing.err"
missing_status=$?
set -e
[ "$missing_status" -ne 0 ] || fail "missing GOALS.md should fail"
grep -q 'missing' "$WORKDIR/missing.err" || fail "missing GOALS.md error was unclear
$(cat "$WORKDIR/missing.err")"

grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'disable-model-invocation: true' "$SKILL" || fail "SKILL.md missing disable-model-invocation: true"
grep -q 'Refuse a vague goal' "$SKILL" || fail "SKILL.md does not refuse vague goals"
grep -q 'priority order' "$SKILL" || fail "SKILL.md does not ask for priority order"
grep -q 'verification bar' "$SKILL" || fail "SKILL.md does not ask for a verification bar"
grep -q 'not met' "$SKILL" || fail "SKILL.md does not mark unmet goals"
grep -q 'check is missing' "$SKILL" || fail "SKILL.md does not say when the check is missing"
grep -q "isn't measured yet" "$SKILL" || fail "SKILL.md does not allow an unmeasured baseline"
grep -q 'measured baseline' "$SKILL" || fail "SKILL.md does not ask for a measured baseline"
grep -q 'local, reversible commands' "$SKILL" || fail "SKILL.md does not limit probes to local reversible commands"
grep -q 'Run the commands those files name' "$SKILL" && fail "SKILL.md still tells the agent to run every named command"
grep -q 'say it was not run' "$SKILL" || fail "SKILL.md does not say when a not-met check was not run"
grep -q 'subprocess' "$ROOT/skills/engineering/project-goals/scripts/check-goals.py" \
  && fail "check-goals.py must stay static and never execute a cited command"
grep -q 'shell=True' "$ROOT/skills/engineering/project-goals/scripts/check-goals.py" \
  && fail "check-goals.py must not run commands with shell=True"
grep -q 'must fail while the goal is unmet' "$SKILL" \
  || fail "SKILL.md does not require a failing check for an unmet goal"
grep -q 'Cite only commands and features the repo already supports' "$SKILL" \
  || fail "SKILL.md does not forbid invented commands"
grep -q 'Take goals from that evidence' "$SKILL" \
  || fail "SKILL.md does not take goals from repo evidence"
grep -q 'stub, heading, or file exists' "$SKILL" \
  || fail "SKILL.md does not refuse stub-only goals"
grep -q 'same outcome' "$SKILL" \
  || fail "SKILL.md does not merge goals that describe the same outcome"
grep -q 'at or under 32 lines' "$SKILL" && fail "SKILL.md still has a GOALS.md line cap"
grep -q 'exits 0 with 0 failures' "$SKILL" || fail "SKILL.md example does not show a verification bar"
grep -q 'check-goals.py' "$SKILL" || fail "SKILL.md does not mention check-goals.py"
grep -q 'GOALS.md' "$SKILL" || fail "SKILL.md does not mention GOALS.md"
grep -q 'Keep this file at or under 32 lines' "$SKILL" && fail "SKILL.md template still has the cap line"
grep -q 'npm test' "$SKILL" || fail "SKILL.md template missing npm test"
grep -q 'node src/index.js --help' "$SKILL" || fail "SKILL.md template missing --help check"
grep -q 'Keep this file at or under 32 lines' "$FIXTURES/valid/GOALS.md" && fail "valid fixture still has the cap line"
grep -q 'create-verification-skill' "$SKILL" || fail "SKILL.md does not compose with create-verification-skill"
grep -q 'tdd' "$SKILL" || fail "SKILL.md does not compose with tdd"
grep -Eqi 'poteto|lauren|addyosmani|mattpocock' "$SKILL" && fail "SKILL.md name-drops an author"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'project-goals' "$RESERVED" && fail "project-goals is listed in reserved.txt"
skill_name=project-goals
case "$skill_name" in
  principle-*) fail "project-goals matches principle-*" ;;
esac

python3 "$GRADER_TEST" || fail "project-goals grader tests failed"

echo "ok: project-goals tier 1"
