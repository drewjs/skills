#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
. "$ROOT/scripts/reserved-gate.sh"

fail() {
  echo "error: $1" >&2
  exit 1
}

expect_source() {
  local name="$1" want="$2" got status=0
  got="$(reserved_source_for_name "$name")" || status=$?
  [ "$status" -eq 0 ] || fail "expected reserved name '$name' from $want"
  [ "$got" = "$want" ] || fail "reserved name '$name' source '$got' != '$want'"
}

expect_free() {
  local name="$1" status=0
  reserved_source_for_name "$name" >/dev/null || status=$?
  [ "$status" -eq 1 ] || fail "expected '$name' to be free, status $status"
}

validate_reserved_file || fail "reserved.txt failed validation"
assert_no_stale_reserved_token || fail "stale reserved token still present"

expect_source cursor-blame grok-build
expect_source poteto-mode pstack
expect_source principle-prove-it-works pstack
expect_source security-review claude-code
expect_source verify claude-code
expect_source algorithmic-art anthropic-skills
expect_source find-skills vercel
expect_source setup-default-sandbox codex
expect_source review grok-build
expect_free pr
expect_free comment-only-probe
expect_free grok-build

fixture="$(mktemp -d "${TMPDIR:-/tmp}/reserved-gate.XXXXXX")"
cleanup() {
  rm -rf "$fixture"
}
trap cleanup EXIT

ORIG_ROOT="$ROOT"
ROOT="$fixture"
cat > "$fixture/reserved.txt" <<'EOF'
# grok-build
help

# comment-only-probe

# pstack
poteto-mode

# claude-code
security-review

# anthropic-skills
algorithmic-art

# vercel
find-skills

# codex
setup-default-sandbox
EOF

expect_source help grok-build
expect_source poteto-mode pstack
expect_source security-review claude-code
expect_source algorithmic-art anthropic-skills
expect_source find-skills vercel
expect_source setup-default-sandbox codex
expect_free comment-only-probe
expect_free '# comment-only-probe'

ROOT="$ORIG_ROOT"
echo "ok: reserved gate"
