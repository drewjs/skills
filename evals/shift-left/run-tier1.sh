#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SCAN="$ROOT/skills/engineering/shift-left/scripts/scan-shift-left.sh"
SKILL="$ROOT/skills/engineering/shift-left/SKILL.md"
RESERVED="$ROOT/reserved.txt"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$SCAN" ] || fail "missing executable $SCAN"
[ -f "$SKILL" ] || fail "missing $SKILL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/shift-left-eval.XXXXXX")"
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

TIGHT="$WORKDIR/tight"
mkdir -p \
  "$TIGHT/.github/workflows" \
  "$TIGHT/.agents/skills/verify"
cat > "$TIGHT/AGENTS.md" <<'EOF'
# tight

Keep this file at or under 32 lines.
EOF
ln -s AGENTS.md "$TIGHT/CLAUDE.md"
printf '%s\n' 'name: ci' > "$TIGHT/.github/workflows/ci.yml"
printf '%s\n' '# verify' > "$TIGHT/.agents/skills/verify/SKILL.md"
printf '%s\n' '{}' > "$TIGHT/tsconfig.json"
printf '%s\n' '{"devDependencies":{"typescript":"5.0.0"}}' > "$TIGHT/package.json"
printf '%s\n' 'export const n: number = 1;' > "$TIGHT/clean.ts"

LEAKY="$WORKDIR/leaky"
mkdir -p "$LEAKY"
{
  printf '%s\n' '# leaky'
  i=1
  while [ "$i" -le 32 ]; do
    printf 'line %s\n' "$i"
    i=$((i + 1))
  done
} > "$LEAKY/AGENTS.md"
printf '%s\n' '{}' > "$LEAKY/tsconfig.json"
printf '%s\n' '{"devDependencies":{"typescript":"5.0.0"}}' > "$LEAKY/package.json"
printf '%s\n' '// @ts-ignore' '// eslint-disable-next-line' 'const x: any = 1;' > "$LEAKY/leak.ts"
printf '%s\n' 'value = 1  # noqa' > "$LEAKY/leak.py"

QUOTED="$WORKDIR/quoted"
mkdir -p \
  "$QUOTED/.github/workflows" \
  "$QUOTED/.agents/skills/verify"
cat > "$QUOTED/AGENTS.md" <<'EOF'
# quoted

Keep this file at or under 32 lines.
EOF
ln -s AGENTS.md "$QUOTED/CLAUDE.md"
printf '%s\n' 'name: ci' > "$QUOTED/.github/workflows/ci.yml"
printf '%s\n' '# verify' > "$QUOTED/.agents/skills/verify/SKILL.md"
printf '%s\n' 'SAMPLE = "// @ts-ignore"' 'NOTE = "# noqa"' > "$QUOTED/fixture.py"
mkdir -p "$QUOTED/__pycache__"
printf 'binary\0// @ts-ignore\n' > "$QUOTED/__pycache__/fixture.cpython-312.pyc"

tight_before="$(snapshot_tree "$TIGHT")"
set +e
tight_out="$("$SCAN" "$TIGHT" 2>"$WORKDIR/tight.err")"
tight_status=$?
set -e
tight_after="$(snapshot_tree "$TIGHT")"

[ "$tight_before" = "$tight_after" ] || fail "scan-shift-left.sh mutated the tight fixture"
[ "$tight_status" -eq 0 ] || fail "tight fixture expected exit 0, got $tight_status
$tight_out"
for check in prose-bloat suppressions missing-ci missing-verify untyped-any; do
  printf '%s\n' "$tight_out" | grep -q "^OK ${check}:" \
    || fail "tight fixture missing OK ${check}
$tight_out"
done
printf '%s\n' "$tight_out" | grep -q '^OPPORTUNITY ' && fail "tight fixture printed an OPPORTUNITY line
$tight_out"
printf '%s\n' "$tight_out" | grep -q '^summary: 5 ok, 0 opportunities$' \
  || fail "tight fixture summary was not 5 ok and 0 opportunities
$tight_out"

leaky_before="$(snapshot_tree "$LEAKY")"
set +e
leaky_out="$("$SCAN" "$LEAKY" 2>"$WORKDIR/leaky.err")"
leaky_status=$?
set -e
leaky_after="$(snapshot_tree "$LEAKY")"

[ "$leaky_before" = "$leaky_after" ] || fail "scan-shift-left.sh mutated the leaky fixture"
[ "$leaky_status" -eq 0 ] || fail "leaky fixture expected exit 0, got $leaky_status
$leaky_out"
for check in prose-bloat suppressions missing-ci missing-verify untyped-any; do
  printf '%s\n' "$leaky_out" | grep -q "^OPPORTUNITY ${check}:" \
    || fail "leaky fixture missing OPPORTUNITY ${check}
$leaky_out"
done
printf '%s\n' "$leaky_out" | grep -q '^OK ' && fail "leaky fixture printed an OK line
$leaky_out"
printf '%s\n' "$leaky_out" | grep -q '^summary: 0 ok, 5 opportunities$' \
  || fail "leaky fixture summary was not 0 ok and 5 opportunities
$leaky_out"

quoted_before="$(snapshot_tree "$QUOTED")"
set +e
quoted_out="$("$SCAN" "$QUOTED" 2>"$WORKDIR/quoted.err")"
quoted_status=$?
set -e
quoted_after="$(snapshot_tree "$QUOTED")"

[ "$quoted_before" = "$quoted_after" ] || fail "scan-shift-left.sh mutated the quoted fixture"
[ "$quoted_status" -eq 0 ] || fail "quoted fixture expected exit 0, got $quoted_status
$quoted_out"
printf '%s\n' "$quoted_out" | grep -q '^OK suppressions:' \
  || fail "quoted fixture treated a string or binary fixture as a suppression
$quoted_out"
printf '%s\n' "$quoted_out" | grep -q '^OPPORTUNITY suppressions:' && fail "quoted fixture printed OPPORTUNITY suppressions
$quoted_out"

REPO_VERIFY="$WORKDIR/repo-verify"
cp -a "$TIGHT" "$REPO_VERIFY"
rm -rf "$REPO_VERIFY/.agents/skills/verify"
mkdir -p "$REPO_VERIFY/.agents/skills/repo-verify"
printf '%s\n' '# repo-verify' > "$REPO_VERIFY/.agents/skills/repo-verify/SKILL.md"
set +e
repo_verify_out="$("$SCAN" "$REPO_VERIFY" 2>"$WORKDIR/repo-verify.err")"
repo_verify_status=$?
set -e
[ "$repo_verify_status" -eq 0 ] || fail "repo-verify fixture expected exit 0, got $repo_verify_status
$repo_verify_out"
printf '%s\n' "$repo_verify_out" | grep -q '^OK missing-verify:' \
  || fail "repo-verify fixture missing OK missing-verify
$repo_verify_out"

grep -q 'internal: true' "$SKILL" && fail "SKILL.md sets internal: true"
grep -q 'standalone' "$SKILL" || fail "SKILL.md does not mention standalone"
grep -q 'correct' "$SKILL" || fail "SKILL.md does not mention correct"
grep -q 'no-prose' "$SKILL" || fail "SKILL.md does not mention no-prose"
grep -q 'no-comments' "$SKILL" || fail "SKILL.md does not mention no-comments"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'shift-left' "$RESERVED" && fail "shift-left is listed in reserved.txt"
skill_name=shift-left
case "$skill_name" in
  principle-*) fail "shift-left matches principle-*" ;;
esac

echo "ok: shift-left tier 1"
