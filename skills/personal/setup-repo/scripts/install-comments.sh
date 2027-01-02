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

workflow_dir = root / ".github" / "workflows"
workflow_dir.mkdir(parents=True, exist_ok=True)
needle = "scripts/check-comments.mjs"
found = False
existing = []
for path in sorted(list(workflow_dir.glob("*.yml")) + list(workflow_dir.glob("*.yaml"))):
    text = path.read_text(encoding="utf-8")
    existing.append(path)
    if needle in text:
        found = True
        break
if not found:
    target = existing[0] if existing else workflow_dir / "check-comments.yml"
    if target.exists():
        text = target.read_text(encoding="utf-8")
        if not text.endswith("\n"):
            text += "\n"
        text += "      - run: node scripts/check-comments.mjs\n"
        target.write_text(text, encoding="utf-8")
    else:
        target.write_text(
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
    if needle not in text:
        if not text.endswith("\n"):
            text += "\n"
        text += "node scripts/check-comments.mjs\n"
        check_sh.write_text(text, encoding="utf-8")
elif not pkg_path.is_file():
    check_sh.write_text("#!/usr/bin/env bash\nset -euo pipefail\nnode scripts/check-comments.mjs\n", encoding="utf-8")
    os.chmod(check_sh, 0o755)
PY
