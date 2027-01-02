#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VALIDATOR="$ROOT/skills/engineering/create-eval/scripts/validate-eval-spec.py"
SKILL="$ROOT/skills/engineering/create-eval/SKILL.md"
RESERVED="$ROOT/reserved.txt"
FIXTURES="$ROOT/evals/create-eval/fixtures"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$VALIDATOR" ] || fail "missing executable $VALIDATOR"
[ -f "$SKILL" ] || fail "missing $SKILL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/create-eval-eval.XXXXXX")"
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

run_validator() {
  local spec="$1"
  shift
  local before after status out
  before="$(sha256_file "$spec")"
  set +e
  out="$(python3 "$VALIDATOR" "$@" "$spec" 2>"$WORKDIR/validator.err")"
  status=$?
  set -e
  after="$(sha256_file "$spec")"
  [ "$before" = "$after" ] || fail "validate-eval-spec.py mutated $spec"
  printf '%s\n' "$status"
  printf '%s\n' "$out"
}

expect_pass() {
  local spec="$1"
  shift
  local result status
  result="$(run_validator "$spec" "$@")"
  status="$(printf '%s\n' "$result" | sed -n '1p')"
  [ "$status" -eq 0 ] || fail "expected exit 0 for $spec $*
$result
$(cat "$WORKDIR/validator.err")"
}

expect_fail() {
  local spec="$1"
  shift
  local result status
  result="$(run_validator "$spec" "$@")"
  status="$(printf '%s\n' "$result" | sed -n '1p')"
  [ "$status" -ne 0 ] || fail "expected non-zero exit for $spec $*
$result"
}

expect_pass "$FIXTURES/valid.json"
expect_fail "$FIXTURES/blinding-leak.json"
expect_fail "$FIXTURES/prompt-leak.json"
expect_fail "$FIXTURES/underscore-slug.json"
expect_fail "$FIXTURES/low-holdout.json"
expect_fail "$FIXTURES/missing-negative.json"
expect_fail "$FIXTURES/quick-replicates.json"
expect_pass "$FIXTURES/quick-replicates.json" --allow-quick

python3 "$VALIDATOR" "$FIXTURES/underscore-slug.json" >/dev/null 2>"$WORKDIR/underscore.err" || true
grep -q 'workdir_slug contains forbidden word eval' "$WORKDIR/underscore.err" \
  || fail "underscore slug my_eval_repo was not rejected
$(cat "$WORKDIR/underscore.err")"
grep -q 'medieval' "$FIXTURES/valid.json" || fail "valid fixture lost benign word medieval"
grep -q 'latest' "$FIXTURES/valid.json" || fail "valid fixture lost benign word latest"

grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'standalone' "$SKILL" || fail "SKILL.md does not mention standalone"
grep -q 'poteto-mode' "$SKILL" || fail "SKILL.md does not mention poteto-mode"
grep -q 'no-prose' "$SKILL" || fail "SKILL.md does not mention no-prose"
grep -q 'validate-eval-spec.py' "$SKILL" || fail "SKILL.md does not mention validate-eval-spec.py"
grep -q 'no v2-against-v1' "$SKILL" && fail "SKILL.md still says there is no version arm"
grep -q -- '--baseline-ref' "$SKILL" || fail "SKILL.md does not mention --baseline-ref"
grep -q 'no measurable difference' "$SKILL" || fail "SKILL.md does not mention no measurable difference"
grep -q "can't detect a difference" "$SKILL" || fail "SKILL.md does not say full-mark cases can't detect a difference"
grep -q 'cross-vendor' "$SKILL" && fail "SKILL.md still claims the judge is cross-vendor"
grep -q 'k=2' "$SKILL" || fail "SKILL.md does not say the default run is k=2"
grep -q 'promote_rule' "$SKILL" || fail "SKILL.md does not require a machine-readable promote_rule"
grep -q 'Do not tune on holdout cases' "$SKILL" || fail "SKILL.md does not forbid tuning on holdout cases"
grep -q 'should not trigger the skill' "$SKILL" || fail "SKILL.md does not define a negative control"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'create-eval' "$RESERVED" && fail "create-eval is listed in reserved.txt"
skill_name=create-eval
case "$skill_name" in
  principle-*) fail "create-eval matches principle-*" ;;
esac

echo "ok: create-eval tier 1"
