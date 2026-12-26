#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $1" >&2
  exit 1
}

feature="${1:-}"
[ -n "$feature" ] || fail "usage: drive.sh <check-skills|list-public-skills|install-public-skills>"

run_id="${VERIFY_RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
evidence_dir="$ROOT/.scratch/verify-evidence/$run_id"
mkdir -p "$evidence_dir"
out="$evidence_dir/${feature}.txt"

run_logged() {
  local label="$1"
  shift
  {
    echo "\$ $*"
    set +e
    "$@"
    status=$?
    set -e
    echo "exit: $status"
    return "$status"
  } >"$out" 2>&1
}

case "$feature" in
  check-skills)
    run_logged check-skills "$ROOT/scripts/check-skills.sh"
    grep -q "ok: all skill checks passed" "$out" || fail "check-skills proof missing success line"
    ;;
  list-public-skills)
    {
      echo "\$ npx --yes skills add . --list --no-telemetry"
      set +e
      public_out="$(npx --yes skills add . --list --no-telemetry 2>&1)"
      public_status=$?
      set -e
      printf '%s\n' "$public_out"
      echo "exit: $public_status"
      [ "$public_status" -eq 0 ] || exit "$public_status"
      printf '%s\n' "$public_out" | grep -q "pr" || fail "public list missing pr"
      for leaked in new-skill verify hello; do
        if printf '%s\n' "$public_out" | grep -q "$leaked"; then
          fail "public list leaked $leaked"
        fi
      done

      echo "\$ INSTALL_INTERNAL_SKILLS=1 npx --yes skills add . --list --no-telemetry"
      set +e
      internal_out="$(INSTALL_INTERNAL_SKILLS=1 npx --yes skills add . --list --no-telemetry 2>&1)"
      internal_status=$?
      set -e
      printf '%s\n' "$internal_out"
      echo "exit: $internal_status"
      [ "$internal_status" -eq 0 ] || exit "$internal_status"
      for name in pr new-skill verify; do
        printf '%s\n' "$internal_out" | grep -q "$name" || fail "internal list missing $name"
      done
    } >"$out" 2>&1
    ;;
  install-public-skills)
    run_logged install-public-skills "$ROOT/scripts/smoke-install.sh"
    grep -q "ok: smoke install passed" "$out" || fail "install proof missing success line"
    ;;
  *)
    fail "unknown feature: $feature"
    ;;
esac

echo "evidence: $out"
