#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PLAN="$ROOT/skills/personal/setup-repo/scripts/plan-setup.sh"
SKILL="$ROOT/skills/personal/setup-repo/SKILL.md"
RESERVED="$ROOT/reserved.txt"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$PLAN" ] || fail "missing executable $PLAN"
[ -f "$SKILL" ] || fail "missing $SKILL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/setup-repo-eval.XXXXXX")"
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

BLANK="$WORKDIR/blank"
mkdir -p "$BLANK"
printf '%s\n' '{}' > "$BLANK/package.json"

HEALTHY="$WORKDIR/healthy"
mkdir -p \
  "$HEALTHY/.github/workflows" \
  "$HEALTHY/.agents/skills/pr" \
  "$HEALTHY/.agents/skills/verify"
cat > "$HEALTHY/AGENTS.md" <<'EOF'
# healthy

Keep this file at or under 32 lines.
EOF
ln -s AGENTS.md "$HEALTHY/CLAUDE.md"
printf '%s\n' 'name: ci' > "$HEALTHY/.github/workflows/ci.yml"
printf '%s\n' '{}' > "$HEALTHY/package.json"
printf '%s\n' '{}' > "$HEALTHY/biome.json"
printf '%s\n' '# pr' > "$HEALTHY/.agents/skills/pr/SKILL.md"
printf '%s\n' '# verify' > "$HEALTHY/.agents/skills/verify/SKILL.md"

POINTER="$WORKDIR/pointer"
mkdir -p \
  "$POINTER/.github/workflows" \
  "$POINTER/.agents/skills/pr" \
  "$POINTER/.agents/skills/verify"
cat > "$POINTER/AGENTS.md" <<'EOF'
# pointer

Keep this file at or under 32 lines.
EOF
printf '%s\n' '@AGENTS.md' > "$POINTER/CLAUDE.md"
printf '%s\n' 'name: ci' > "$POINTER/.github/workflows/ci.yml"
printf '%s\n' '{}' > "$POINTER/package.json"
printf '%s\n' '{}' > "$POINTER/biome.json"
printf '%s\n' '# pr' > "$POINTER/.agents/skills/pr/SKILL.md"
printf '%s\n' '# verify' > "$POINTER/.agents/skills/verify/SKILL.md"

blank_before="$(snapshot_tree "$BLANK")"
set +e
blank_out="$("$PLAN" "$BLANK" 2>"$WORKDIR/blank.err")"
blank_status=$?
set -e
blank_after="$(snapshot_tree "$BLANK")"

[ "$blank_before" = "$blank_after" ] || fail "plan-setup.sh mutated the blank fixture"
[ "$blank_status" -eq 0 ] || fail "blank fixture expected exit 0, got $blank_status
$blank_out"
for step in agents-md claude-md local-pr local-verify lint ci; do
  printf '%s\n' "$blank_out" | grep -q "^TODO ${step}:" \
    || fail "blank fixture missing TODO ${step}
$blank_out"
done
printf '%s\n' "$blank_out" | grep -Eq '^summary: [0-9]+ skip, [0-9]+ todo$' \
  || fail "blank fixture missing summary line
$blank_out"

DANGLING="$WORKDIR/dangling"
mkdir -p "$DANGLING"
ln -s AGENTS.md "$DANGLING/CLAUDE.md"
dangling_before="$(snapshot_tree "$DANGLING")"
set +e
dangling_out="$("$PLAN" "$DANGLING" 2>"$WORKDIR/dangling.err")"
dangling_status=$?
set -e
dangling_after="$(snapshot_tree "$DANGLING")"
[ "$dangling_before" = "$dangling_after" ] || fail "plan-setup.sh mutated the dangling fixture"
[ "$dangling_status" -eq 0 ] || fail "dangling fixture expected exit 0, got $dangling_status
$dangling_out"
printf '%s\n' "$dangling_out" | grep -q '^TODO agents-md:' \
  || fail "dangling fixture missing TODO agents-md
$dangling_out"
printf '%s\n' "$dangling_out" | grep -q '^TODO claude-md:' \
  || fail "dangling fixture missing TODO claude-md
$dangling_out"

healthy_before="$(snapshot_tree "$HEALTHY")"
set +e
healthy_out="$("$PLAN" "$HEALTHY" 2>"$WORKDIR/healthy.err")"
healthy_status=$?
set -e
healthy_after="$(snapshot_tree "$HEALTHY")"

[ "$healthy_before" = "$healthy_after" ] || fail "plan-setup.sh mutated the healthy fixture"
[ "$healthy_status" -eq 0 ] || fail "healthy fixture expected exit 0, got $healthy_status
$healthy_out"
for step in agents-md claude-md local-pr local-verify lint ci; do
  printf '%s\n' "$healthy_out" | grep -q "^SKIP ${step}:" \
    || fail "healthy fixture missing SKIP ${step}
$healthy_out"
done
printf '%s\n' "$healthy_out" | grep -q '^TODO ' && fail "healthy fixture printed a TODO line
$healthy_out"
printf '%s\n' "$healthy_out" | grep -Eq '^summary: [0-9]+ skip, 0 todo$' \
  || fail "healthy fixture summary was not zero todo
$healthy_out"

pointer_before="$(snapshot_tree "$POINTER")"
set +e
pointer_out="$("$PLAN" "$POINTER" 2>"$WORKDIR/pointer.err")"
pointer_status=$?
set -e
pointer_after="$(snapshot_tree "$POINTER")"

[ "$pointer_before" = "$pointer_after" ] || fail "plan-setup.sh mutated the pointer fixture"
[ "$pointer_status" -eq 0 ] || fail "pointer fixture expected exit 0, got $pointer_status
$pointer_out"
printf '%s\n' "$pointer_out" | grep -q '^SKIP claude-md:' \
  || fail "pointer fixture missing SKIP claude-md
$pointer_out"
printf '%s\n' "$pointer_out" | grep -q '^TODO claude-md:' && fail "pointer fixture printed TODO claude-md
$pointer_out"

REPO_VERIFY="$WORKDIR/repo-verify"
cp -a "$HEALTHY" "$REPO_VERIFY"
rm -rf "$REPO_VERIFY/.agents/skills/verify"
mkdir -p "$REPO_VERIFY/.agents/skills/repo-verify"
printf '%s\n' '# repo-verify' > "$REPO_VERIFY/.agents/skills/repo-verify/SKILL.md"
set +e
repo_verify_out="$("$PLAN" "$REPO_VERIFY" 2>"$WORKDIR/repo-verify.err")"
repo_verify_status=$?
set -e
[ "$repo_verify_status" -eq 0 ] || fail "repo-verify fixture expected exit 0, got $repo_verify_status
$repo_verify_out"
printf '%s\n' "$repo_verify_out" | grep -q '^SKIP local-verify:' \
  || fail "repo-verify fixture missing SKIP local-verify
$repo_verify_out"

grep -q '^disable-model-invocation: true$' "$SKILL" \
  || fail "SKILL.md missing disable-model-invocation: true"
grep -q '^  internal: true$' "$SKILL" \
  || fail "SKILL.md missing metadata.internal: true"
grep -q 'setup-pstack' "$SKILL" || fail "SKILL.md does not mention setup-pstack"
grep -q 'create-verification-skill' "$SKILL" \
  || fail "SKILL.md does not mention create-verification-skill"
grep -q 'continue without pstack' "$SKILL" \
  || fail "SKILL.md does not offer a no-pstack path"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'setup-repo' "$RESERVED" && fail "setup-repo is listed in reserved.txt"
skill_name=setup-repo
case "$skill_name" in
  principle-*) fail "setup-repo matches principle-*" ;;
esac

echo "ok: setup-repo tier 1"
