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

target="${1:-.}"
[ -d "$target" ] || fail_cli "target is not a directory: $target"
ROOT="$(realpath_py "$target")"

pass_n=0
warn_n=0
fail_n=0

emit() {
  local status="$1" check_id="$2" message="$3"
  printf '%s %s: %s\n' "$status" "$check_id" "$message"
  case "$status" in
    PASS) pass_n=$((pass_n + 1)) ;;
    WARN) warn_n=$((warn_n + 1)) ;;
    FAIL) fail_n=$((fail_n + 1)) ;;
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

agents_md="$ROOT/AGENTS.md"
claude_md="$ROOT/CLAUDE.md"

if [ ! -f "$agents_md" ]; then
  emit FAIL agents-md "AGENTS.md is missing"
else
  agents_lines="$(line_count "$agents_md")"
  if [ "$agents_lines" -gt 32 ]; then
    emit WARN agents-md "AGENTS.md has $agents_lines lines; soft cap is 32"
  else
    emit PASS agents-md "AGENTS.md exists and has $agents_lines lines"
  fi
fi

claude_ok=0
if [ ! -e "$claude_md" ] && [ ! -L "$claude_md" ]; then
  emit PASS claude-md "CLAUDE.md is absent"
  claude_ok=1
elif [ -L "$claude_md" ]; then
  if [ -f "$agents_md" ] && [ "$(realpath_py "$claude_md")" = "$(realpath_py "$agents_md")" ]; then
    emit PASS claude-md "CLAUDE.md is a symlink to AGENTS.md"
    claude_ok=1
  fi
fi

if [ "$claude_ok" -eq 0 ]; then
  if [ ! -f "$claude_md" ]; then
    emit WARN claude-md "CLAUDE.md exists but is not a readable file or a symlink to AGENTS.md"
  else
    claude_lines="$(line_count "$claude_md")"
    mentions_agents=0
    grep -q 'AGENTS.md' "$claude_md" && mentions_agents=1
    if [ "$claude_lines" -gt 32 ]; then
      emit WARN claude-md "CLAUDE.md has $claude_lines lines; cap is 32"
    elif [ "$claude_lines" -le 8 ] && [ "$mentions_agents" -eq 1 ]; then
      emit PASS claude-md "CLAUDE.md is a short pointer to AGENTS.md"
    elif [ "$mentions_agents" -eq 0 ]; then
      emit WARN claude-md "CLAUDE.md does not point at AGENTS.md"
    else
      emit PASS claude-md "CLAUDE.md mentions AGENTS.md"
    fi
  fi
fi

missing_paths="$(
  python3 - "$ROOT" "$agents_md" "$claude_md" <<'PY'
import os
import re
import sys

root = sys.argv[1]
paths = sys.argv[2:]
token_re = re.compile(r"`([^`]+)`")
missing = []
seen = set()

conventional_roots = {
    "scripts", "docs", "src", "lib", "bin", "test", "tests",
    "packages", "apps", "skills", "evals",
    ".github", ".agents", ".cursor",
}

def skip(token):
    if "/" not in token:
        return True
    if "://" in token or token.startswith("http"):
        return True
    if token.startswith("/") or token.startswith("~/"):
        return True
    if any(ch.isspace() for ch in token):
        return True
    if any(ch in token for ch in "<>*"):
        return True
    return False

def is_local_path(token):
    first = token.split("/", 1)[0]
    if first in conventional_roots:
        return True
    return os.path.isdir(os.path.join(root, first))

for path in paths:
    if not os.path.isfile(path):
        continue
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        continue
    for raw in token_re.findall(text):
        token = raw.strip().split("#", 1)[0]
        if not token or skip(token) or token in seen:
            continue
        if not is_local_path(token):
            continue
        seen.add(token)
        if not os.path.exists(os.path.join(root, token)):
            missing.append(token)

for item in missing:
    print(item)
PY
)"

if [ -n "$missing_paths" ]; then
  missing_list="$(printf '%s\n' "$missing_paths" | awk 'NF { printf "%s%s", sep, $0; sep=", " }')"
  emit FAIL dead-paths "missing $missing_list"
else
  emit PASS dead-paths "referenced local paths exist"
fi

if has_glob_file "$ROOT/.github/workflows/*.yml" || has_glob_file "$ROOT/.github/workflows/*.yaml"; then
  emit PASS ci "found a GitHub Actions workflow"
else
  emit FAIL ci "no .github/workflows/*.yml or .github/workflows/*.yaml"
fi

stack_found=0
lint_missing=""

add_missing_lint() {
  local stack="$1"
  if [ -n "$lint_missing" ]; then
    lint_missing="$lint_missing, $stack"
  else
    lint_missing="$stack"
  fi
}

if file_exists package.json; then
  stack_found=1
  if has_glob_file "$ROOT/.eslintrc" \
    || has_glob_file "$ROOT/.eslintrc.js" \
    || has_glob_file "$ROOT/.eslintrc.cjs" \
    || has_glob_file "$ROOT/.eslintrc.json" \
    || has_glob_file "$ROOT/.eslintrc.yml" \
    || has_glob_file "$ROOT/.eslintrc.yaml" \
    || has_glob_file "$ROOT/eslint.config.js" \
    || has_glob_file "$ROOT/eslint.config.mjs" \
    || has_glob_file "$ROOT/eslint.config.cjs" \
    || has_glob_file "$ROOT/eslint.config.ts" \
    || has_glob_file "$ROOT/.prettierrc" \
    || has_glob_file "$ROOT/.prettierrc.js" \
    || has_glob_file "$ROOT/.prettierrc.cjs" \
    || has_glob_file "$ROOT/.prettierrc.json" \
    || has_glob_file "$ROOT/.prettierrc.yml" \
    || has_glob_file "$ROOT/.prettierrc.yaml" \
    || has_glob_file "$ROOT/prettier.config.js" \
    || has_glob_file "$ROOT/prettier.config.cjs" \
    || has_glob_file "$ROOT/prettier.config.mjs" \
    || has_glob_file "$ROOT/biome.json" \
    || has_glob_file "$ROOT/biome.jsonc"; then
    :
  else
    add_missing_lint node
  fi
fi

if file_exists pyproject.toml || file_exists requirements.txt || file_exists setup.py || file_exists setup.cfg; then
  stack_found=1
  python_lint=0
  if file_exists ruff.toml || file_exists .ruff.toml || file_exists .flake8 || file_exists .pylintrc || file_exists pylintrc; then
    python_lint=1
  elif file_exists pyproject.toml && grep -Eq '^\[tool\.(ruff|flake8|pylint|black)' "$ROOT/pyproject.toml"; then
    python_lint=1
  elif file_exists setup.cfg && grep -Eq '^\[flake8\]' "$ROOT/setup.cfg"; then
    python_lint=1
  fi
  [ "$python_lint" -eq 1 ] || add_missing_lint python
fi

if file_exists go.mod; then
  stack_found=1
  if file_exists .golangci.yml || file_exists .golangci.yaml; then
    :
  else
    add_missing_lint go
  fi
fi

if file_exists Cargo.toml; then
  stack_found=1
  if file_exists rustfmt.toml || file_exists .rustfmt.toml || file_exists clippy.toml; then
    :
  else
    add_missing_lint rust
  fi
fi

shell_found=0
while IFS= read -r shell_path; do
  [ -n "$shell_path" ] || continue
  shell_found=1
  break
done <<EOF
$(find "$ROOT" -name .git -prune -o -type f -name '*.sh' -print)
EOF

if [ "$shell_found" -eq 1 ]; then
  stack_found=1
  if file_exists .shellcheckrc; then
    :
  else
    add_missing_lint shell
  fi
fi

if [ "$stack_found" -eq 0 ]; then
  emit PASS lint "no language stack detected"
elif [ -n "$lint_missing" ]; then
  emit WARN lint "missing lint or format config for $lint_missing"
else
  emit PASS lint "lint or format config found for the detected stack"
fi

if file_exists .cursor/skills/pr/SKILL.md || file_exists .agents/skills/pr/SKILL.md; then
  emit PASS local-pr "found a repo-local pr skill"
else
  emit WARN local-pr "missing .cursor/skills/pr/SKILL.md and .agents/skills/pr/SKILL.md"
fi

if file_exists .cursor/skills/verify/SKILL.md || file_exists .agents/skills/verify/SKILL.md || file_exists .cursor/skills/repo-verify/SKILL.md || file_exists .agents/skills/repo-verify/SKILL.md; then
  emit PASS local-verify "found a repo-local verify or repo-verify skill"
else
  emit WARN local-verify "missing a repo-local verify or repo-verify skill"
fi

printf 'summary: %s pass, %s warn, %s fail\n' "$pass_n" "$warn_n" "$fail_n"

if [ "$warn_n" -eq 0 ] && [ "$fail_n" -eq 0 ]; then
  exit 0
fi
exit 1
