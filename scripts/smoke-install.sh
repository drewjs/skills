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

expected_public_names() {
  local skill_md
  for skill_md in "$ROOT"/skills/engineering/*/SKILL.md "$ROOT"/skills/misc/*/SKILL.md; do
    [ -f "$skill_md" ] || continue
    basename "$(dirname "$skill_md")"
  done | sort -u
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
    for skill_md in "$ROOT"/skills/experimental/*/SKILL.md; do
      [ -f "$skill_md" ] || continue
      basename "$(dirname "$skill_md")"
    done
  } | sort -u
}

EXPECTED_PUBLIC="$(expected_public_names)"
[ -n "$EXPECTED_PUBLIC" ] || fail "no public skills found under skills/engineering or skills/misc"
EXPECTED_INTERNAL="$(expected_internal_names)"
EXPECTED_ALL="$(printf '%s\n%s\n' "$EXPECTED_PUBLIC" "$EXPECTED_INTERNAL" | awk 'NF' | sort -u)"

PUBLIC_LIST="$(npx --yes skills add . --list --no-telemetry 2>&1)" || fail "npx skills add . --list --no-telemetry failed"
PUBLIC_NAMES="$(sorted_names "$(printf '%s\n' "$PUBLIC_LIST" | listed_names)")"
[ "$PUBLIC_NAMES" = "$EXPECTED_PUBLIC" ] || fail "public --list expected:
$EXPECTED_PUBLIC
got:
${PUBLIC_NAMES:-<none>}"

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
  npx --yes skills add "$ROOT" -y --no-telemetry --agent cursor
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

echo "ok: smoke install passed"
