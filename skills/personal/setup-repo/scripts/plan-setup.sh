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
lint_unrunnable=""
lint_unclear=""

add_lint_stack() {
  local kind="$1" stack="$2"
  local current=""
  case "$kind" in
    missing) current="$lint_missing" ;;
    unrunnable) current="$lint_unrunnable" ;;
    unclear) current="$lint_unclear" ;;
  esac
  if [ -n "$current" ]; then
    current="$current, $stack"
  else
    current="$stack"
  fi
  case "$kind" in
    missing) lint_missing="$current" ;;
    unrunnable) lint_unrunnable="$current" ;;
    unclear) lint_unclear="$current" ;;
  esac
}

note_lint_gap() {
  local stack="$1" status="$2"
  if [ "$status" -eq 2 ]; then
    add_lint_stack unclear "$stack"
  elif [ "$status" -eq 1 ]; then
    add_lint_stack unrunnable "$stack"
  else
    add_lint_stack missing "$stack"
  fi
}

file_readable() {
  python3 -c 'import pathlib,sys; pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")' "$1" >/dev/null 2>&1
}

tool_runnable() {
  local needle="$1"
  local path unclear=0
  case "$needle" in
    rustfmt|clippy)
      [ -f "$ROOT/Cargo.toml" ] && return 0
      ;;
  esac
  for path in \
    "$ROOT/package.json" \
    "$ROOT/requirements.txt" \
    "$ROOT/requirements-dev.txt" \
    "$ROOT/dev-requirements.txt" \
    "$ROOT/setup.py" \
    "$ROOT/Makefile" \
    "$ROOT/makefile" \
    "$ROOT/justfile" \
    "$ROOT/Justfile" \
    "$ROOT/Taskfile.yml" \
    "$ROOT/Taskfile.yaml" \
    "$ROOT/tox.ini" \
    "$ROOT/noxfile.py" \
    "$ROOT/.pre-commit-config.yaml" \
    "$ROOT/.pre-commit-config.yml" \
    "$ROOT"/requirements/*.txt; do
    [ -f "$path" ] || continue
    if ! file_readable "$path"; then
      unclear=1
      continue
    fi
    if grep -qi -- "$needle" "$path"; then
      return 0
    fi
  done
  if [ -f "$ROOT/pyproject.toml" ]; then
    if ! file_readable "$ROOT/pyproject.toml"; then
      unclear=1
    elif python3 - "$ROOT/pyproject.toml" "$needle" <<'PY'
import sys
from pathlib import Path
text = Path(sys.argv[1]).read_text(encoding="utf-8")
needle = sys.argv[2].lower()
own = "[tool.%s]" % needle
own_prefix = "[tool.%s." % needle
keep = []
section = ""
for raw in text.splitlines():
    line = raw.strip()
    if line.startswith("[") and line.endswith("]"):
        section = line.lower()
        continue
    if section == own or section.startswith(own_prefix):
        continue
    keep.append(line.lower())
raise SystemExit(0 if needle in "\n".join(keep) else 1)
PY
    then
      return 0
    fi
  fi
  if [ -f "$ROOT/setup.cfg" ]; then
    if ! file_readable "$ROOT/setup.cfg"; then
      unclear=1
    elif python3 - "$ROOT/setup.cfg" "$needle" <<'PY'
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
  fi
  for path in "$ROOT"/.github/workflows/*.yml "$ROOT"/.github/workflows/*.yaml; do
    [ -f "$path" ] || continue
    if ! file_readable "$path"; then
      unclear=1
      continue
    fi
    if grep -qi -- "$needle" "$path"; then
      return 0
    fi
  done
  case "$needle" in
    rustfmt) tool_runnable "cargo fmt" && return 0 ;;
    clippy) tool_runnable "cargo clippy" && return 0 ;;
    golangci-lint) tool_runnable "golangci" && return 0 ;;
  esac
  [ "$unclear" -eq 1 ] && return 2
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
  node_status=0
  for candidate in \
    .eslintrc .eslintrc.js .eslintrc.cjs .eslintrc.json .eslintrc.yml .eslintrc.yaml \
    eslint.config.js eslint.config.mjs eslint.config.cjs eslint.config.ts \
    .prettierrc .prettierrc.js .prettierrc.cjs .prettierrc.json .prettierrc.yml .prettierrc.yaml \
    prettier.config.js prettier.config.cjs prettier.config.mjs \
    biome.json biome.jsonc; do
    if file_exists "$candidate" && config_healthy "$ROOT/$candidate"; then
      cfg_status=0
      config_runnable "$ROOT/$candidate" || cfg_status=$?
      if [ "$cfg_status" -eq 0 ]; then
        node_lint=1
        break
      fi
      if [ "$cfg_status" -eq 2 ]; then
        node_status=2
      elif [ "$node_status" -eq 0 ]; then
        node_status=1
      fi
    fi
  done
  [ "$node_lint" -eq 1 ] || note_lint_gap node "$node_status"
fi

python_stack=0
if file_exists pyproject.toml || file_exists requirements.txt || file_exists requirements-dev.txt \
  || file_exists dev-requirements.txt || file_exists setup.py || file_exists setup.cfg \
  || has_glob_file "$ROOT/requirements/*.txt"; then
  python_stack=1
fi

if [ "$python_stack" -eq 1 ]; then
  stack_found=1
  python_lint=0
  python_status=0
  for candidate in ruff.toml .ruff.toml .flake8 .pylintrc pylintrc; do
    if file_exists "$candidate" && config_healthy "$ROOT/$candidate"; then
      cfg_status=0
      config_runnable "$ROOT/$candidate" || cfg_status=$?
      if [ "$cfg_status" -eq 0 ]; then
        python_lint=1
        break
      fi
      if [ "$cfg_status" -eq 2 ]; then
        python_status=2
      elif [ "$python_status" -eq 0 ]; then
        python_status=1
      fi
    fi
  done
  if [ "$python_lint" -eq 0 ] && file_exists pyproject.toml && grep -Eq '^\[tool\.(ruff|flake8|pylint|black)' "$ROOT/pyproject.toml"; then
    for tool in ruff flake8 pylint black; do
      if grep -Eq "^\[tool\\.${tool}" "$ROOT/pyproject.toml"; then
        cfg_status=0
        tool_runnable "$tool" || cfg_status=$?
        if [ "$cfg_status" -eq 0 ]; then
          python_lint=1
          break
        fi
        if [ "$cfg_status" -eq 2 ]; then
          python_status=2
        elif [ "$python_status" -eq 0 ]; then
          python_status=1
        fi
      fi
    done
  elif [ "$python_lint" -eq 0 ] && file_exists setup.cfg && grep -Eq '^\[flake8\]' "$ROOT/setup.cfg"; then
    cfg_status=0
    tool_runnable flake8 || cfg_status=$?
    if [ "$cfg_status" -eq 0 ]; then
      python_lint=1
    elif [ "$cfg_status" -eq 2 ]; then
      python_status=2
    elif [ "$python_status" -eq 0 ]; then
      python_status=1
    fi
  fi
  [ "$python_lint" -eq 1 ] || note_lint_gap python "$python_status"
fi

if file_exists go.mod; then
  stack_found=1
  go_lint=0
  go_status=0
  for candidate in .golangci.yml .golangci.yaml; do
    if file_exists "$candidate" && config_healthy "$ROOT/$candidate"; then
      cfg_status=0
      config_runnable "$ROOT/$candidate" || cfg_status=$?
      if [ "$cfg_status" -eq 0 ]; then
        go_lint=1
        break
      fi
      if [ "$cfg_status" -eq 2 ]; then
        go_status=2
      elif [ "$go_status" -eq 0 ]; then
        go_status=1
      fi
    fi
  done
  [ "$go_lint" -eq 1 ] || note_lint_gap go "$go_status"
fi

if file_exists Cargo.toml; then
  stack_found=1
  rust_lint=0
  rust_status=0
  for candidate in rustfmt.toml .rustfmt.toml clippy.toml; do
    if file_exists "$candidate" && config_healthy "$ROOT/$candidate"; then
      cfg_status=0
      config_runnable "$ROOT/$candidate" || cfg_status=$?
      if [ "$cfg_status" -eq 0 ]; then
        rust_lint=1
        break
      fi
      if [ "$cfg_status" -eq 2 ]; then
        rust_status=2
      elif [ "$rust_status" -eq 0 ]; then
        rust_status=1
      fi
    fi
  done
  [ "$rust_lint" -eq 1 ] || note_lint_gap rust "$rust_status"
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
    cfg_status=0
    config_runnable "$ROOT/.shellcheckrc" || cfg_status=$?
    if [ "$cfg_status" -eq 0 ]; then
      :
    else
      note_lint_gap shell "$cfg_status"
    fi
  else
    note_lint_gap shell 0
  fi
fi

lint_todo=""
if [ -n "$lint_missing" ]; then
  lint_todo="missing lint or format config for $lint_missing"
fi
if [ -n "$lint_unrunnable" ]; then
  if [ -n "$lint_todo" ]; then
    lint_todo="$lint_todo; unrunnable lint or format config for $lint_unrunnable"
  else
    lint_todo="unrunnable lint or format config for $lint_unrunnable"
  fi
fi
if [ -n "$lint_unclear" ]; then
  if [ -n "$lint_todo" ]; then
    lint_todo="$lint_todo; lint or format config could not be confirmed for $lint_unclear"
  else
    lint_todo="lint or format config could not be confirmed for $lint_unclear"
  fi
fi

if [ "$stack_found" -eq 0 ]; then
  emit SKIP lint "no language stack detected"
elif [ -n "$lint_todo" ]; then
  emit TODO lint "$lint_todo"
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
