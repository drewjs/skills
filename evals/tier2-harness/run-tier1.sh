#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
AB_MOCK="$ROOT/evals/tier2-harness/mock-ab.sh"
MUTATE_MOCK="$ROOT/evals/tier2-harness/mock-mutate.sh"
JUDGE_MOCK="$ROOT/evals/tier2-harness/mock-judge.sh"
LOG_MOCK="$ROOT/evals/tier2-harness/mock-log.sh"
PATH_MOCK="$ROOT/evals/tier2-harness/mock-repo-path.sh"
UNIT="$ROOT/evals/tier2-harness/test-harness.py"
VALIDATOR="$ROOT/skills/engineering/create-eval/scripts/validate-eval-spec.py"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$ROOT/scripts/run-tier2.py" ] || fail "missing executable scripts/run-tier2.py"
[ -x "$AB_MOCK" ] || fail "missing executable $AB_MOCK"
[ -x "$MUTATE_MOCK" ] || fail "missing executable $MUTATE_MOCK"
[ -x "$JUDGE_MOCK" ] || fail "missing executable $JUDGE_MOCK"
[ -x "$LOG_MOCK" ] || fail "missing executable $LOG_MOCK"
[ -x "$PATH_MOCK" ] || fail "missing executable $PATH_MOCK"
[ -x "$ROOT/evals/tier2-harness/mock-preview.sh" ] || fail "missing executable mock-preview.sh"
[ -x "$ROOT/evals/tier2-harness/mock-max-turns.sh" ] || fail "missing executable mock-max-turns.sh"
[ -x "$ROOT/scripts/preview_check.py" ] || fail "missing executable scripts/preview_check.py"
[ -f "$ROOT/scripts/preview_check.mjs" ] || fail "missing scripts/preview_check.mjs"
[ -f "$ROOT/scripts/chrome_cdp.mjs" ] || fail "missing scripts/chrome_cdp.mjs"
[ -x "$ROOT/evals/tier2-harness/mock-tokens.sh" ] || fail "missing executable mock-tokens.sh"
[ -x "$ROOT/evals/tier2-harness/mock-unmetered.sh" ] || fail "missing executable mock-unmetered.sh"
[ -x "$ROOT/evals/tier2-harness/mock-tool-burst.sh" ] || fail "missing executable mock-tool-burst.sh"
[ -x "$ROOT/evals/tier2-harness/mock-exit-unmetered.sh" ] || fail "missing executable mock-exit-unmetered.sh"
[ -x "$ROOT/evals/tier2-harness/mock-ui-cleanup.sh" ] || fail "missing executable mock-ui-cleanup.sh"
[ -x "$UNIT" ] || fail "missing executable $UNIT"
[ -x "$VALIDATOR" ] || fail "missing executable $VALIDATOR"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/tier2-harness.XXXXXX")"
cleanup() {
  rm -rf "$WORKDIR"
}
trap cleanup EXIT

python3 "$UNIT" || fail "tier 2 harness unit tests failed"

python3 "$ROOT/scripts/run-tier2.py" --validate \
  || fail "tier 2 spec validation failed"

for spec in "$ROOT"/evals/*/evals.json; do
  [ -f "$spec" ] || continue
  python3 "$VALIDATOR" "$spec" >/dev/null \
    || fail "validate-eval-spec.py rejected $spec"
done

if find "$ROOT/evals" -name tier2.json | grep -q .; then
  fail "superseded evals/*/tier2.json is still present"
fi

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
grep -Eq 'grok -p|agent -p|cursor-agent -p' <<<"$dry_out" \
  || fail "dry-run stdout missing default headless command form
$dry_out"
grep -q -- '--no-auto-update' <<<"$dry_out" \
  || fail "dry-run stdout missing --no-auto-update
$dry_out"
grep -q -- '--no-wait-for-background' <<<"$dry_out" \
  || fail "dry-run stdout missing --no-wait-for-background
$dry_out"
grep -q 'replicates: 2' <<<"$dry_out" \
  || fail "dry-run default is not k=2
$dry_out"
grep -q 'token cap per arm:' <<<"$dry_out" \
  || fail "dry-run missing per-arm token cap
$dry_out"
grep -q 'projected token budget:' <<<"$dry_out" \
  || fail "dry-run missing projected token budget
$dry_out"
grep -q 'arm: with_skill' <<<"$dry_out" \
  || fail "dry-run missing with_skill arm
$dry_out"
grep -q 'arm: without_skill' <<<"$dry_out" \
  || fail "dry-run missing without_skill arm
$dry_out"
grep -q 'cwd: .*/blank-app\.[^/]*/blank-app' <<<"$dry_out" \
  || fail "dry-run workdir is not derived from workdir_slug blank-app
$dry_out"
if grep -E 'cwd: .*(eval|test|judge|experiment|rubric|score|compare|benchmark|candidate|arena)' <<<"$dry_out"; then
  fail "dry-run workdir path leaked a forbidden word
$dry_out"
fi

set +e
quick_out="$(
  python3 "$ROOT/scripts/run-tier2.py" --skill setup-repo --replicates 2 \
    --runner-cmd "$AB_MOCK" --judge-cmd "$JUDGE_MOCK" 2>&1
)"
quick_status=$?
set -e
[ "$quick_status" -eq 0 ] || fail "k=2 mock A/B run should exit 0
$quick_out"
printf '%s\n' "$quick_out" | grep -q 'ok: tier 2 evals passed' \
  || fail "k=2 mock A/B run missing success line
$quick_out"
printf '%s\n' "$quick_out" | grep -q 'verdict: PROMOTE' \
  || fail "k=2 mock A/B run missing PROMOTE verdict
$quick_out"
quick_results="$(printf '%s\n' "$quick_out" | awk '/^results: / { path=$2 } END { print path }')"
[ -f "$quick_results/setup-repo/benchmark.json" ] || fail "quick run missing benchmark.json"
[ -f "$quick_results/setup-repo/grading.json" ] || fail "quick run missing grading.json"

python3 - "$quick_results/setup-repo/benchmark.json" "$quick_results/setup-repo/grading.json" <<'PY' \
  || fail "quick benchmark.json or grading.json failed checks"
import json
import sys

benchmark = json.load(open(sys.argv[1], encoding="utf-8"))
grading = json.load(open(sys.argv[2], encoding="utf-8"))
assert benchmark["replicates"] == 2, benchmark["replicates"]
assert benchmark["quick"] is False
assert benchmark["verdict"] == "PROMOTE", benchmark["verdict"]
assert "pass_rate_mean" in benchmark["arms"]["with_skill"]
assert "tokens" in benchmark
assert "pass_rate_mean" in benchmark["arms"]["with_skill"]
assert "pass_rate_stddev" in benchmark["arms"]["with_skill"]
assert "pass_rate_mean" in benchmark["arms"]["without_skill"]
assert benchmark["delta"] == (
    benchmark["arms"]["with_skill"]["pass_rate_mean"]
    - benchmark["arms"]["without_skill"]["pass_rate_mean"]
)
assert "train" in benchmark["splits"] and "holdout" in benchmark["splits"]
assert "delta" in benchmark["splits"]["holdout"]
assert "negative_control" in benchmark
assert "false_positive" in benchmark["negative_control"]
assert "duration_s" in benchmark
assert "promote_prune_passed" in benchmark
assert benchmark["judge"], "expected judge outcomes"
assert "seed" in benchmark["judge"][0], benchmark["judge"][0]
sides = [item["with_on"] for item in benchmark["judge"][0]["passes"]]
assert set(sides) == {"left", "right"}, sides
assert all("order" not in item for item in benchmark["judge"][0]["passes"])
arms = {row["arm"] for row in grading["cases"]}
assert arms == {"with_skill", "without_skill"}, arms
for row in grading["cases"]:
    assert row["expectations"], row
    for item in row["expectations"]:
        assert set(item) >= {"text", "passed", "evidence"}, item
    assert "audit" in row
    if row["arm"] == "with_skill":
        assert row["audit"]["skill_opened"] is True, row["audit"]
    assert row["audit"]["sibling_read"] is False
    assert row["audit"]["forbidden_leak"] is False
    assert "transcript" in row
    assert row["runner_exit"] == 0
print("ok: quick artifacts")
PY

set +e
full_out="$(
  python3 "$ROOT/scripts/run-tier2.py" --skill setup-repo --full \
    --runner-cmd "$AB_MOCK" 2>&1
)"
full_status=$?
set -e
[ "$full_status" -eq 0 ] || fail "k=3 mock A/B run should exit 0
$full_out"
full_results="$(printf '%s\n' "$full_out" | awk '/^results: / { path=$2 } END { print path }')"
python3 - "$full_results/setup-repo/benchmark.json" "$full_results/setup-repo/grading.json" <<'PY' \
  || fail "k=3 benchmark.json failed checks"
import json
import sys

benchmark = json.load(open(sys.argv[1], encoding="utf-8"))
grading = json.load(open(sys.argv[2], encoding="utf-8"))
assert benchmark["replicates"] == 3, benchmark["replicates"]
assert benchmark["quick"] is False
assert len(benchmark["arms"]["with_skill"]["replicate_rates"]) == 3
assert benchmark["judge"] == []
replicates = {row["replicate"] for row in grading["cases"]}
assert replicates == {1, 2, 3}, replicates
print("ok: k=3 artifacts")
PY

set +e
mutate_out="$(
  python3 "$ROOT/scripts/run-tier2.py" --skill setup-repo --quick \
    --runner-cmd "$MUTATE_MOCK" 2>&1
)"
mutate_status=$?
set -e
[ "$mutate_status" -ne 0 ] || fail "mutating mock should fail the overall verdict
$mutate_out"
printf '%s\n' "$mutate_out" | grep -q 'ok: tier 2 evals passed' \
  && fail "mutating mock printed the success line
$mutate_out"
mutate_results="$(printf '%s\n' "$mutate_out" | awk '/^results: / { path=$2 } END { print path }')"
python3 - "$mutate_results/setup-repo/grading.json" <<'PY' \
  || fail "mutating mock did not fail workdir unchanged"
import json
import sys

grading = json.load(open(sys.argv[1], encoding="utf-8"))
failed = False
for row in grading["cases"]:
    for item in row["expectations"]:
        if item["text"] == "workdir unchanged" and not item["passed"]:
            failed = True
assert failed, "expected a workdir unchanged failure"
print("ok: mutate grading")
PY

BAD_EVALS="$WORKDIR/evals"
mkdir -p "$BAD_EVALS/setup-repo"
python3 - "$ROOT/evals/create-eval/fixtures/underscore-slug.json" "$BAD_EVALS/setup-repo/evals.json" <<'PY'
import json
import sys
from pathlib import Path

raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
raw["skill_name"] = "setup-repo"
Path(sys.argv[2]).write_text(json.dumps(raw), encoding="utf-8")
PY
INVOKE_LOG="$WORKDIR/invoked.log"
: > "$INVOKE_LOG"
set +e
bad_out="$(
  EVAL_INVOKE_LOG="$INVOKE_LOG" python3 "$ROOT/scripts/run-tier2.py" \
    --skill setup-repo --evals-dir "$BAD_EVALS" --runner-cmd "$LOG_MOCK" 2>&1
)"
bad_status=$?
set -e
[ "$bad_status" -ne 0 ] || fail "invalid spec should abort
$bad_out"
[ ! -s "$INVOKE_LOG" ] || fail "invalid spec invoked the runner
$bad_out
$(cat "$INVOKE_LOG")"
printf '%s\n' "$bad_out" | grep -q 'failed validation' \
  || fail "invalid spec abort missing validation error
$bad_out"

set +e
max_out="$(
  python3 "$ROOT/scripts/run-tier2.py" --skill setup-repo --quick --max-runs 1 \
    --runner-cmd "$ROOT/evals/tier2-harness/mock-fail.sh" 2>&1
)"
max_status=$?
set -e
[ "$max_status" -eq 2 ] || fail "max-runs stop should exit 2, got $max_status
$max_out"
printf '%s\n' "$max_out" | grep -q 'promote_prune_passed: false' \
  || fail "max-runs stop missing false verdict
$max_out"
printf '%s\n' "$max_out" | grep -q 'ok: tier 2 evals stopped at max-runs' \
  && fail "max-runs stop printed ok
$max_out"

echo "ok: tier2-harness tier 1"
