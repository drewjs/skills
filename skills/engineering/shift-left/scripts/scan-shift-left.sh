#!/usr/bin/env bash
set -euo pipefail

fail_cli() {
  echo "error: $1" >&2
  exit 1
}

command -v python3 >/dev/null 2>&1 || fail_cli "python3 is required but not found on PATH"

realpath_py() {
  python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$1"
}

if [ $# -gt 1 ]; then
  fail_cli "usage: scan-shift-left.sh [target]"
fi

target="${1:-.}"
[ -d "$target" ] || fail_cli "target is not a directory: $target"
ROOT="$(realpath_py "$target")"
SCRIPT="$(realpath_py "${BASH_SOURCE[0]}")"

ok_n=0
opp_n=0

emit() {
  local status="$1" check_id="$2" message="$3"
  printf '%s %s: %s\n' "$status" "$check_id" "$message"
  case "$status" in
    OK) ok_n=$((ok_n + 1)) ;;
    OPPORTUNITY) opp_n=$((opp_n + 1)) ;;
  esac
}

line_count() {
  wc -l < "$1" | tr -d ' '
}

file_exists() {
  [ -f "$ROOT/$1" ]
}

has_glob_file() {
  local pattern="$1"
  local match
  for match in $pattern; do
    [ -f "$match" ] && return 0
  done
  return 1
}

claude_is_agents_symlink() {
  [ -L "$ROOT/CLAUDE.md" ] || return 1
  [ -f "$ROOT/AGENTS.md" ] || return 1
  [ "$(realpath_py "$ROOT/CLAUDE.md")" = "$(realpath_py "$ROOT/AGENTS.md")" ]
}

agents_md="$ROOT/AGENTS.md"
claude_md="$ROOT/CLAUDE.md"
prose_hit=""

if [ -f "$agents_md" ]; then
  agents_lines="$(line_count "$agents_md")"
  if [ "$agents_lines" -gt 32 ]; then
    prose_hit="AGENTS.md has $agents_lines lines; cap is 32"
  fi
fi

if [ -z "$prose_hit" ] && [ -f "$claude_md" ] && ! claude_is_agents_symlink; then
  claude_lines="$(line_count "$claude_md")"
  if [ "$claude_lines" -gt 32 ]; then
    prose_hit="CLAUDE.md has $claude_lines lines; cap is 32"
  fi
fi

if [ -n "$prose_hit" ]; then
  emit OPPORTUNITY prose-bloat "$prose_hit"
else
  emit OK prose-bloat "AGENTS.md and CLAUDE.md stay within 32 lines"
fi

suppression_hit="$(
  python3 - "$ROOT" "$SCRIPT" <<'PY'
import os
import sys

root = sys.argv[1]
script = os.path.realpath(sys.argv[2])
tokens = (
    "@ts-ignore",
    "@ts-nocheck",
    "eslint-disable",
    "# noqa",
    "# type: ignore",
    "//nolint",
    "# shellcheck disable=",
)
skip_dirs = {".git", "node_modules", "dist", "build", ".scratch", "__pycache__"}
skip_eval = os.path.join(root, "evals", "shift-left")

def strip_strings(line):
    out = []
    i = 0
    quote = None
    while i < len(line):
        ch = line[i]
        if quote:
            if ch == "\\" and quote != "'":
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)

for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [name for name in dirnames if name not in skip_dirs]
    if dirpath == skip_eval or dirpath.startswith(skip_eval + os.sep):
        dirnames[:] = []
        continue
    for name in filenames:
        path = os.path.join(dirpath, name)
        try:
            if os.path.realpath(path) == script:
                continue
            with open(path, "rb") as handle:
                data = handle.read()
        except OSError:
            continue
        if b"\0" in data:
            continue
        text = data.decode("utf-8", "replace")
        for line in text.splitlines():
            visible = strip_strings(line)
            if any(token in visible for token in tokens):
                print(path)
                raise SystemExit(0)
PY
)"

if [ -n "$suppression_hit" ]; then
  rel="${suppression_hit#"$ROOT"/}"
  emit OPPORTUNITY suppressions "found a lint or type bypass in $rel"
else
  emit OK suppressions "no lint or type bypass comments found"
fi

if has_glob_file "$ROOT/.github/workflows/*.yml" || has_glob_file "$ROOT/.github/workflows/*.yaml"; then
  emit OK missing-ci "found a GitHub Actions workflow"
else
  emit OPPORTUNITY missing-ci "no .github/workflows/*.yml or .github/workflows/*.yaml"
fi

if file_exists .agents/skills/verify/SKILL.md || file_exists .cursor/skills/verify/SKILL.md || file_exists .agents/skills/repo-verify/SKILL.md || file_exists .cursor/skills/repo-verify/SKILL.md; then
  emit OK missing-verify "found a repo-local verify or repo-verify skill"
else
  emit OPPORTUNITY missing-verify "missing a repo-local verify or repo-verify skill"
fi

typescript_present=0
if file_exists tsconfig.json || has_glob_file "$ROOT/tsconfig.*.json"; then
  typescript_present=1
elif file_exists package.json && grep -q '"typescript"' "$ROOT/package.json"; then
  typescript_present=1
fi

if [ "$typescript_present" -eq 0 ]; then
  emit OK untyped-any "TypeScript is absent"
else
  any_hit=""
  while IFS= read -r src; do
    [ -n "$src" ] || continue
    case "$src" in
      "$ROOT/evals/shift-left"|"$ROOT/evals/shift-left"/*) continue ;;
    esac
    if grep -Eq ': any($|[^[:alnum:]_])|as any($|[^[:alnum:]_])' "$src"; then
      any_hit="$src"
      break
    fi
  done <<EOF
$(find "$ROOT" \( -name .git -o -name node_modules -o -name dist -o -name build \) -prune -o -type f \( -name '*.ts' -o -name '*.tsx' \) -print)
EOF
  if [ -n "$any_hit" ]; then
    rel="${any_hit#"$ROOT"/}"
    emit OPPORTUNITY untyped-any "found explicit any in $rel"
  else
    emit OK untyped-any "no explicit any in TypeScript files"
  fi
fi

printf 'summary: %s ok, %s opportunities\n' "$ok_n" "$opp_n"
exit 0
