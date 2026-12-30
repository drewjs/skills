#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUNNER="$ROOT/skills/engineering/planted-bugs/scripts/run-planted-bugs.py"
RUNNER_TEST="$ROOT/evals/planted-bugs/test-runner.py"
GRADER="$ROOT/evals/planted-bugs/grade-bugs.py"
GRADER_TEST="$ROOT/evals/planted-bugs/test-grader.py"
SKILL="$ROOT/skills/engineering/planted-bugs/SKILL.md"
TEMPLATE="$ROOT/skills/engineering/planted-bugs/templates/ci.yml"
RESERVED="$ROOT/reserved.txt"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$RUNNER" ] || fail "missing executable $RUNNER"
[ -x "$RUNNER_TEST" ] || fail "missing executable $RUNNER_TEST"
[ -x "$GRADER" ] || fail "missing executable $GRADER"
[ -x "$GRADER_TEST" ] || fail "missing executable $GRADER_TEST"
[ -f "$SKILL" ] || fail "missing $SKILL"
[ -f "$TEMPLATE" ] || fail "missing $TEMPLATE"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'disable-model-invocation: true' "$SKILL" || fail "SKILL.md missing disable-model-invocation: true"
grep -q 'GOALS.md' "$SKILL" || fail "SKILL.md does not read GOALS.md"
grep -q 'working tree, index, branches, and stashes stay untouched' "$SKILL" || fail "SKILL.md does not keep the working tree untouched"
grep -q 'Zero planted bugs' "$SKILL" || fail "SKILL.md does not treat zero bugs as an error"
grep -q 'timeout is a timeout, not a catch' "$SKILL" || fail "SKILL.md treats timeout as a catch"
grep -q 'broken copy or missing dependency is not a catch' "$SKILL" || fail "SKILL.md counts a broken copy as a catch"
grep -q 'Do not install it by default' "$SKILL" || fail "SKILL.md installs the CI template by default"
grep -q 'guards against deploy, publish, and migrate' "$SKILL" || fail "SKILL.md does not guard deploy, publish, or migrate"
grep -q 'That guard is not a guarantee' "$SKILL" || fail "SKILL.md treats the deploy guard as a guarantee"
grep -Eqi 'poteto|lauren|addyosmani|mattpocock|cursor' "$SKILL" && fail "SKILL.md name-drops an author or uses cursor naming"

grep -q 'permissions:' "$TEMPLATE" || fail "CI template missing permissions"
grep -q 'contents: read' "$TEMPLATE" || fail "CI template missing contents: read"
grep -Eq 'actions/checkout@[0-9a-f]{40}' "$TEMPLATE" || fail "CI template does not pin checkout"
grep -q 'contents: write' "$TEMPLATE" && fail "CI template grants write permissions"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'planted-bugs' "$RESERVED" && fail "planted-bugs is listed in reserved.txt"
skill_name=planted-bugs
case "$skill_name" in
  principle-*) fail "planted-bugs matches principle-*" ;;
esac

python3 "$RUNNER_TEST" || fail "planted-bugs runner tests failed"
python3 "$GRADER_TEST" || fail "planted-bugs grader tests failed"

echo "ok: planted-bugs tier 1"
