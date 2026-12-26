#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $1" >&2
  exit 1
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

PUBLIC_LIST="$(npx --yes skills add . --list --no-telemetry 2>&1)" || fail "npx skills add . --list --no-telemetry failed"
PUBLIC_NAMES="$(printf '%s\n' "$PUBLIC_LIST" | listed_names | sort -u)"
[ "$PUBLIC_NAMES" = "pr" ] || fail "public --list expected only pr, got: ${PUBLIC_NAMES:-<none>}"

INTERNAL_LIST="$(INSTALL_INTERNAL_SKILLS=1 npx --yes skills add . --list --no-telemetry 2>&1)" || fail "INSTALL_INTERNAL_SKILLS=1 --list failed"
INTERNAL_NAMES="$(printf '%s\n' "$INTERNAL_LIST" | listed_names | sort -u)"
printf '%s\n' "$INTERNAL_NAMES" | grep -qx pr || fail "internal --list missing pr"
printf '%s\n' "$INTERNAL_NAMES" | grep -qx new-skill || fail "internal --list missing new-skill"
printf '%s\n' "$INTERNAL_NAMES" | grep -qx verify || fail "internal --list missing verify"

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

INSTALLED="$(find "$TMP/.agents/skills" -mindepth 1 -maxdepth 1 -printf '%f\n' | sort)"
[ "$INSTALLED" = "pr" ] || fail "bare -y install expected only pr, got: ${INSTALLED:-<none>}"

for leaked in new-skill verify hello; do
  if [ -e "$TMP/.agents/skills/$leaked" ]; then
    fail "internal skill leaked into install: $leaked"
  fi
done

if [ -d "$ROOT/skills/experimental" ]; then
  while IFS= read -r skill_md; do
    [ -n "$skill_md" ] || continue
    name="$(basename "$(dirname "$skill_md")")"
    if [ -e "$TMP/.agents/skills/$name" ]; then
      fail "experimental skill leaked into install: $name"
    fi
  done < <(find "$ROOT/skills/experimental" -mindepth 2 -maxdepth 2 -name SKILL.md)
fi

[ -f "$TMP/.agents/skills/pr/SKILL.md" ] || fail "installed pr is missing SKILL.md"

echo "ok: smoke install passed"
