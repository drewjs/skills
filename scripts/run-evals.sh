#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $1" >&2
  exit 1
}

usage() {
  echo "usage: scripts/run-evals.sh [--tier 1|2] [--skill <name>] [--all] [--round <name>] [--dry-run] [--quick] [--full] [--replicates <n>] [--runs-per-arm <n>] [--timeout <s>] [--max-runs <n>] [--token-cap <n>] [--max-total-tokens <n>] [--total-budget <n>] [--judge-cmd <cmd>] [--runner-cmd <cmd>] [--baseline-ref <ref>] [--ablate <text>] [--change <kind>] [--case <id>] [--regrade <dir>] [--arm with_skill|without_skill]" >&2
  exit 1
}

. "$ROOT/scripts/reserved-gate.sh"

tier=1
skill=""
all=0
round=""
dry_run=0
quick=0
full=0
replicates=""
runs_per_arm=""
timeout=""
max_runs=""
token_cap=""
max_total_tokens=""
total_budget=""
judge_cmd=""
runner_cmd=""
baseline_ref=""
ablate=""
change=""
regrade=""
arm=""
cases=()

while [ $# -gt 0 ]; do
  case "$1" in
    --tier)
      [ $# -ge 2 ] || usage
      tier="$2"
      shift 2
      ;;
    --skill)
      [ $# -ge 2 ] || usage
      skill="$2"
      shift 2
      ;;
    --all)
      all=1
      shift
      ;;
    --round)
      [ $# -ge 2 ] || usage
      round="$2"
      shift 2
      ;;
    --dry-run)
      dry_run=1
      shift
      ;;
    --quick)
      quick=1
      shift
      ;;
    --full)
      full=1
      shift
      ;;
    --replicates)
      [ $# -ge 2 ] || usage
      replicates="$2"
      shift 2
      ;;
    --runs-per-arm)
      [ $# -ge 2 ] || usage
      runs_per_arm="$2"
      shift 2
      ;;
    --timeout)
      [ $# -ge 2 ] || usage
      timeout="$2"
      shift 2
      ;;
    --max-runs)
      [ $# -ge 2 ] || usage
      max_runs="$2"
      shift 2
      ;;
    --token-cap)
      [ $# -ge 2 ] || usage
      token_cap="$2"
      shift 2
      ;;
    --max-total-tokens)
      [ $# -ge 2 ] || usage
      max_total_tokens="$2"
      shift 2
      ;;
    --total-budget)
      [ $# -ge 2 ] || usage
      total_budget="$2"
      shift 2
      ;;
    --judge-cmd)
      [ $# -ge 2 ] || usage
      judge_cmd="$2"
      shift 2
      ;;
    --runner-cmd)
      [ $# -ge 2 ] || usage
      runner_cmd="$2"
      shift 2
      ;;
    --baseline-ref)
      [ $# -ge 2 ] || usage
      baseline_ref="$2"
      shift 2
      ;;
    --ablate)
      [ $# -ge 2 ] || usage
      ablate="$2"
      shift 2
      ;;
    --change)
      [ $# -ge 2 ] || usage
      change="$2"
      shift 2
      ;;
    --case)
      [ $# -ge 2 ] || usage
      cases+=("$2")
      shift 2
      ;;
    --regrade)
      [ $# -ge 2 ] || usage
      regrade="$2"
      shift 2
      ;;
    --arm)
      [ $# -ge 2 ] || usage
      arm="$2"
      shift 2
      ;;
    -h|--help)
      usage
      ;;
    *)
      usage
      ;;
  esac
done

case "$tier" in
  1|2) ;;
  *) usage ;;
esac

run_tier1_baseline() {
  [ -f "$ROOT/AGENTS.md" ] || fail "missing AGENTS.md"
  [ -f "$ROOT/PRINCIPLES.md" ] || fail "missing PRINCIPLES.md"
  [ -d "$ROOT/skills/personal" ] || fail "missing skills/personal"
  [ -f "$(reserved_file)" ] || fail "missing $(reserved_file)"
  validate_reserved_file || fail "$(reserved_file) is invalid"
  reserved_source_for_name "poteto-mode" >/dev/null || fail "reserved.txt missing poteto-mode"

  agents_lines="$(wc -l < "$ROOT/AGENTS.md" | tr -d ' ')"
  [ "$agents_lines" -le 32 ] || fail "AGENTS.md has $agents_lines lines; cap is 32"

  reserved_status=0
  is_reserved_name "poteto-mode" || reserved_status=$?
  [ "$reserved_status" -eq 0 ] || fail "reserved gate did not reserve poteto-mode"

  reserved_status=0
  is_reserved_name "principle-prove-it-works" || reserved_status=$?
  [ "$reserved_status" -eq 0 ] || fail "reserved gate did not reserve principle-* names"

  reserved_status=0
  is_reserved_name "pr" || reserved_status=$?
  [ "$reserved_status" -ne 0 ] || fail "reserved gate reserved public skill pr"

  local skill_md name
  while IFS= read -r skill_md; do
    [ -n "$skill_md" ] || continue
    name="$(basename "$(dirname "$skill_md")")"
    reserved_status=0
    reserved_source="$(reserved_source_for_name "$name")" || reserved_status=$?
    [ "$reserved_status" -ne 0 ] || fail "skill name '$name' collides with a reserved $reserved_source name"
  done < <(find "$ROOT/skills" -name SKILL.md)

  echo "ok: tier 1 baseline"
  [ -x "$ROOT/scripts/check-eval-references.py" ] || fail "missing executable scripts/check-eval-references.py"
  python3 "$ROOT/scripts/check-eval-references.py" \
    || fail "eval reference answers failed"
}

run_tier1() {
  run_tier1_baseline
  local script
  local found=0
  for script in "$ROOT"/evals/*/run-tier1.sh; do
    [ -f "$script" ] || continue
    found=1
    [ -x "$script" ] || fail "$script is not executable"
    "$script"
  done
  if [ "$found" -eq 0 ]; then
    echo "ok: no per-skill tier 1 evals yet"
  fi
  echo "ok: tier 1 evals passed"
}

run_tier2() {
  command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"
  [ -x "$ROOT/scripts/run-tier2.py" ] || fail "missing executable scripts/run-tier2.py"
  if [ -n "$skill" ] && [ "$all" -eq 1 ]; then
    usage
  fi
  if [ -n "$round" ] && { [ -n "$skill" ] || [ "$all" -eq 1 ]; }; then
    usage
  fi
  if [ -z "$skill" ] && [ "$all" -eq 0 ] && [ -z "$regrade" ] && [ -z "$round" ]; then
    usage
  fi
  local args=()
  if [ "$all" -eq 1 ]; then
    args+=(--all)
  elif [ -n "$skill" ]; then
    args+=(--skill "$skill")
  elif [ -n "$round" ]; then
    args+=(--round "$round")
  fi
  if [ "$dry_run" -eq 1 ]; then
    args+=(--dry-run)
  fi
  if [ "$quick" -eq 1 ]; then
    args+=(--quick)
  fi
  if [ "$full" -eq 1 ]; then
    args+=(--full)
  fi
  if [ -n "$replicates" ]; then
    args+=(--replicates "$replicates")
  fi
  if [ -n "$runs_per_arm" ]; then
    args+=(--runs-per-arm "$runs_per_arm")
  fi
  if [ -n "$timeout" ]; then
    args+=(--timeout "$timeout")
  fi
  if [ -n "$max_runs" ]; then
    args+=(--max-runs "$max_runs")
  fi
  if [ -n "$token_cap" ]; then
    args+=(--token-cap "$token_cap")
  fi
  if [ -n "$max_total_tokens" ]; then
    args+=(--max-total-tokens "$max_total_tokens")
  fi
  if [ -n "$total_budget" ]; then
    args+=(--total-budget "$total_budget")
  fi
  if [ -n "$judge_cmd" ]; then
    args+=(--judge-cmd "$judge_cmd")
  fi
  if [ -n "$runner_cmd" ]; then
    args+=(--runner-cmd "$runner_cmd")
  fi
  if [ -n "$baseline_ref" ]; then
    args+=(--baseline-ref "$baseline_ref")
  fi
  if [ -n "$ablate" ]; then
    args+=(--ablate "$ablate")
  fi
  if [ -n "$change" ]; then
    args+=(--change "$change")
  fi
  local case_id
  for case_id in "${cases[@]}"; do
    args+=(--case "$case_id")
  done
  if [ -n "$regrade" ]; then
    args+=(--regrade "$regrade")
  fi
  if [ -n "$arm" ]; then
    args+=(--arm "$arm")
  fi
  python3 "$ROOT/scripts/run-tier2.py" "${args[@]}"
}

if [ "$tier" = "1" ]; then
  [ -z "$skill" ] || fail "tier 1 does not take --skill"
  [ "$all" -eq 0 ] || fail "tier 1 does not take --all"
  [ -z "$round" ] || fail "tier 1 does not take --round"
  [ "$dry_run" -eq 0 ] || fail "tier 1 does not take --dry-run"
  [ "$quick" -eq 0 ] || fail "tier 1 does not take --quick"
  [ "$full" -eq 0 ] || fail "tier 1 does not take --full"
  [ -z "$replicates" ] || fail "tier 1 does not take --replicates"
  [ -z "$runs_per_arm" ] || fail "tier 1 does not take --runs-per-arm"
  [ -z "$timeout" ] || fail "tier 1 does not take --timeout"
  [ -z "$max_runs" ] || fail "tier 1 does not take --max-runs"
  [ -z "$token_cap" ] || fail "tier 1 does not take --token-cap"
  [ -z "$max_total_tokens" ] || fail "tier 1 does not take --max-total-tokens"
  [ -z "$total_budget" ] || fail "tier 1 does not take --total-budget"
  [ -z "$judge_cmd" ] || fail "tier 1 does not take --judge-cmd"
  [ -z "$runner_cmd" ] || fail "tier 1 does not take --runner-cmd"
  [ -z "$baseline_ref" ] || fail "tier 1 does not take --baseline-ref"
  [ -z "$ablate" ] || fail "tier 1 does not take --ablate"
  [ -z "$change" ] || fail "tier 1 does not take --change"
  [ "${#cases[@]}" -eq 0 ] || fail "tier 1 does not take --case"
  [ -z "$regrade" ] || fail "tier 1 does not take --regrade"
  [ -z "$arm" ] || fail "tier 1 does not take --arm"
  run_tier1
else
  run_tier2
fi
