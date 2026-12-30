#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

fail() {
  echo "error: $1" >&2
  exit 1
}

copy_repo() {
  local dest="$1"
  mkdir -p "$dest"
  tar -C "$ROOT" --exclude .git --exclude .scratch --exclude node_modules -cf - . | tar -C "$dest" -xf -
}

expect_check_fails() {
  local repo="$1" needle="$2" out status=0
  set +e
  out="$(CHECK_SKILLS_NESTED=1 "$repo/scripts/check-skills.sh" 2>&1)"
  status=$?
  set -e
  [ "$status" -ne 0 ] || fail "check-skills accepted a planted break: $needle"
  printf '%s\n' "$out" | grep -q "$needle" || fail "check-skills failed without naming $needle"
}

grep -q 'cap is 32' "$ROOT/scripts/check-skills.sh" \
  || fail "check-skills.sh no longer enforces the AGENTS.md line cap"
grep -q 'collides with a reserved' "$ROOT/scripts/check-skills.sh" \
  || fail "check-skills.sh no longer rejects reserved skill names"
grep -q "public skill '\$fm_name' not mentioned in README.md" "$ROOT/scripts/check-skills.sh" \
  || fail "check-skills.sh no longer requires public skills in README.md"

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/check-skills-behavior.XXXXXX")"
cleanup() {
  rm -rf "$WORKDIR"
}
trap cleanup EXIT

cap_repo="$WORKDIR/cap"
copy_repo "$cap_repo"
printf '\n# pad\n# pad\n# pad\n# pad\n' >> "$cap_repo/AGENTS.md"
expect_check_fails "$cap_repo" "cap is 32"

reserved_repo="$WORKDIR/reserved"
copy_repo "$reserved_repo"
mkdir -p "$reserved_repo/skills/personal/poteto-mode"
cat > "$reserved_repo/skills/personal/poteto-mode/SKILL.md" <<'SKILL'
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
expect_check_fails "$reserved_repo" "poteto-mode"

readme_repo="$WORKDIR/readme"
copy_repo "$readme_repo"
python3 - "$readme_repo/README.md" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
text = path.read_text()
path.write_text(text.replace("planted-bugs", "planted-bugz"), encoding="utf-8")
PY
expect_check_fails "$readme_repo" "README.md"

echo "ok: check-skills behavior tests"
