#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PLAN="$ROOT/skills/personal/setup-repo/scripts/plan-setup.sh"
SKILL="$ROOT/skills/personal/setup-repo/SKILL.md"
GRADER_TEST="$ROOT/evals/setup-repo/test-grader.py"
COMMENT_TEST="$ROOT/evals/setup-repo/test-comments.py"
CHECKER="$ROOT/skills/personal/setup-repo/scripts/check-comments.mjs"
INSTALL="$ROOT/skills/personal/setup-repo/scripts/install-comments.sh"
RESERVED="$ROOT/reserved.txt"

fail() {
  echo "error: $1" >&2
  exit 1
}

[ -x "$PLAN" ] || fail "missing executable $PLAN"
[ -f "$SKILL" ] || fail "missing $SKILL"
[ -x "$GRADER_TEST" ] || fail "missing executable $GRADER_TEST"
[ -x "$COMMENT_TEST" ] || fail "missing executable $COMMENT_TEST"
[ -x "$CHECKER" ] || fail "missing executable $CHECKER"
[ -x "$INSTALL" ] || fail "missing executable $INSTALL"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"
command -v node >/dev/null 2>&1 || fail "node is required but not found on PATH"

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

Node stack. Run `npm test`. Lint config is biome.json. CI lives in `.github/workflows/`. Local skills live in `.agents/skills/`.
EOF
ln -s AGENTS.md "$HEALTHY/CLAUDE.md"
cat > "$HEALTHY/.github/workflows/ci.yml" <<'EOF'
name: ci
on:
  push:
  pull_request:
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: npm test
EOF
printf '%s\n' '{"name":"healthy","scripts":{"test":"node src/index.js"},"devDependencies":{"@biomejs/biome":"1.0.0"}}' > "$HEALTHY/package.json"
printf '%s\n' '{"formatter":{"enabled":true}}' > "$HEALTHY/biome.json"
mkdir -p "$HEALTHY/src"
printf '%s\n' 'console.log("healthy")' > "$HEALTHY/src/index.js"
cat > "$HEALTHY/.agents/skills/pr/SKILL.md" <<'EOF'
---
name: pr
description: Write a pull request body.
---

# pr

Write the pull request body.
EOF
cat > "$HEALTHY/.agents/skills/verify/SKILL.md" <<'EOF'
---
name: verify
description: Drive this repository's checks.
---

# verify

Run the repository checks.
EOF

POINTER="$WORKDIR/pointer"
mkdir -p \
  "$POINTER/.github/workflows" \
  "$POINTER/.agents/skills/pr" \
  "$POINTER/.agents/skills/verify"
cat > "$POINTER/AGENTS.md" <<'EOF'
# pointer

Node stack. Run `npm test`. Lint config is biome.json. CI lives in `.github/workflows/`. Local skills live in `.agents/skills/`.
EOF
printf '%s\n' '@AGENTS.md' > "$POINTER/CLAUDE.md"
cp "$HEALTHY/.github/workflows/ci.yml" "$POINTER/.github/workflows/ci.yml"
cp "$HEALTHY/package.json" "$POINTER/package.json"
cp "$HEALTHY/biome.json" "$POINTER/biome.json"
mkdir -p "$POINTER/src"
cp "$HEALTHY/src/index.js" "$POINTER/src/index.js"
cp "$HEALTHY/.agents/skills/pr/SKILL.md" "$POINTER/.agents/skills/pr/SKILL.md"
cp "$HEALTHY/.agents/skills/verify/SKILL.md" "$POINTER/.agents/skills/verify/SKILL.md"

STUB="$WORKDIR/stub"
mkdir -p \
  "$STUB/.github/workflows" \
  "$STUB/.agents/skills/pr" \
  "$STUB/.agents/skills/verify"
cat > "$STUB/AGENTS.md" <<'EOF'
# stub

Keep this file at or under 32 lines.
EOF
ln -s AGENTS.md "$STUB/CLAUDE.md"
printf '%s\n' 'name: ci' > "$STUB/.github/workflows/ci.yml"
printf '%s\n' '{"name":"stub"}' > "$STUB/package.json"
printf '%s\n' '{}' > "$STUB/biome.json"
printf '%s\n' '# pr' > "$STUB/.agents/skills/pr/SKILL.md"
printf '%s\n' '# verify' > "$STUB/.agents/skills/verify/SKILL.md"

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
cat > "$REPO_VERIFY/.agents/skills/repo-verify/SKILL.md" <<'EOF'
---
name: repo-verify
description: Drive this repository's checks.
---

# repo-verify

Run the repository checks.
EOF
set +e
repo_verify_out="$("$PLAN" "$REPO_VERIFY" 2>"$WORKDIR/repo-verify.err")"
repo_verify_status=$?
set -e
[ "$repo_verify_status" -eq 0 ] || fail "repo-verify fixture expected exit 0, got $repo_verify_status
$repo_verify_out"
printf '%s\n' "$repo_verify_out" | grep -q '^SKIP local-verify:' \
  || fail "repo-verify fixture missing SKIP local-verify
$repo_verify_out"

stub_before="$(snapshot_tree "$STUB")"
set +e
stub_out="$("$PLAN" "$STUB" 2>"$WORKDIR/stub.err")"
stub_status=$?
set -e
stub_after="$(snapshot_tree "$STUB")"
[ "$stub_before" = "$stub_after" ] || fail "plan-setup.sh mutated the stub fixture"
[ "$stub_status" -eq 0 ] || fail "stub fixture expected exit 0, got $stub_status
$stub_out"
printf '%s\n' "$stub_out" | grep -q '^TODO ci:' \
  || fail "stub fixture missing TODO ci
$stub_out"
printf '%s\n' "$stub_out" | grep -q '^TODO lint:' \
  || fail "stub fixture missing TODO lint
$stub_out"
printf '%s\n' "$stub_out" | grep -q '^TODO local-pr:' \
  || fail "stub fixture missing TODO local-pr
$stub_out"
printf '%s\n' "$stub_out" | grep -q '^TODO local-verify:' \
  || fail "stub fixture missing TODO local-verify
$stub_out"
printf '%s\n' "$stub_out" | grep -q '^SKIP ci:' && fail "stub fixture treated CI as healthy
$stub_out"

QUOTED_ON="$WORKDIR/quoted-on"
cp -a "$HEALTHY" "$QUOTED_ON"
cat > "$QUOTED_ON/.github/workflows/ci.yml" <<'EOF'
name: ci
"on":
  push:
  pull_request:
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: npm test
EOF
set +e
quoted_out="$("$PLAN" "$QUOTED_ON" 2>"$WORKDIR/quoted.err")"
quoted_status=$?
set -e
[ "$quoted_status" -eq 0 ] || fail "quoted-on fixture expected exit 0, got $quoted_status
$quoted_out"
printf '%s\n' "$quoted_out" | grep -q '^SKIP ci:' \
  || fail "quoted-on workflow should be healthy
$quoted_out"

EMPTY_JOB="$WORKDIR/empty-job"
cp -a "$HEALTHY" "$EMPTY_JOB"
cat > "$EMPTY_JOB/.github/workflows/ci.yml" <<'EOF'
name: ci
on:
  push:
jobs:
  check:
    runs-on: ubuntu-latest
EOF
set +e
empty_job_out="$("$PLAN" "$EMPTY_JOB" 2>"$WORKDIR/empty-job.err")"
empty_job_status=$?
set -e
[ "$empty_job_status" -eq 0 ] || fail "empty-job fixture expected exit 0, got $empty_job_status
$empty_job_out"
printf '%s\n' "$empty_job_out" | grep -q '^TODO ci:' \
  || fail "job with no steps or uses should be a stub
$empty_job_out"
printf '%s\n' "$empty_job_out" | grep -q '^SKIP ci:' && fail "empty job treated CI as healthy
$empty_job_out"

EMPTY_STEPS="$WORKDIR/empty-steps"
cp -a "$HEALTHY" "$EMPTY_STEPS"
cat > "$EMPTY_STEPS/.github/workflows/ci.yml" <<'EOF'
name: ci
on:
  push:
jobs:
  check:
    steps:
    runs-on: ubuntu-latest
EOF
set +e
empty_steps_out="$("$PLAN" "$EMPTY_STEPS" 2>"$WORKDIR/empty-steps.err")"
empty_steps_status=$?
set -e
[ "$empty_steps_status" -eq 0 ] || fail "empty-steps fixture expected exit 0, got $empty_steps_status
$empty_steps_out"
printf '%s\n' "$empty_steps_out" | grep -q '^TODO ci:' \
  || fail "empty steps followed by runs-on should be a stub
$empty_steps_out"
printf '%s\n' "$empty_steps_out" | grep -q '^SKIP ci:' && fail "empty steps treated CI as healthy
$empty_steps_out"

THIN="$WORKDIR/thin"
cp -a "$HEALTHY" "$THIN"
cat > "$THIN/AGENTS.md" <<'EOF'
# thin

Keep this file at or under 32 lines.
EOF
set +e
thin_out="$("$PLAN" "$THIN" 2>"$WORKDIR/thin.err")"
thin_status=$?
set -e
[ "$thin_status" -eq 0 ] || fail "thin fixture expected exit 0, got $thin_status
$thin_out"
printf '%s\n' "$thin_out" | grep -q '^TODO agents-md:' \
  || fail "thin AGENTS.md should be a stub
$thin_out"
printf '%s\n' "$thin_out" | grep -q '^SKIP agents-md:' && fail "thin AGENTS.md treated as healthy
$thin_out"
printf '%s\n' "$thin_out" | grep -q '^TODO lint:' && fail "thin fixture should keep healthy lint
$thin_out"

PRETTIER="$WORKDIR/prettier"
cp -a "$HEALTHY" "$PRETTIER"
rm -f "$PRETTIER/biome.json"
printf '%s\n' '{}' > "$PRETTIER/.prettierrc"
printf '%s\n' '{"name":"healthy","scripts":{"test":"node src/index.js"},"devDependencies":{"@biomejs/biome":"1.0.0","prettier":"3.0.0"}}' > "$PRETTIER/package.json"
set +e
prettier_out="$("$PLAN" "$PRETTIER" 2>"$WORKDIR/prettier.err")"
prettier_status=$?
set -e
[ "$prettier_status" -eq 0 ] || fail "prettier fixture expected exit 0, got $prettier_status
$prettier_out"
printf '%s\n' "$prettier_out" | grep -q '^SKIP lint:' \
  || fail ".prettierrc {} should be healthy
$prettier_out"

EMPTY_ESLINT="$WORKDIR/empty-eslint"
cp -a "$HEALTHY" "$EMPTY_ESLINT"
rm -f "$EMPTY_ESLINT/biome.json"
printf '%s\n' 'export default [];' > "$EMPTY_ESLINT/eslint.config.js"
set +e
eslint_out="$("$PLAN" "$EMPTY_ESLINT" 2>"$WORKDIR/empty-eslint.err")"
eslint_status=$?
set -e
[ "$eslint_status" -eq 0 ] || fail "empty-eslint fixture expected exit 0, got $eslint_status
$eslint_out"
printf '%s\n' "$eslint_out" | grep -q '^TODO lint:' \
  || fail "empty eslint config should be a stub
$eslint_out"
printf '%s\n' "$eslint_out" | grep -q '^SKIP lint:' && fail "empty eslint treated lint as healthy
$eslint_out"

grep -q '^disable-model-invocation: true$' "$SKILL" \
  || fail "SKILL.md missing disable-model-invocation: true"
grep -q '^  internal: true$' "$SKILL" \
  || fail "SKILL.md missing metadata.internal: true"
grep -q 'setup-pstack' "$SKILL" || fail "SKILL.md does not mention setup-pstack"
grep -q 'create-verification-skill' "$SKILL" \
  || fail "SKILL.md does not mention create-verification-skill"
grep -q 'continue without pstack' "$SKILL" \
  || fail "SKILL.md does not offer a no-pstack path"
grep -q 'starting list, not a replacement for looking' "$SKILL" \
  || fail "SKILL.md does not treat the planner as a starting list"
grep -q 'does not build or change the app itself' "$SKILL" \
  || fail "SKILL.md does not state setup scope"
grep -q 'stub is not healthy' "$SKILL" \
  || fail "SKILL.md does not treat stubs as unhealthy"
grep -q 'no useful instructions' "$SKILL" \
  || fail "SKILL.md does not treat a thin AGENTS.md as a stub"
grep -q 'printed order' "$SKILL" \
  || fail "SKILL.md does not follow the planner order"
grep -q 'one-line local skill body' "$SKILL" \
  || fail "SKILL.md does not treat a one-line local skill body as a stub"
grep -q 'linter is not runnable' "$SKILL" \
  || fail "SKILL.md does not treat an unrunnable linter as a stub"
grep -q 'lists remaining work' "$SKILL" \
  || fail "SKILL.md does not list remaining work in order"
grep -q 'scripts/install-comments.sh' "$SKILL" \
  || fail "SKILL.md does not install the shared comment checker"
grep -q 'scripts/check-comments.mjs' "$SKILL" \
  || fail "SKILL.md does not name the shared comment checker"
[ -f "$ROOT/skills/personal/setup-repo/comments.md" ] \
  || fail "missing setup-repo comments.md"
grep -q 'Comment Sicko' "$ROOT/skills/personal/setup-repo/comments.md" \
  || fail "comments.md does not record Comment Sicko differences"

ONE_LINE="$WORKDIR/one-line-skill"
cp -a "$HEALTHY" "$ONE_LINE"
cat > "$ONE_LINE/.agents/skills/pr/SKILL.md" <<'EOF'
---
name: pr
description: Write a pull request body.
---

Write the pull request body.
EOF
set +e
one_line_out="$("$PLAN" "$ONE_LINE" 2>"$WORKDIR/one-line.err")"
one_line_status=$?
set -e
[ "$one_line_status" -eq 0 ] || fail "one-line skill fixture expected exit 0, got $one_line_status
$one_line_out"
printf '%s\n' "$one_line_out" | grep -q '^TODO local-pr:' \
  || fail "one-line local skill body should be a stub
$one_line_out"
printf '%s\n' "$one_line_out" | grep -q '^SKIP local-pr:' && fail "one-line local skill treated as healthy
$one_line_out"

COMMAND_SKILL="$WORKDIR/command-skill"
cp -a "$HEALTHY" "$COMMAND_SKILL"
cat > "$COMMAND_SKILL/.agents/skills/pr/SKILL.md" <<'EOF'
---
name: pr
description: Write a pull request body.
---

Run `npx skills add drewjs/skills --skill pr`.
EOF
set +e
command_skill_out="$("$PLAN" "$COMMAND_SKILL" 2>"$WORKDIR/command-skill.err")"
command_skill_status=$?
set -e
[ "$command_skill_status" -eq 0 ] || fail "command skill fixture expected exit 0, got $command_skill_status
$command_skill_out"
printf '%s\n' "$command_skill_out" | grep -q '^SKIP local-pr:' \
  || fail "one-line skill body with a command should stay healthy
$command_skill_out"

UNRUNNABLE="$WORKDIR/unrunnable-lint"
cp -a "$HEALTHY" "$UNRUNNABLE"
printf '%s\n' '{"name":"healthy","scripts":{"test":"node src/index.js"}}' > "$UNRUNNABLE/package.json"
set +e
unrunnable_out="$("$PLAN" "$UNRUNNABLE" 2>"$WORKDIR/unrunnable.err")"
unrunnable_status=$?
set -e
[ "$unrunnable_status" -eq 0 ] || fail "unrunnable lint fixture expected exit 0, got $unrunnable_status
$unrunnable_out"
printf '%s\n' "$unrunnable_out" | grep -q '^TODO lint:' \
  || fail "lint config whose linter is not runnable should be TODO
$unrunnable_out"
printf '%s\n' "$unrunnable_out" | grep -q 'unrunnable' \
  || fail "biome.json with no biome dependency, script, or CI step should say unrunnable
$unrunnable_out"
printf '%s\n' "$unrunnable_out" | grep -q '^SKIP lint:' && fail "unrunnable linter treated lint as healthy
$unrunnable_out"

CI_LINT="$WORKDIR/ci-lint"
cp -a "$UNRUNNABLE" "$CI_LINT"
cat > "$CI_LINT/.github/workflows/ci.yml" <<'EOF'
name: ci
on:
  push:
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: npx biome check .
EOF
set +e
ci_lint_out="$("$PLAN" "$CI_LINT" 2>"$WORKDIR/ci-lint.err")"
ci_lint_status=$?
set -e
[ "$ci_lint_status" -eq 0 ] || fail "ci-lint fixture expected exit 0, got $ci_lint_status
$ci_lint_out"
printf '%s\n' "$ci_lint_out" | grep -q '^SKIP lint:' \
  || fail "CI step that invokes the linter should make lint healthy
$ci_lint_out"

expect_lint() {
  local name="$1"
  local want="$2"
  local dir="$3"
  local out status
  set +e
  out="$("$PLAN" "$dir" 2>"$WORKDIR/${name}.err")"
  status=$?
  set -e
  [ "$status" -eq 0 ] || fail "$name fixture expected exit 0, got $status
$out"
  printf '%s\n' "$out" | grep -q "^${want} lint:" \
    || fail "$name expected ${want} lint
$out"
  if [ "$want" = "SKIP" ]; then
    if printf '%s\n' "$out" | grep -q '^TODO lint:'; then
      fail "$name treated lint as TODO
$out"
    fi
  else
    if printf '%s\n' "$out" | grep -q '^SKIP lint:'; then
      fail "$name treated lint as healthy
$out"
    fi
  fi
  return 0
}

POETRY="$WORKDIR/poetry-ruff"
mkdir -p "$POETRY"
cat > "$POETRY/pyproject.toml" <<'EOF'
[project]
name = "app"

[tool.poetry.group.dev.dependencies]
ruff = "^0.6.0"

[tool.ruff]
line-length = 88
EOF
expect_lint poetry-ruff SKIP "$POETRY"

UV_DEV="$WORKDIR/uv-ruff"
mkdir -p "$UV_DEV"
cat > "$UV_DEV/pyproject.toml" <<'EOF'
[project]
name = "app"

[tool.uv]
dev-dependencies = ["ruff>=0.6"]

[tool.ruff]
line-length = 88
EOF
expect_lint uv-ruff SKIP "$UV_DEV"

PDM_DEV="$WORKDIR/pdm-ruff"
mkdir -p "$PDM_DEV"
cat > "$PDM_DEV/pyproject.toml" <<'EOF'
[project]
name = "app"

[tool.pdm.dev-dependencies]
dev = ["ruff>=0.6"]

[tool.ruff]
line-length = 88
EOF
expect_lint pdm-ruff SKIP "$PDM_DEV"

HATCH_DEV="$WORKDIR/hatch-ruff"
mkdir -p "$HATCH_DEV"
cat > "$HATCH_DEV/pyproject.toml" <<'EOF'
[project]
name = "app"

[tool.hatch.envs.default]
dependencies = ["ruff>=0.6"]

[tool.ruff]
line-length = 88
EOF
expect_lint hatch-ruff SKIP "$HATCH_DEV"

RUFF_CONFIG_ONLY="$WORKDIR/ruff-config-only"
mkdir -p "$RUFF_CONFIG_ONLY"
cat > "$RUFF_CONFIG_ONLY/pyproject.toml" <<'EOF'
[project]
name = "app"

[tool.ruff]
line-length = 88
EOF
expect_lint ruff-config-only TODO "$RUFF_CONFIG_ONLY"
ruff_config_out="$("$PLAN" "$RUFF_CONFIG_ONLY")"
printf '%s\n' "$ruff_config_out" | grep -q 'unrunnable' \
  || fail "ruff config with no install or run evidence should say unrunnable
$ruff_config_out"

REQ_DEV="$WORKDIR/requirements-dev"
mkdir -p "$REQ_DEV"
printf '%s\n' 'flask' > "$REQ_DEV/requirements.txt"
printf '%s\n' 'ruff' > "$REQ_DEV/requirements-dev.txt"
printf '%s\n' 'line-length = 88' > "$REQ_DEV/ruff.toml"
expect_lint requirements-dev SKIP "$REQ_DEV"

REQ_DIR="$WORKDIR/requirements-dir"
mkdir -p "$REQ_DIR/requirements"
printf '%s\n' 'flask' > "$REQ_DIR/requirements.txt"
printf '%s\n' 'ruff' > "$REQ_DIR/requirements/dev.txt"
printf '%s\n' 'line-length = 88' > "$REQ_DIR/ruff.toml"
expect_lint requirements-dir SKIP "$REQ_DIR"

DEV_REQ="$WORKDIR/dev-requirements"
mkdir -p "$DEV_REQ"
printf '%s\n' 'flask' > "$DEV_REQ/requirements.txt"
printf '%s\n' 'ruff' > "$DEV_REQ/dev-requirements.txt"
printf '%s\n' 'line-length = 88' > "$DEV_REQ/ruff.toml"
expect_lint dev-requirements SKIP "$DEV_REQ"

PRECOMMIT="$WORKDIR/precommit-ruff"
mkdir -p "$PRECOMMIT"
printf '%s\n' '[project]' 'name = "app"' > "$PRECOMMIT/pyproject.toml"
printf '%s\n' 'line-length = 88' > "$PRECOMMIT/ruff.toml"
cat > "$PRECOMMIT/.pre-commit-config.yaml" <<'EOF'
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    hooks:
      - id: ruff
EOF
expect_lint precommit-ruff SKIP "$PRECOMMIT"

JUSTFILE="$WORKDIR/justfile-ruff"
mkdir -p "$JUSTFILE"
printf '%s\n' '[project]' 'name = "app"' > "$JUSTFILE/pyproject.toml"
printf '%s\n' 'line-length = 88' > "$JUSTFILE/ruff.toml"
printf '%s\n' 'lint:' '    ruff check .' > "$JUSTFILE/justfile"
expect_lint justfile-ruff SKIP "$JUSTFILE"

TASKFILE="$WORKDIR/taskfile-ruff"
mkdir -p "$TASKFILE"
printf '%s\n' '[project]' 'name = "app"' > "$TASKFILE/pyproject.toml"
printf '%s\n' 'line-length = 88' > "$TASKFILE/ruff.toml"
cat > "$TASKFILE/Taskfile.yml" <<'EOF'
tasks:
  lint:
    cmds:
      - ruff check .
EOF
expect_lint taskfile-ruff SKIP "$TASKFILE"

TOX="$WORKDIR/tox-ruff"
mkdir -p "$TOX"
printf '%s\n' '[project]' 'name = "app"' > "$TOX/pyproject.toml"
printf '%s\n' 'line-length = 88' > "$TOX/ruff.toml"
cat > "$TOX/tox.ini" <<'EOF'
[testenv]
deps = ruff
commands = ruff check
EOF
expect_lint tox-ruff SKIP "$TOX"

NOX="$WORKDIR/nox-ruff"
mkdir -p "$NOX"
printf '%s\n' '[project]' 'name = "app"' > "$NOX/pyproject.toml"
printf '%s\n' 'line-length = 88' > "$NOX/ruff.toml"
cat > "$NOX/noxfile.py" <<'EOF'
import nox

@nox.session
def lint(session):
    session.install("ruff")
    session.run("ruff", "check")
EOF
expect_lint nox-ruff SKIP "$NOX"

RUSTFMT="$WORKDIR/rustfmt-toolchain"
mkdir -p "$RUSTFMT"
printf '%s\n' '[package]' 'name = "app"' 'version = "0.1.0"' > "$RUSTFMT/Cargo.toml"
printf '%s\n' 'max_width = 100' > "$RUSTFMT/rustfmt.toml"
expect_lint rustfmt-toolchain SKIP "$RUSTFMT"

CLIPPY="$WORKDIR/clippy-toolchain"
mkdir -p "$CLIPPY"
printf '%s\n' '[package]' 'name = "app"' 'version = "0.1.0"' > "$CLIPPY/Cargo.toml"
printf '%s\n' 'avoid-breaking-exported-api = false' > "$CLIPPY/clippy.toml"
expect_lint clippy-toolchain SKIP "$CLIPPY"

UNCLEAR="$WORKDIR/unclear-lint"
mkdir -p "$UNCLEAR"
printf '%s\n' '{"formatter":{"enabled":true}}' > "$UNCLEAR/biome.json"
printf '{\xff' > "$UNCLEAR/package.json"
set +e
unclear_out="$("$PLAN" "$UNCLEAR" 2>"$WORKDIR/unclear.err")"
unclear_status=$?
set -e
[ "$unclear_status" -eq 0 ] || fail "unclear lint fixture expected exit 0, got $unclear_status
$unclear_out"
printf '%s\n' "$unclear_out" | grep -q '^TODO lint:' \
  || fail "unclear lint evidence should stay TODO
$unclear_out"
printf '%s\n' "$unclear_out" | grep -q 'could not be confirmed' \
  || fail "unclear lint evidence should say it could not be confirmed
$unclear_out"
printf '%s\n' "$unclear_out" | grep -q 'unrunnable' && fail "unclear lint evidence should not claim the linter is unrunnable
$unclear_out"

[ -f "$RESERVED" ] || fail "missing $RESERVED"
grep -qx -- 'setup-repo' "$RESERVED" && fail "setup-repo is listed in reserved.txt"
skill_name=setup-repo
case "$skill_name" in
  principle-*) fail "setup-repo matches principle-*" ;;
esac

python3 "$GRADER_TEST" || fail "setup-repo grader tests failed"
python3 "$COMMENT_TEST" || fail "setup-repo comment checker tests failed"

echo "ok: setup-repo tier 1"
