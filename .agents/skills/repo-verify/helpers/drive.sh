#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $1" >&2
  exit 1
}

feature="${1:-}"
[ -n "$feature" ] || fail "usage: drive.sh <check-skills|list-public-skills|install-public-skills|install-personal-skill|agents-line-cap|reserved-collision|personal-track|run-evals-tier1>"

run_id="${VERIFY_RUN_ID:-$(date -u +%Y%m%dT%H%M%SZ)}"
evidence_dir="$ROOT/.scratch/verify-evidence/$run_id"
mkdir -p "$evidence_dir"
out="$evidence_dir/${feature}.txt"

run_logged() {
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

personal_skill_names() {
  local skill_md
  for skill_md in "$ROOT"/skills/personal/*/SKILL.md; do
    [ -f "$skill_md" ] || continue
    basename "$(dirname "$skill_md")"
  done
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
      printf '%s\n' "$public_out" | grep -q "create-eval" || fail "public list missing create-eval"
      printf '%s\n' "$public_out" | grep -q "project-goals" || fail "public list missing project-goals"
      printf '%s\n' "$public_out" | grep -q "design-principles" || fail "public list missing design-principles"
      printf '%s\n' "$public_out" | grep -q "empirical-research" || fail "public list missing empirical-research"
      printf '%s\n' "$public_out" | grep -q "rank-backlog" || fail "public list missing rank-backlog"
      printf '%s\n' "$public_out" | grep -q "planted-bugs" || fail "public list missing planted-bugs"
      printf '%s\n' "$public_out" | grep -q "ask-drew" || fail "public list missing ask-drew"
      printf '%s\n' "$public_out" | grep -q "ui-cleanup" || fail "public list missing ui-cleanup"
      for leaked in new-skill repo-verify hello; do
        if printf '%s\n' "$public_out" | grep -q "$leaked"; then
          fail "public list leaked $leaked"
        fi
      done
      while IFS= read -r leaked; do
        [ -n "$leaked" ] || continue
        if printf '%s\n' "$public_out" | grep -q "$leaked"; then
          fail "public list leaked personal skill $leaked"
        fi
      done <<EOF
$(personal_skill_names)
EOF

      echo "\$ INSTALL_INTERNAL_SKILLS=1 npx --yes skills add . --list --no-telemetry"
      set +e
      internal_out="$(INSTALL_INTERNAL_SKILLS=1 npx --yes skills add . --list --no-telemetry 2>&1)"
      internal_status=$?
      set -e
      printf '%s\n' "$internal_out"
      echo "exit: $internal_status"
      [ "$internal_status" -eq 0 ] || exit "$internal_status"
      for name in pr create-eval project-goals design-principles empirical-research rank-backlog planted-bugs ask-drew ui-cleanup new-skill repo-verify; do
        printf '%s\n' "$internal_out" | grep -q "$name" || fail "internal list missing $name"
      done
      while IFS= read -r name; do
        [ -n "$name" ] || continue
        printf '%s\n' "$internal_out" | grep -q "$name" || fail "internal list missing personal skill $name"
      done <<EOF
$(personal_skill_names)
EOF
    } >"$out" 2>&1
    ;;
  install-public-skills)
    run_logged install-public-skills "$ROOT/scripts/smoke-install.sh"
    grep -q "ok: smoke install passed" "$out" || fail "install proof missing success line"
    ;;
  agents-line-cap)
    {
      echo "\$ wc -l AGENTS.md"
      set +e
      wc_out="$(wc -l "$ROOT/AGENTS.md" 2>&1)"
      wc_status=$?
      set -e
      printf '%s\n' "$wc_out"
      echo "exit: $wc_status"
      [ "$wc_status" -eq 0 ] || exit "$wc_status"
      agents_lines="$(wc -l < "$ROOT/AGENTS.md" | tr -d ' ')"
      echo "lines: $agents_lines"
      [ "$agents_lines" -le 32 ] || fail "AGENTS.md has $agents_lines lines; cap is 32"
      echo "ok: AGENTS.md line cap"
    } >"$out" 2>&1
    ;;
  reserved-collision)
    collide_dir="$ROOT/skills/personal/poteto-mode"
    cleanup_collision() {
      rm -rf "$collide_dir"
    }
    trap cleanup_collision EXIT
    [ ! -e "$collide_dir" ] || fail "skills/personal/poteto-mode already exists"
    {
      mkdir -p "$collide_dir"
      cat > "$collide_dir/SKILL.md" <<'SKILL'
---
name: poteto-mode
description: Temporary colliding skill for the reserved-name gate.
disable-model-invocation: true
metadata:
  internal: true
---

# poteto-mode

Temporary collision probe.
SKILL
      echo "\$ scripts/check-skills.sh"
      set +e
      collide_out="$("$ROOT/scripts/check-skills.sh" 2>&1)"
      status=$?
      set -e
      printf '%s\n' "$collide_out"
      echo "exit: $status"
      [ "$status" -ne 0 ] || fail "check-skills accepted colliding skill name poteto-mode"
      printf '%s\n' "$collide_out" | grep -q "poteto-mode" || fail "collision output missing poteto-mode"
      printf '%s\n' "$collide_out" | grep -q "pstack" || fail "collision output missing reserved source pstack"
      echo "ok: reserved collision rejected"
      cleanup_collision
      trap - EXIT
      [ ! -e "$collide_dir" ] || fail "temporary colliding skill was not removed"
      echo "ok: collision probe cleaned up"
    } >"$out" 2>&1
    ;;
  personal-track)
    {
      echo "\$ ls -la skills/personal"
      ls -la "$ROOT/skills/personal"
      [ -d "$ROOT/skills/personal" ] || fail "missing skills/personal"
      [ -f "$ROOT/skills/personal/setup-repo/SKILL.md" ] || fail "missing skills/personal/setup-repo/SKILL.md"
      [ -f "$ROOT/skills/personal/writing-for-agents/SKILL.md" ] || fail "missing skills/personal/writing-for-agents/SKILL.md"
      echo "\$ npx --yes skills add . --list --no-telemetry"
      set +e
      public_out="$(npx --yes skills add . --list --no-telemetry 2>&1)"
      public_status=$?
      set -e
      printf '%s\n' "$public_out"
      echo "exit: $public_status"
      [ "$public_status" -eq 0 ] || exit "$public_status"
      printf '%s\n' "$public_out" | grep -q "pr" || fail "public list missing pr"
      printf '%s\n' "$public_out" | grep -q "create-eval" || fail "public list missing create-eval"
      printf '%s\n' "$public_out" | grep -q "project-goals" || fail "public list missing project-goals"
      printf '%s\n' "$public_out" | grep -q "design-principles" || fail "public list missing design-principles"
      printf '%s\n' "$public_out" | grep -q "empirical-research" || fail "public list missing empirical-research"
      printf '%s\n' "$public_out" | grep -q "rank-backlog" || fail "public list missing rank-backlog"
      printf '%s\n' "$public_out" | grep -q "planted-bugs" || fail "public list missing planted-bugs"
      printf '%s\n' "$public_out" | grep -q "ask-drew" || fail "public list missing ask-drew"
      printf '%s\n' "$public_out" | grep -q "ui-cleanup" || fail "public list missing ui-cleanup"
      while IFS= read -r leaked; do
        [ -n "$leaked" ] || continue
        if printf '%s\n' "$public_out" | grep -q "$leaked"; then
          fail "public list leaked personal skill $leaked"
        fi
      done <<EOF
$(personal_skill_names)
EOF
      echo "ok: personal track"
    } >"$out" 2>&1
    ;;
  install-personal-skill)
    personal_tmp="$(mktemp -d "${TMPDIR:-/tmp}/skills-verify-personal.XXXXXX")"
    personal_home="$(mktemp -d "${TMPDIR:-/tmp}/skills-verify-home.XXXXXX")"
    cleanup_personal_install() {
      rm -rf "$personal_tmp" "$personal_home"
    }
    trap cleanup_personal_install EXIT
    {
      echo "\$ npx --yes skills add . --list --no-telemetry"
      set +e
      public_out="$(npx --yes skills add . --list --no-telemetry 2>&1)"
      public_status=$?
      set -e
      printf '%s\n' "$public_out"
      echo "exit: $public_status"
      [ "$public_status" -eq 0 ] || exit "$public_status"
      if printf '%s\n' "$public_out" | grep -q "setup-repo"; then
        fail "public list leaked setup-repo"
      fi
      if printf '%s\n' "$public_out" | grep -q "writing-for-agents"; then
        fail "public list leaked writing-for-agents"
      fi

      echo "\$ HOME=$personal_home npx --yes skills add $ROOT --skill setup-repo -g -y --no-telemetry --agent cursor"
      set +e
      setup_out="$(
        cd "$personal_tmp"
        HOME="$personal_home" npx --yes skills add "$ROOT" --skill setup-repo -g -y --no-telemetry --agent cursor 2>&1
      )"
      setup_status=$?
      set -e
      printf '%s\n' "$setup_out"
      echo "exit: $setup_status"
      [ "$setup_status" -eq 0 ] || fail "global --skill install of setup-repo failed"
      echo "\$ ls -la $personal_home/.agents/skills/setup-repo"
      ls -la "$personal_home/.agents/skills/setup-repo"
      echo "\$ ls -la $personal_home/.agents/skills/setup-repo/scripts"
      ls -la "$personal_home/.agents/skills/setup-repo/scripts"
      [ -f "$personal_home/.agents/skills/setup-repo/SKILL.md" ] \
        || fail "global install did not place setup-repo SKILL.md under the temp HOME"
      [ -x "$personal_home/.agents/skills/setup-repo/scripts/plan-setup.sh" ] \
        || fail "global install did not place executable setup-repo plan script under the temp HOME"
      [ -x "$personal_home/.agents/skills/setup-repo/scripts/check-comments.mjs" ] \
        || fail "global install did not place executable setup-repo comment checker under the temp HOME"
      [ -x "$personal_home/.agents/skills/setup-repo/scripts/install-comments.sh" ] \
        || fail "global install did not place executable setup-repo comment installer under the temp HOME"

      writing_tmp="$(mktemp -d "${TMPDIR:-/tmp}/skills-verify-personal.XXXXXX")"
      writing_home="$(mktemp -d "${TMPDIR:-/tmp}/skills-verify-home.XXXXXX")"
      echo "\$ HOME=$writing_home npx --yes skills add $ROOT --skill writing-for-agents -g -y --no-telemetry --agent cursor"
      set +e
      writing_out="$(
        cd "$writing_tmp"
        HOME="$writing_home" npx --yes skills add "$ROOT" --skill writing-for-agents -g -y --no-telemetry --agent cursor 2>&1
      )"
      writing_status=$?
      set -e
      printf '%s\n' "$writing_out"
      echo "exit: $writing_status"
      [ "$writing_status" -eq 0 ] || fail "global --skill install of writing-for-agents failed"
      echo "\$ ls -la $writing_home/.agents/skills/writing-for-agents"
      ls -la "$writing_home/.agents/skills/writing-for-agents"
      [ -f "$writing_home/.agents/skills/writing-for-agents/SKILL.md" ] \
        || fail "global install did not place writing-for-agents SKILL.md under the temp HOME"
      [ -f "$writing_home/.agents/skills/writing-for-agents/SKILL-MECHANICS.md" ] \
        || fail "global install did not place writing-for-agents SKILL-MECHANICS.md under the temp HOME"
      rm -rf "$writing_tmp" "$writing_home"
      echo "ok: install personal skill"
      cleanup_personal_install
      trap - EXIT
    } >"$out" 2>&1
    ;;
  run-evals-tier1)
    run_logged run-evals-tier1 "$ROOT/scripts/run-evals.sh"
    grep -q "ok: setup-repo tier 1" "$out" || fail "tier 1 proof missing setup-repo success line"
    grep -q "ok: create-eval tier 1" "$out" || fail "tier 1 proof missing create-eval success line"
    grep -q "ok: project-goals tier 1" "$out" || fail "tier 1 proof missing project-goals success line"
    grep -q "ok: design-principles tier 1" "$out" || fail "tier 1 proof missing design-principles success line"
    grep -q "ok: empirical-research tier 1" "$out" || fail "tier 1 proof missing empirical-research success line"
    grep -q "ok: rank-backlog tier 1" "$out" || fail "tier 1 proof missing rank-backlog success line"
    grep -q "ok: planted-bugs tier 1" "$out" || fail "tier 1 proof missing planted-bugs success line"
    grep -q "ok: ask-drew tier 1" "$out" || fail "tier 1 proof missing ask-drew success line"
    grep -q "ok: ui-cleanup tier 1" "$out" || fail "tier 1 proof missing ui-cleanup success line"
    grep -q "ok: writing-for-agents tier 1" "$out" || fail "tier 1 proof missing writing-for-agents success line"
    grep -q "ok: tier2-harness tier 1" "$out" || fail "tier 1 proof missing tier2-harness success line"
    grep -q "ok: tier 1 evals passed" "$out" || fail "tier 1 proof missing success line"
    ;;
  *)
    fail "unknown feature: $feature"
    ;;
esac

echo "evidence: $out"
