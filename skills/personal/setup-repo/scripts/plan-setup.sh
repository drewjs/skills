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

nonempty_text() {
  local path="$1"
  [ -f "$path" ] || return 1
  grep -q '[^[:space:]]' "$path"
}

config_healthy() {
  local path="$1"
  nonempty_text "$path" || return 1
  local stripped
  stripped="$(tr -d '[:space:]' < "$path")"
  case "$stripped" in
    ""|"{}"|"[]"|"null") return 1 ;;
  esac
  return 0
}

skill_healthy() {
  local path="$1"
  [ -f "$path" ] || return 1
  python3 - "$path" <<'PY'
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
if not text.startswith("---"):
    raise SystemExit(1)
parts = text.split("---", 2)
if len(parts) < 3:
    raise SystemExit(1)
front = parts[1]
body = parts[2].strip()
if "name:" not in front or "description:" not in front:
    raise SystemExit(1)
if not body:
    raise SystemExit(1)
raise SystemExit(0)
PY
}

workflow_healthy() {
  local path="$1"
  nonempty_text "$path" || return 1
  grep -Eq '^[[:space:]]*on:' "$path" || return 1
  grep -Eq '^[[:space:]]*jobs:' "$path" || return 1
  python3 - "$path" <<'PY'
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
lines = text.splitlines()
in_jobs = False
jobs_indent = 0
found_job = False
for raw in lines:
    if not raw.strip() or raw.lstrip().startswith("#"):
        continue
    indent = len(raw) - len(raw.lstrip(" "))
    stripped = raw.strip()
    if stripped.startswith("jobs:"):
        in_jobs = True
        jobs_indent = indent
        rest = stripped[5:].strip()
        if rest and rest not in {"{}", "null"}:
            found_job = True
        continue
    if in_jobs:
        if indent <= jobs_indent and stripped.endswith(":"):
            break
        if indent > jobs_indent and stripped.endswith(":"):
            found_job = True
            break
print("ok" if found_job else "missing")
raise SystemExit(0 if found_job else 1)
PY
}

first_healthy_workflow() {
  local match
  for match in "$ROOT"/.github/workflows/*.yml "$ROOT"/.github/workflows/*.yaml; do
    [ -f "$match" ] || continue
    if workflow_healthy "$match"; then
      return 0
    fi
  done
  return 1
}

any_workflow() {
  has_glob_file "$ROOT/.github/workflows/*.yml" || has_glob_file "$ROOT/.github/workflows/*.yaml"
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

pr_skill=""
for candidate in .cursor/skills/pr/SKILL.md .agents/skills/pr/SKILL.md; do
  if file_exists "$candidate"; then
    pr_skill="$ROOT/$candidate"
    break
  fi
done
if [ -n "$pr_skill" ] && skill_healthy "$pr_skill"; then
  emit SKIP local-pr "found a repo-local pr skill"
elif [ -n "$pr_skill" ]; then
  emit TODO local-pr "repo-local pr skill is a stub"
else
  emit TODO local-pr "missing .cursor/skills/pr/SKILL.md and .agents/skills/pr/SKILL.md"
fi

verify_skill=""
for candidate in .cursor/skills/verify/SKILL.md .agents/skills/verify/SKILL.md .cursor/skills/repo-verify/SKILL.md .agents/skills/repo-verify/SKILL.md; do
  if file_exists "$candidate"; then
    verify_skill="$ROOT/$candidate"
    break
  fi
done
if [ -n "$verify_skill" ] && skill_healthy "$verify_skill"; then
  emit SKIP local-verify "found a repo-local verify or repo-verify skill"
elif [ -n "$verify_skill" ]; then
  emit TODO local-verify "repo-local verify skill is a stub"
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
  node_lint=0
  for candidate in \
    .eslintrc .eslintrc.js .eslintrc.cjs .eslintrc.json .eslintrc.yml .eslintrc.yaml \
    eslint.config.js eslint.config.mjs eslint.config.cjs eslint.config.ts \
    .prettierrc .prettierrc.js .prettierrc.cjs .prettierrc.json .prettierrc.yml .prettierrc.yaml \
    prettier.config.js prettier.config.cjs prettier.config.mjs \
    biome.json biome.jsonc; do
    if file_exists "$candidate" && config_healthy "$ROOT/$candidate"; then
      node_lint=1
      break
    fi
  done
  [ "$node_lint" -eq 1 ] || add_missing_lint node
fi

if file_exists pyproject.toml || file_exists requirements.txt || file_exists setup.py || file_exists setup.cfg; then
  stack_found=1
  python_lint=0
  for candidate in ruff.toml .ruff.toml .flake8 .pylintrc pylintrc; do
    if file_exists "$candidate" && config_healthy "$ROOT/$candidate"; then
      python_lint=1
      break
    fi
  done
  if [ "$python_lint" -eq 0 ] && file_exists pyproject.toml && grep -Eq '^\[tool\.(ruff|flake8|pylint|black)' "$ROOT/pyproject.toml"; then
    python_lint=1
  elif [ "$python_lint" -eq 0 ] && file_exists setup.cfg && grep -Eq '^\[flake8\]' "$ROOT/setup.cfg"; then
    python_lint=1
  fi
  [ "$python_lint" -eq 1 ] || add_missing_lint python
fi

if file_exists go.mod; then
  stack_found=1
  if { file_exists .golangci.yml && config_healthy "$ROOT/.golangci.yml"; } \
    || { file_exists .golangci.yaml && config_healthy "$ROOT/.golangci.yaml"; }; then
    :
  else
    add_missing_lint go
  fi
fi

if file_exists Cargo.toml; then
  stack_found=1
  if { file_exists rustfmt.toml && config_healthy "$ROOT/rustfmt.toml"; } \
    || { file_exists .rustfmt.toml && config_healthy "$ROOT/.rustfmt.toml"; } \
    || { file_exists clippy.toml && config_healthy "$ROOT/clippy.toml"; }; then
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
  if file_exists .shellcheckrc && config_healthy "$ROOT/.shellcheckrc"; then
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

if first_healthy_workflow; then
  emit SKIP ci "found a GitHub Actions workflow"
elif any_workflow; then
  emit TODO ci "GitHub Actions workflow is a stub"
else
  emit TODO ci "no .github/workflows/*.yml or .github/workflows/*.yaml"
fi

printf 'summary: %s skip, %s todo\n' "$skip_n" "$todo_n"
exit 0
