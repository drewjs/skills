#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
RUNNER="$ROOT/scripts/run-evals.sh"
PASS_MOCK="$ROOT/evals/tier2-harness/mock-pass.sh"
MUTATE_MOCK="$ROOT/evals/tier2-harness/mock-mutate.sh"
MISS_MOCK="$ROOT/evals/tier2-harness/mock-miss.sh"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$ROOT/scripts/run-tier2.py" ] || fail "missing executable scripts/run-tier2.py"
[ -x "$PASS_MOCK" ] || fail "missing executable $PASS_MOCK"
[ -x "$MUTATE_MOCK" ] || fail "missing executable $MUTATE_MOCK"
[ -x "$MISS_MOCK" ] || fail "missing executable $MISS_MOCK"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

python3 "$ROOT/scripts/run-tier2.py" --validate >/dev/null \
  || fail "tier 2 spec validation failed"

dry_out="$("$RUNNER" --tier 2 --all --dry-run)" || fail "tier 2 dry-run failed
$dry_out"
printf '%s\n' "$dry_out" | grep -q 'ok: tier 2 dry-run' \
  || fail "tier 2 dry-run missing success line
$dry_out"
printf '%s\n' "$dry_out" | grep -q 'agent -p' \
  || fail "tier 2 dry-run did not print the default agent command
$dry_out"

pass_out="$(EVAL_RUNNER_CMD="$PASS_MOCK" "$RUNNER" --tier 2 --skill repo-doctor)" \
  || fail "passing mock runner failed
$pass_out"
printf '%s\n' "$pass_out" | grep -q 'ok: tier 2 evals passed' \
  || fail "passing mock runner missing success line
$pass_out"

set +e
mutate_out="$(EVAL_RUNNER_CMD="$MUTATE_MOCK" "$RUNNER" --tier 2 --skill repo-doctor 2>&1)"
mutate_status=$?
miss_out="$(EVAL_RUNNER_CMD="$MISS_MOCK" "$RUNNER" --tier 2 --skill repo-doctor 2>&1)"
miss_status=$?
set -e

[ "$mutate_status" -ne 0 ] || fail "mutating mock runner unexpectedly passed
$mutate_out"
printf '%s\n' "$mutate_out" | grep -q 'read_only fixture changed' \
  || fail "mutating mock runner did not fail the read_only snapshot
$mutate_out"

[ "$miss_status" -ne 0 ] || fail "missing must_include mock runner unexpectedly passed
$miss_out"
printf '%s\n' "$miss_out" | grep -q 'missing must_include' \
  || fail "missing mock runner did not fail must_include
$miss_out"

echo "ok: tier2-harness tier 1"
