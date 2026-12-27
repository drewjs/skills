#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $1" >&2
  exit 1
}

usage() {
  echo "usage: scripts/run-evals.sh [--tier 1|2] [--skill <name>]" >&2
  exit 1
}

. "$ROOT/scripts/pstack-gate.sh"

tier=1
skill=""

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
  [ -f "$(pstack_reserved_file)" ] || fail "missing $(pstack_reserved_file)"
  grep -qx -- "poteto-mode" "$(pstack_reserved_file)" || fail "pstack-reserved.txt missing poteto-mode"

  agents_lines="$(wc -l < "$ROOT/AGENTS.md" | tr -d ' ')"
  [ "$agents_lines" -le 32 ] || fail "AGENTS.md has $agents_lines lines; cap is 32"

  reserved_status=0
  is_pstack_reserved_name "poteto-mode" || reserved_status=$?
  [ "$reserved_status" -eq 0 ] || fail "pstack gate did not reserve poteto-mode"

  reserved_status=0
  is_pstack_reserved_name "principle-prove-it-works" || reserved_status=$?
  [ "$reserved_status" -eq 0 ] || fail "pstack gate did not reserve principle-* names"

  reserved_status=0
  is_pstack_reserved_name "pr" || reserved_status=$?
  [ "$reserved_status" -ne 0 ] || fail "pstack gate reserved public skill pr"

  local skill_md name
  while IFS= read -r skill_md; do
    [ -n "$skill_md" ] || continue
    name="$(basename "$(dirname "$skill_md")")"
    reserved_status=0
    is_pstack_reserved_name "$name" || reserved_status=$?
    [ "$reserved_status" -ne 0 ] || fail "skill name '$name' collides with a reserved pstack name"
  done < <(find "$ROOT/skills" -name SKILL.md)

  echo "ok: tier 1 baseline"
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

grok_bin() {
  if command -v grok >/dev/null 2>&1; then
    command -v grok
    return 0
  fi
  return 1
}

grok_key_configured() {
  [ -n "${GROK_API_KEY:-}" ] || [ -n "${XAI_API_KEY:-}" ]
}

run_tier2() {
  [ -n "$skill" ] || fail "tier 2 requires --skill <name>"
  grok_bin >/dev/null || fail "tier 2 needs the Grok CLI on PATH"
  grok_key_configured || fail "tier 2 needs GROK_API_KEY or XAI_API_KEY"
  local fixture="$ROOT/evals/$skill"
  [ -d "$fixture" ] || fail "missing tier 2 fixtures at evals/$skill"
  echo "tier 2 runner: $(grok_bin) --skill $skill --fixture $fixture"
  echo "ok: tier 2 interface ready for $skill"
}

if [ "$tier" = "1" ]; then
  [ -z "$skill" ] || fail "tier 1 does not take --skill"
  run_tier1
else
  run_tier2
fi
