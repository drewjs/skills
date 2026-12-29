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

skip_n=0
todo_n=0

emit() {
  local status="$1" step_id="$2" message="$3"
  printf '%s %s: %s\n' "$status" "$step_id" "$message"
  case "$status" in
    SKIP) skip_n=$((skip_n + 1)) ;;
    TODO) todo_n=$((todo_n + 1)) ;;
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

if [ -f "$agents_md" ]; then
  agents_lines="$(line_count "$agents_md")"
  if [ "$agents_lines" -le 32 ]; then
    emit SKIP agents-md "AGENTS.md exists and has $agents_lines lines"
  else
    emit TODO agents-md "AGENTS.md has $agents_lines lines; cap is 32"
  fi
else
  emit TODO agents-md "AGENTS.md is missing"
fi

claude_points_at_agents() {
  [ -f "$agents_md" ] || return 1
  [ -f "$claude_md" ] || return 1
  if [ -L "$claude_md" ] && [ "$(realpath_py "$claude_md")" = "$(realpath_py "$agents_md")" ]; then
    return 0
  fi
  claude_lines="$(line_count "$claude_md")"
  [ "$claude_lines" -le 32 ] || return 1
  grep -q 'AGENTS.md' "$claude_md"
}

if claude_points_at_agents; then
  if [ -L "$claude_md" ]; then
    emit SKIP claude-md "CLAUDE.md is a symlink to AGENTS.md"
  else
    emit SKIP claude-md "CLAUDE.md points at AGENTS.md"
  fi
elif [ ! -e "$claude_md" ] && [ ! -L "$claude_md" ]; then
  emit TODO claude-md "CLAUDE.md is missing"
else
  emit TODO claude-md "CLAUDE.md is not a symlink or short pointer to AGENTS.md"
fi

if file_exists .cursor/skills/pr/SKILL.md || file_exists .agents/skills/pr/SKILL.md; then
  emit SKIP local-pr "found a repo-local pr skill"
else
  emit TODO local-pr "missing .cursor/skills/pr/SKILL.md and .agents/skills/pr/SKILL.md"
fi

if file_exists .cursor/skills/verify/SKILL.md || file_exists .agents/skills/verify/SKILL.md || file_exists .cursor/skills/repo-verify/SKILL.md || file_exists .agents/skills/repo-verify/SKILL.md; then
  emit SKIP local-verify "found a repo-local verify or repo-verify skill"
else
  emit TODO local-verify "missing a repo-local verify or repo-verify skill"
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
  emit SKIP lint "no language stack detected"
elif [ -n "$lint_missing" ]; then
  emit TODO lint "missing lint or format config for $lint_missing"
else
  emit SKIP lint "lint or format config found for the detected stack"
fi

if has_glob_file "$ROOT/.github/workflows/*.yml" || has_glob_file "$ROOT/.github/workflows/*.yaml"; then
  emit SKIP ci "found a GitHub Actions workflow"
else
  emit TODO ci "no .github/workflows/*.yml or .github/workflows/*.yaml"
fi

printf 'summary: %s skip, %s todo\n' "$skip_n" "$todo_n"
exit 0
