#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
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

python3 "$ROOT/scripts/run-tier2.py" --validate \
  || fail "tier 2 spec validation failed"

set +e
dry_out="$(
  unset EVAL_RUNNER_CMD
  unset EVAL_RUNNER_BIN
  "$ROOT/scripts/run-evals.sh" --tier 2 --all --dry-run 2>&1
)"
dry_status=$?
set -e
[ "$dry_status" -eq 0 ] || fail "tier 2 dry-run failed
$dry_out"
printf '%s\n' "$dry_out" | grep -Eq 'agent -p|cursor-agent -p' \
  || fail "dry-run stdout missing default headless command form
$dry_out"

set +e
pass_out="$(
  EVAL_RUNNER_CMD="$PASS_MOCK" "$ROOT/scripts/run-evals.sh" --tier 2 --skill repo-doctor 2>&1
)"
pass_status=$?
set -e
[ "$pass_status" -eq 0 ] || fail "passing mock runner should exit 0
$pass_out"
printf '%s\n' "$pass_out" | grep -q 'ok: tier 2 evals passed' \
  || fail "passing mock runner missing success line
$pass_out"

set +e
mutate_out="$(
  EVAL_RUNNER_CMD="$MUTATE_MOCK" "$ROOT/scripts/run-evals.sh" --tier 2 --skill repo-doctor 2>&1
)"
mutate_status=$?
set -e
[ "$mutate_status" -ne 0 ] || fail "mutating mock runner should fail a read_only case
$mutate_out"
printf '%s\n' "$mutate_out" | grep -q 'read_only fixture tree changed' \
  || fail "mutating mock runner did not fail the read_only snapshot check
$mutate_out"

set +e
miss_out="$(
  EVAL_RUNNER_CMD="$MISS_MOCK" "$ROOT/scripts/run-evals.sh" --tier 2 --skill repo-doctor 2>&1
)"
miss_status=$?
set -e
[ "$miss_status" -ne 0 ] || fail "mock runner missing must_include should fail
$miss_out"
printf '%s\n' "$miss_out" | grep -q 'missing ' \
  || fail "missing must_include mock did not report a missing pattern
$miss_out"

echo "ok: tier2-harness tier 1"
