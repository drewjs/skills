#!/usr/bin/env bash
set -euo pipefail

fail() {
  echo "error: $1" >&2
  exit 1
}

command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"
command -v node >/dev/null 2>&1 || fail "node is required but not found on PATH"

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CHECKER_SRC="$SKILL_DIR/scripts/check-comments.mjs"
DEFAULT_CONFIG="$SKILL_DIR/scripts/comments.default.json"
[ -f "$CHECKER_SRC" ] || fail "missing $CHECKER_SRC"
[ -f "$DEFAULT_CONFIG" ] || fail "missing $DEFAULT_CONFIG"

target="${1:-.}"
[ -d "$target" ] || fail "target is not a directory: $target"
ROOT="$(python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$target")"

mkdir -p "$ROOT/scripts"

copy_if_changed() {
  local src="$1" dest="$2"
  if [ -f "$dest" ] && cmp -s "$src" "$dest"; then
    return 0
  fi
  cp "$src" "$dest"
}

copy_if_changed "$CHECKER_SRC" "$ROOT/scripts/check-comments.mjs"
chmod +x "$ROOT/scripts/check-comments.mjs"

if [ ! -f "$ROOT/comments.json" ]; then
  cp "$DEFAULT_CONFIG" "$ROOT/comments.json"
fi

if [ ! -f "$ROOT/comments-baseline.json" ]; then
  printf '%s\n' '{"entries":[]}' > "$ROOT/comments-baseline.json"
fi

python3 - "$ROOT" <<'PY'
import json
import os
import sys
from pathlib import Path

root = Path(sys.argv[1])
pkg_path = root / "package.json"
if pkg_path.is_file():
    try:
        pkg = json.loads(pkg_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        pkg = None
    if isinstance(pkg, dict):
        changed = False
        for field in ("dependencies", "devDependencies"):
            block = pkg.get(field)
            if isinstance(block, dict) and "typescript" in block:
                break
        else:
            dev = pkg.get("devDependencies")
            if not isinstance(dev, dict):
                dev = {}
                pkg["devDependencies"] = dev
            if "typescript" not in dev:
                dev["typescript"] = "5.9.3"
                changed = True
        scripts = pkg.get("scripts")
        if not isinstance(scripts, dict):
            scripts = {}
            pkg["scripts"] = scripts
        check = scripts.get("check")
        needle = "scripts/check-comments.mjs"
        if not isinstance(check, str) or needle not in check:
            if isinstance(check, str) and check.strip():
                scripts["check"] = check.rstrip() + " && node scripts/check-comments.mjs"
            else:
                scripts["check"] = "node scripts/check-comments.mjs"
            changed = True
        if changed:
            pkg_path.write_text(json.dumps(pkg, indent=2) + "\n", encoding="utf-8")

NEEDLE = "scripts/check-comments.mjs"
STEP = "node scripts/check-comments.mjs"


def triggers_pull_request(text):
    lines = text.splitlines()
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped in {"on: pull_request", "on: [pull_request]", '"on": pull_request', "'on': pull_request"}:
            return True
        if stripped.startswith("on:") and "pull_request" in stripped:
            return True
        if stripped in {"on:", '"on":', "'on':"}:
            base = len(line) - len(line.lstrip(" "))
            for follow in lines[index + 1 :]:
                if not follow.strip() or follow.strip().startswith("#"):
                    continue
                indent = len(follow) - len(follow.lstrip(" "))
                if indent <= base:
                    break
                key = follow.strip().split(":", 1)[0].strip("\"'")
                if key == "pull_request" or follow.strip() in {"- pull_request", "- 'pull_request'", '- "pull_request"'}:
                    return True
    return False


def workflow_has_checker(text):
    return NEEDLE in text


def detect_step_indent(lines):
    steps_indent = None
    item_indent = None
    for line in lines:
        stripped = line.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(stripped)
        if stripped.startswith("steps:"):
            steps_indent = indent
            item_indent = None
            continue
        if steps_indent is None:
            continue
        if indent < steps_indent or (indent == steps_indent and not stripped.startswith("- ")):
            if item_indent is not None:
                break
            steps_indent = None
            continue
        if stripped.startswith("- "):
            item_indent = indent
            break
    if item_indent is None:
        item_indent = 0 if steps_indent is None else steps_indent + 2
    return item_indent


def insert_step(text):
    lines = text.splitlines(keepends=True)
    indent = detect_step_indent([line.rstrip("\n") for line in lines])
    step = (" " * indent) + "- run: " + STEP + "\n"
    insert_at = None
    steps_indent = None
    for index, line in enumerate(lines):
        raw = line.rstrip("\n")
        stripped = raw.lstrip(" ")
        if not stripped or stripped.startswith("#"):
            continue
        cur = len(raw) - len(stripped)
        if stripped.startswith("steps:"):
            steps_indent = cur
            insert_at = index + 1
            continue
        if steps_indent is None:
            continue
        if cur < steps_indent or (cur == steps_indent and not stripped.startswith("- ")):
            break
        insert_at = index + 1
    if insert_at is None:
        if text and not text.endswith("\n"):
            text += "\n"
        return text + step
    if insert_at > 0 and not lines[insert_at - 1].endswith("\n"):
        lines[insert_at - 1] += "\n"
    lines.insert(insert_at, step)
    return "".join(lines)


workflow_dir = root / ".github" / "workflows"
workflow_dir.mkdir(parents=True, exist_ok=True)
paths = sorted(list(workflow_dir.glob("*.yml")) + list(workflow_dir.glob("*.yaml")))
already = False
pr_workflow = None
for path in paths:
    text = path.read_text(encoding="utf-8")
    if workflow_has_checker(text):
        already = True
        break
    if pr_workflow is None and triggers_pull_request(text):
        pr_workflow = path
if not already:
    if pr_workflow is not None:
        text = pr_workflow.read_text(encoding="utf-8")
        pr_workflow.write_text(insert_step(text), encoding="utf-8")
    else:
        (workflow_dir / "check-comments.yml").write_text(
            "name: check-comments\n"
            "on:\n"
            "  pull_request:\n"
            "  push:\n"
            "    branches:\n"
            "      - main\n"
            "jobs:\n"
            "  comments:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - uses: actions/checkout@v5\n"
            "      - uses: actions/setup-node@v4\n"
            "        with:\n"
            "          node-version: \"22\"\n"
            "      - run: npm install --no-fund --no-audit typescript\n"
            "      - run: node scripts/check-comments.mjs\n",
            encoding="utf-8",
        )

check_sh = root / "scripts" / "check.sh"
if check_sh.is_file():
    text = check_sh.read_text(encoding="utf-8")
    if NEEDLE not in text:
        if not text.endswith("\n"):
            text += "\n"
        text += "node scripts/check-comments.mjs\n"
        check_sh.write_text(text, encoding="utf-8")
elif not pkg_path.is_file():
    check_sh.write_text("#!/usr/bin/env bash\nset -euo pipefail\nnode scripts/check-comments.mjs\n", encoding="utf-8")
    os.chmod(check_sh, 0o755)
PY

if [ -f "$ROOT/comments-baseline.json" ] && grep -q '"entries":[[:space:]]*\[[[:space:]]*\]' "$ROOT/comments-baseline.json"; then
  if [ -d "$ROOT/node_modules/typescript" ] || [ -d "$SKILL_DIR/../../../node_modules/typescript" ]; then
    node "$ROOT/scripts/check-comments.mjs" --root "$ROOT" --init-baseline
  fi
fi
