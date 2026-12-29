#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $1" >&2
  exit 1
}

command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

realpath_py() {
  python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$1"
}

is_public_realpath() {
  local real="$1"
  case "$real" in
    "$ROOT/skills/engineering"|"$ROOT/skills/engineering"/*|"$ROOT/skills/misc"|"$ROOT/skills/misc"/*) return 0 ;;
  esac
  return 1
}

strip_ansi() {
  sed -E 's/\x1B\[[0-9;?]*[A-Za-z]//g; s/\x1B\][^\x07]*\x07//g'
}

listed_names() {
  strip_ansi | awk '
    /^[[:space:]]*│[[:space:]]+[a-z0-9][a-z0-9-]*[[:space:]]*$/ {
      gsub(/^[[:space:]]*│[[:space:]]+/, "")
      gsub(/[[:space:]]+$/, "")
      print
    }
  '
}

sorted_names() {
  printf '%s\n' "$1" | awk 'NF' | sort -u
}

bucket_skill_names() {
  local bucket="$1"
  local skill_md
  for skill_md in "$ROOT"/skills/"$bucket"/*/SKILL.md; do
    [ -f "$skill_md" ] || continue
    basename "$(dirname "$skill_md")"
  done
}

expected_public_names() {
  {
    bucket_skill_names engineering
    bucket_skill_names misc
  } | sort -u
}

expected_personal_names() {
  bucket_skill_names personal | sort -u
}

expected_internal_names() {
  local skill_md entry real
  {
    if [ -d "$ROOT/.agents/skills" ]; then
      for entry in "$ROOT/.agents/skills"/*; do
        [ -e "$entry" ] || [ -L "$entry" ] || continue
        if [ -L "$entry" ]; then
          real="$(realpath_py "$entry")"
          if is_public_realpath "$real"; then
            continue
          fi
        fi
        [ -f "$entry/SKILL.md" ] || continue
        basename "$entry"
      done
    fi
    bucket_skill_names experimental
    bucket_skill_names personal
  } | sort -u
}

EXPECTED_PUBLIC="$(expected_public_names)"
[ -n "$EXPECTED_PUBLIC" ] || fail "no public skills found under skills/engineering or skills/misc"
EXPECTED_PERSONAL="$(expected_personal_names)"
EXPECTED_INTERNAL="$(expected_internal_names)"
EXPECTED_ALL="$(printf '%s\n%s\n' "$EXPECTED_PUBLIC" "$EXPECTED_INTERNAL" | awk 'NF' | sort -u)"

PUBLIC_LIST="$(npx --yes skills add . --list --no-telemetry 2>&1)" || fail "npx skills add . --list --no-telemetry failed"
PUBLIC_NAMES="$(sorted_names "$(printf '%s\n' "$PUBLIC_LIST" | listed_names)")"
[ "$PUBLIC_NAMES" = "$EXPECTED_PUBLIC" ] || fail "public --list expected:
$EXPECTED_PUBLIC
got:
${PUBLIC_NAMES:-<none>}"

if [ -n "$EXPECTED_PERSONAL" ]; then
  while IFS= read -r name; do
    [ -n "$name" ] || continue
    if printf '%s\n' "$PUBLIC_NAMES" | grep -qx -- "$name"; then
      fail "personal skill '$name' leaked into public --list"
    fi
  done <<EOF
$EXPECTED_PERSONAL
EOF
fi

INTERNAL_LIST="$(INSTALL_INTERNAL_SKILLS=1 npx --yes skills add . --list --no-telemetry 2>&1)" || fail "INSTALL_INTERNAL_SKILLS=1 --list failed"
INTERNAL_NAMES="$(sorted_names "$(printf '%s\n' "$INTERNAL_LIST" | listed_names)")"
[ "$INTERNAL_NAMES" = "$EXPECTED_ALL" ] || fail "internal --list expected:
$EXPECTED_ALL
got:
${INTERNAL_NAMES:-<none>}"

TMP="$(mktemp -d "${TMPDIR:-/tmp}/skills-smoke.XXXXXX")"
cleanup() {
  rm -rf "$TMP"
}
trap cleanup EXIT

(
  cd "$TMP"
  npx --yes skills add "$ROOT" -y --no-telemetry --agent cursor </dev/null
) || fail "temp-directory npx skills add failed"

[ -d "$TMP/.agents/skills" ] || fail "install did not create .agents/skills"

INSTALLED="$(find "$TMP/.agents/skills" -mindepth 1 -maxdepth 1 -exec basename {} \; | sort -u)"
[ "$INSTALLED" = "$EXPECTED_PUBLIC" ] || fail "bare -y install expected:
$EXPECTED_PUBLIC
got:
${INSTALLED:-<none>}"

while IFS= read -r name; do
  [ -n "$name" ] || continue
  [ -f "$TMP/.agents/skills/$name/SKILL.md" ] || fail "installed $name is missing SKILL.md"
done <<EOF
$EXPECTED_PUBLIC
EOF

[ -f "$TMP/.agents/skills/pr/SKILL.md" ] || fail "bare install did not place pr SKILL.md"
[ -f "$TMP/.agents/skills/shift-left/SKILL.md" ] || fail "bare install did not place shift-left SKILL.md"
[ -x "$TMP/.agents/skills/shift-left/scripts/scan-shift-left.sh" ] \
  || fail "bare install did not place executable shift-left scan script"
[ -f "$TMP/.agents/skills/create-eval/SKILL.md" ] || fail "bare install did not place create-eval SKILL.md"
[ -x "$TMP/.agents/skills/create-eval/scripts/validate-eval-spec.py" ] \
  || fail "bare install did not place executable create-eval validator"
[ -f "$TMP/.agents/skills/project-goals/SKILL.md" ] || fail "bare install did not place project-goals SKILL.md"
[ -x "$TMP/.agents/skills/project-goals/scripts/check-goals.py" ] \
  || fail "bare install did not place executable project-goals checker"
[ -f "$TMP/.agents/skills/design-principles/SKILL.md" ] || fail "bare install did not place design-principles SKILL.md"
[ -x "$TMP/.agents/skills/design-principles/scripts/check-principles.py" ] \
  || fail "bare install did not place executable design-principles checker"
[ -f "$TMP/.agents/skills/empirical-research/SKILL.md" ] || fail "bare install did not place empirical-research SKILL.md"
[ -x "$TMP/.agents/skills/empirical-research/scripts/check-note.py" ] \
  || fail "bare install did not place executable empirical-research checker"
[ -f "$TMP/.agents/skills/independent-review/SKILL.md" ] || fail "bare install did not place independent-review SKILL.md"
[ -f "$TMP/.agents/skills/rank-backlog/SKILL.md" ] || fail "bare install did not place rank-backlog SKILL.md"
[ -f "$TMP/.agents/skills/ask-drew/SKILL.md" ] || fail "bare install did not place ask-drew SKILL.md"
[ -f "$TMP/.agents/skills/ask-drew/references/catalog.md" ] \
  || fail "bare install did not place ask-drew catalog.md"
[ -f "$TMP/.agents/skills/ask-drew/references/facts.md" ] \
  || fail "bare install did not place ask-drew facts.md"
[ ! -e "$TMP/.agents/skills/repo-doctor" ] || fail "bare install leaked repo-doctor"
[ ! -e "$TMP/.agents/skills/setup-repo" ] || fail "bare install leaked setup-repo"

if [ -n "$EXPECTED_PERSONAL" ]; then
  PERSONAL_TMP="$(mktemp -d "${TMPDIR:-/tmp}/skills-smoke-personal.XXXXXX")"
  PERSONAL_HOME="$(mktemp -d "${TMPDIR:-/tmp}/skills-smoke-home.XXXXXX")"
  cleanup_personal() {
    rm -rf "$TMP" "$PERSONAL_TMP" "$PERSONAL_HOME"
  }
  trap cleanup_personal EXIT
  while IFS= read -r name; do
    [ -n "$name" ] || continue
    (
      cd "$PERSONAL_TMP"
      HOME="$PERSONAL_HOME" npx --yes skills add "$ROOT" --skill "$name" -g -y --no-telemetry --agent cursor </dev/null
    ) || fail "global --skill install of personal skill '$name' failed"
    [ -f "$PERSONAL_HOME/.agents/skills/$name/SKILL.md" ] \
      || fail "global install did not place $name under the temp HOME"
    if [ "$name" = "repo-doctor" ]; then
      [ -x "$PERSONAL_HOME/.agents/skills/repo-doctor/scripts/audit-repo.sh" ] \
        || fail "global install did not place executable repo-doctor audit script under the temp HOME"
    fi
    if [ "$name" = "setup-repo" ]; then
      [ -x "$PERSONAL_HOME/.agents/skills/setup-repo/scripts/plan-setup.sh" ] \
        || fail "global install did not place executable setup-repo plan script under the temp HOME"
    fi
  done <<EOF
$EXPECTED_PERSONAL
EOF
fi

echo "ok: smoke install passed"
