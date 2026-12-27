#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
AUDIT="$ROOT/skills/personal/repo-doctor/scripts/audit-repo.sh"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$AUDIT" ] || fail "missing executable $AUDIT"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/repo-doctor-eval.XXXXXX")"
cleanup() {
  rm -rf "$WORKDIR"
}
trap cleanup EXIT

snapshot_tree() {
  python3 - "$1" <<'PY'
import hashlib
import os
import stat
import sys

root = sys.argv[1]
digest = hashlib.sha256()
for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
    dirnames.sort()
    for name in sorted(dirnames + filenames):
        path = os.path.join(dirpath, name)
        rel = os.path.relpath(path, root)
        info = os.lstat(path)
        digest.update(rel.encode())
        digest.update(b"\0")
        digest.update(str(info.st_mode).encode())
        digest.update(b"\0")
        if stat.S_ISLNK(info.st_mode):
            digest.update(b"L")
            digest.update(os.readlink(path).encode())
        elif stat.S_ISREG(info.st_mode):
            digest.update(b"F")
            with open(path, "rb") as handle:
                digest.update(handle.read())
        digest.update(b"\0")
print(digest.hexdigest())
PY
}

write_lines() {
  local path="$1"
  local count="$2"
  local prefix="$3"
  local i=1
  : > "$path"
  while [ "$i" -le "$count" ]; do
    printf '%s %s\n' "$prefix" "$i" >> "$path"
    i=$((i + 1))
  done
}

HEALTHY="$WORKDIR/healthy"
mkdir -p \
  "$HEALTHY/.github/workflows" \
  "$HEALTHY/.agents/skills/pr" \
  "$HEALTHY/.agents/skills/verify" \
  "$HEALTHY/docs"
cat > "$HEALTHY/AGENTS.md" <<'EOF'
# healthy

Read `docs/guide.md` before changing code.
A sources.json dest field is not a repo path: `dest/SOURCE.json`.
Keep this file at or under 32 lines.
EOF
ln -s AGENTS.md "$HEALTHY/CLAUDE.md"
printf '%s\n' '# guide' > "$HEALTHY/docs/guide.md"
printf '%s\n' 'name: ci' > "$HEALTHY/.github/workflows/ci.yml"
printf '%s\n' '{}' > "$HEALTHY/package.json"
printf '%s\n' '{}' > "$HEALTHY/biome.json"
printf '%s\n' '# pr' > "$HEALTHY/.agents/skills/pr/SKILL.md"
printf '%s\n' '# verify' > "$HEALTHY/.agents/skills/verify/SKILL.md"

DRIFTING="$WORKDIR/drifting"
mkdir -p "$DRIFTING"
{
  printf '%s\n' '# drifting'
  printf '%s\n' 'See `docs/missing.md` for the plan.'
  i=1
  while [ "$i" -le 32 ]; do
    printf 'line %s\n' "$i"
    i=$((i + 1))
  done
} > "$DRIFTING/AGENTS.md"
write_lines "$DRIFTING/CLAUDE.md" 40 "bloat"

healthy_before="$(snapshot_tree "$HEALTHY")"
set +e
healthy_out="$("$AUDIT" "$HEALTHY" 2>"$WORKDIR/healthy.err")"
healthy_status=$?
set -e
healthy_after="$(snapshot_tree "$HEALTHY")"

[ "$healthy_before" = "$healthy_after" ] || fail "audit-repo.sh mutated the healthy fixture"
[ "$healthy_status" -eq 0 ] || fail "healthy fixture expected exit 0, got $healthy_status
$healthy_out"
printf '%s\n' "$healthy_out" | grep -q '^FAIL ' && fail "healthy fixture printed a FAIL line
$healthy_out"
printf '%s\n' "$healthy_out" | grep -q '^WARN ' && fail "healthy fixture printed a WARN line
$healthy_out"
printf '%s\n' "$healthy_out" | grep -Eq '^summary: [0-9]+ pass, 0 warn, 0 fail$' \
  || fail "healthy fixture summary was not zero warn and zero fail
$healthy_out"

drifting_before="$(snapshot_tree "$DRIFTING")"
set +e
drifting_out="$("$AUDIT" "$DRIFTING" 2>"$WORKDIR/drifting.err")"
drifting_status=$?
set -e
drifting_after="$(snapshot_tree "$DRIFTING")"

[ "$drifting_before" = "$drifting_after" ] || fail "audit-repo.sh mutated the drifting fixture"
[ "$drifting_status" -ne 0 ] || fail "drifting fixture expected a non-zero exit
$drifting_out"
printf '%s\n' "$drifting_out" | grep -q '^WARN agents-md:' \
  || fail "drifting fixture missing WARN agents-md
$drifting_out"
printf '%s\n' "$drifting_out" | grep -q '^WARN claude-md:' \
  || fail "drifting fixture missing WARN claude-md
$drifting_out"
printf '%s\n' "$drifting_out" | grep -q '^FAIL dead-paths:' \
  || fail "drifting fixture missing FAIL dead-paths
$drifting_out"
printf '%s\n' "$drifting_out" | grep -q 'docs/missing.md' \
  || fail "drifting fixture did not report docs/missing.md
$drifting_out"
printf '%s\n' "$drifting_out" | grep -q '^FAIL ci:' \
  || fail "drifting fixture missing FAIL ci
$drifting_out"
printf '%s\n' "$drifting_out" | grep -q '^WARN local-pr:' \
  || fail "drifting fixture missing WARN local-pr
$drifting_out"
printf '%s\n' "$drifting_out" | grep -q '^WARN local-verify:' \
  || fail "drifting fixture missing WARN local-verify
$drifting_out"
printf '%s\n' "$drifting_out" | grep -Eq '^summary: [0-9]+ pass, [0-9]+ warn, [0-9]+ fail$' \
  || fail "drifting fixture missing summary line
$drifting_out"

echo "ok: repo-doctor tier 1"
