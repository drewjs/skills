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
  local stripped base
  stripped="$(tr -d '[:space:]' < "$path")"
  base="$(basename "$path")"
  case "$base" in
    .prettierrc|.prettierrc.json|.prettierrc.yml|.prettierrc.yaml)
      case "$stripped" in
        ""|"null") return 1 ;;
      esac
      return 0
      ;;
  esac
  case "$stripped" in
    ""|"{}"|"[]"|"null") return 1 ;;
    "exportdefault[];"|"exportdefault[]"|"module.exports=[];"|"module.exports=[]") return 1 ;;
  esac
  return 0
}

skill_healthy() {
  local path="$1"
  [ -f "$path" ] || return 1
  python3 - "$path" <<'PY'
import sys
from pathlib import Path

import re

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
lines = [line.strip() for line in body.splitlines() if line.strip()]
if len(lines) == 1:
    line = lines[0]
    has_step = bool(re.match(r"(?:[-*+]|\d+[.)])\s+\S", line))
    has_command = bool(
        re.search(
            r"`[^`]+`|\b(?:npm|npx|pnpm|yarn|node|python3?|cargo|make|lint|test)\b|scripts/",
            line,
        )
    )
    if not has_step and not has_command:
        raise SystemExit(1)
raise SystemExit(0)
PY
}

workflow_healthy() {
  local path="$1"
  nonempty_text "$path" || return 1
  python3 - "$path" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
lines = [raw for raw in text.splitlines() if raw.strip() and not raw.lstrip().startswith("#")]
ON_RE = re.compile(r"""^(['"]?)on\1\s*:""")
JOBS_RE = re.compile(r"""^(['"]?)jobs\1\s*:""")
KEY_RE = re.compile(r"""^(['"]?)([A-Za-z0-9_-]+)\1\s*:(.*)$""")

has_on = any(ON_RE.match(raw.strip()) and (len(raw) - len(raw.lstrip(" ")) == 0) for raw in lines)
found_job = False
in_jobs = False
jobs_indent = 0
job_indent = None
job_keys = {}
collecting_steps = False

def finish_job():
    global found_job, job_indent, job_keys, collecting_steps
    if job_indent is None:
        return
    uses = (job_keys.get("uses") or "").strip()
    steps = job_keys.get("steps")
    if uses and uses not in {"{}", "null", "[]"}:
        found_job = True
    elif steps is True:
        found_job = True
    job_indent = None
    job_keys = {}
    collecting_steps = False

for raw in lines:
    indent = len(raw) - len(raw.lstrip(" "))
    stripped = raw.strip()
    if JOBS_RE.match(stripped):
        finish_job()
        in_jobs = True
        jobs_indent = indent
        continue
    if not in_jobs:
        continue
    if indent <= jobs_indent:
        finish_job()
        in_jobs = False
        continue
    key = KEY_RE.match(stripped)
    if job_indent is None or indent <= job_indent:
        finish_job()
        if key:
            job_indent = indent
        continue
    if collecting_steps and indent > job_indent:
        if stripped.startswith("-"):
            job_keys["steps"] = True
            continue
        collecting_steps = False
    if key and indent > job_indent:
        name = key.group(2)
        rest = key.group(3).strip()
        if name == "uses":
            job_keys["uses"] = rest
            collecting_steps = False
        elif name == "steps":
            collecting_steps = True
            job_keys["steps"] = bool(rest) and rest not in {"{}", "null", "[]"}
        else:
            collecting_steps = False

finish_job()
raise SystemExit(0 if has_on and found_job else 1)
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

agents_useful() {
  python3 - "$1" <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
kept = []
for raw in text.splitlines():
    line = raw.strip()
    if not line or line.startswith("#"):
        continue
    if re.search(r"(?i)keep this file at or under \d+ lines", line):
        continue
    kept.append(line)
blob = "\n".join(kept)
if not blob.strip():
    raise SystemExit(1)
if re.search(
    r"(?i)(?:\b(?:npm|npx|pnpm|yarn|node|python3?|cargo|make|lint|test|stack|"
    r"workflow|skills?|checks?)\b|package\.json|pyproject|\.agents/|scripts/)",
    blob,
):
    raise SystemExit(0)
raise SystemExit(1)
PY
}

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

pr_skill=""
for candidate in .cursor/skills/pr/SKILL.md .agents/skills/pr/SKILL.md; do
  if file_exists "$candidate"; then
    pr_skill="$ROOT/$candidate"
    break
  fi
done
pr_status=TODO
pr_message="missing .cursor/skills/pr/SKILL.md and .agents/skills/pr/SKILL.md"
if [ -n "$pr_skill" ] && skill_healthy "$pr_skill"; then
  pr_status=SKIP
  pr_message="found a repo-local pr skill"
elif [ -n "$pr_skill" ]; then
  pr_message="repo-local pr skill is a stub"
fi

verify_skill=""
for candidate in .cursor/skills/verify/SKILL.md .agents/skills/verify/SKILL.md .cursor/skills/repo-verify/SKILL.md .agents/skills/repo-verify/SKILL.md; do
  if file_exists "$candidate"; then
    verify_skill="$ROOT/$candidate"
    break
  fi
done
verify_status=TODO
verify_message="missing a repo-local verify or repo-verify skill"
if [ -n "$verify_skill" ] && skill_healthy "$verify_skill"; then
  verify_status=SKIP
  verify_message="found a repo-local verify or repo-verify skill"
elif [ -n "$verify_skill" ]; then
  verify_message="repo-local verify skill is a stub"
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

tool_runnable() {
  local needle="$1"
  local path
  for path in \
    "$ROOT/package.json" \
    "$ROOT/requirements.txt" \
    "$ROOT/setup.py" \
    "$ROOT/Makefile" \
    "$ROOT/makefile"; do
    if [ -f "$path" ] && grep -qi -- "$needle" "$path"; then
      return 0
    fi
  done
  if [ -f "$ROOT/pyproject.toml" ] && python3 - "$ROOT/pyproject.toml" "$needle" <<'PY'
import sys
from pathlib import Path
text = Path(sys.argv[1]).read_text(encoding="utf-8")
needle = sys.argv[2].lower()
keep = []
section = ""
for raw in text.splitlines():
    line = raw.strip()
    if line.startswith("[") and line.endswith("]"):
        section = line.lower()
        continue
    if section.startswith("[tool."):
        continue
    keep.append(line.lower())
raise SystemExit(0 if needle in "\n".join(keep) else 1)
PY
  then
    return 0
  fi
  if [ -f "$ROOT/setup.cfg" ] && python3 - "$ROOT/setup.cfg" "$needle" <<'PY'
import sys
from pathlib import Path
text = Path(sys.argv[1]).read_text(encoding="utf-8")
needle = sys.argv[2].lower()
keep = []
section = ""
for raw in text.splitlines():
    line = raw.strip()
    if line.startswith("[") and line.endswith("]"):
        section = line.lower()
        continue
    if section in {"[flake8]", "[pylint]"}:
        continue
    keep.append(line.lower())
raise SystemExit(0 if needle in "\n".join(keep) else 1)
PY
  then
    return 0
  fi
  for path in "$ROOT"/.github/workflows/*.yml "$ROOT"/.github/workflows/*.yaml; do
    [ -f "$path" ] || continue
    if grep -qi -- "$needle" "$path"; then
      return 0
    fi
  done
  case "$needle" in
    rustfmt) tool_runnable "cargo fmt" && return 0 ;;
    clippy) tool_runnable "cargo clippy" && return 0 ;;
    golangci-lint) tool_runnable "golangci" && return 0 ;;
  esac
  return 1
}

config_runnable() {
  local path="$1"
  local base tool
  base="$(basename "$path")"
  case "$base" in
    biome.json|biome.jsonc) tool=biome ;;
    .eslintrc|.eslintrc.js|.eslintrc.cjs|.eslintrc.json|.eslintrc.yml|.eslintrc.yaml|eslint.config.js|eslint.config.mjs|eslint.config.cjs|eslint.config.ts) tool=eslint ;;
    .prettierrc|.prettierrc.js|.prettierrc.cjs|.prettierrc.json|.prettierrc.yml|.prettierrc.yaml|prettier.config.js|prettier.config.cjs|prettier.config.mjs) tool=prettier ;;
    ruff.toml|.ruff.toml) tool=ruff ;;
    .flake8) tool=flake8 ;;
    .pylintrc|pylintrc) tool=pylint ;;
    .golangci.yml|.golangci.yaml) tool=golangci-lint ;;
    rustfmt.toml|.rustfmt.toml) tool=rustfmt ;;
    clippy.toml) tool=clippy ;;
    .shellcheckrc) tool=shellcheck ;;
    *) return 0 ;;
  esac
  tool_runnable "$tool"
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
    if file_exists "$candidate" && config_healthy "$ROOT/$candidate" && config_runnable "$ROOT/$candidate"; then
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
    if file_exists "$candidate" && config_healthy "$ROOT/$candidate" && config_runnable "$ROOT/$candidate"; then
      python_lint=1
      break
    fi
  done
  if [ "$python_lint" -eq 0 ] && file_exists pyproject.toml && grep -Eq '^\[tool\.(ruff|flake8|pylint|black)' "$ROOT/pyproject.toml"; then
    if grep -Eq '^\[tool\.ruff' "$ROOT/pyproject.toml" && tool_runnable ruff; then
      python_lint=1
    elif grep -Eq '^\[tool\.flake8' "$ROOT/pyproject.toml" && tool_runnable flake8; then
      python_lint=1
    elif grep -Eq '^\[tool\.pylint' "$ROOT/pyproject.toml" && tool_runnable pylint; then
      python_lint=1
    elif grep -Eq '^\[tool\.black' "$ROOT/pyproject.toml" && tool_runnable black; then
      python_lint=1
    fi
  elif [ "$python_lint" -eq 0 ] && file_exists setup.cfg && grep -Eq '^\[flake8\]' "$ROOT/setup.cfg" && tool_runnable flake8; then
    python_lint=1
  fi
  [ "$python_lint" -eq 1 ] || add_missing_lint python
fi

if file_exists go.mod; then
  stack_found=1
  if { file_exists .golangci.yml && config_healthy "$ROOT/.golangci.yml" && config_runnable "$ROOT/.golangci.yml"; } \
    || { file_exists .golangci.yaml && config_healthy "$ROOT/.golangci.yaml" && config_runnable "$ROOT/.golangci.yaml"; }; then
    :
  else
    add_missing_lint go
  fi
fi

if file_exists Cargo.toml; then
  stack_found=1
  if { file_exists rustfmt.toml && config_healthy "$ROOT/rustfmt.toml" && config_runnable "$ROOT/rustfmt.toml"; } \
    || { file_exists .rustfmt.toml && config_healthy "$ROOT/.rustfmt.toml" && config_runnable "$ROOT/.rustfmt.toml"; } \
    || { file_exists clippy.toml && config_healthy "$ROOT/clippy.toml" && config_runnable "$ROOT/clippy.toml"; }; then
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
  if file_exists .shellcheckrc && config_healthy "$ROOT/.shellcheckrc" && config_runnable "$ROOT/.shellcheckrc"; then
    :
  else
    add_missing_lint shell
  fi
fi

if [ "$stack_found" -eq 0 ]; then
  emit SKIP lint "no language stack detected"
elif [ -n "$lint_missing" ]; then
  emit TODO lint "missing or unrunnable lint or format config for $lint_missing"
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

emit "$pr_status" local-pr "$pr_message"
emit "$verify_status" local-verify "$verify_message"

if [ -f "$agents_md" ]; then
  agents_lines="$(line_count "$agents_md")"
  if [ "$agents_lines" -gt 32 ]; then
    emit TODO agents-md "AGENTS.md has $agents_lines lines; cap is 32"
  elif agents_useful "$agents_md"; then
    emit SKIP agents-md "AGENTS.md exists and has $agents_lines lines"
  else
    emit TODO agents-md "AGENTS.md is a stub with no useful instructions"
  fi
else
  emit TODO agents-md "AGENTS.md is missing"
fi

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

printf 'summary: %s skip, %s todo\n' "$skip_n" "$todo_n"
exit 0
