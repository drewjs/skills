#!/usr/bin/env python3
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "scripts" / "check-ask-drew.py"
CATALOG = ROOT / "skills" / "engineering" / "ask-drew" / "references" / "catalog.md"
PSTACK = ROOT / "skills" / "engineering" / "ask-drew" / "references" / "pstack.md"
ROUTING = ROOT / "skills" / "engineering" / "ask-drew" / "references" / "routing.md"
FACTS = ROOT / "skills" / "engineering" / "ask-drew" / "references" / "facts.md"
SKILL = ROOT / "skills" / "engineering" / "ask-drew" / "SKILL.md"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def run_check():
    proc = subprocess.run(
        [sys.executable, str(CHECK)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(ROOT),
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def with_restore(path, mutator, needle):
    original = path.read_text()
    try:
        path.write_text(mutator(original))
        code, out = run_check()
        if code == 0:
            fail("checker passed after mutating %s" % path.name)
        if needle not in out:
            fail("checker missed %s after mutating %s: %s" % (needle, path.name, out))
    finally:
        path.write_text(original)


def main():
    code, out = run_check()
    if code != 0:
        fail("checker failed on the real tree: %s" % out)
    with_restore(CATALOG, lambda text: text + "\nstale\n", "catalog")
    with_restore(
        SKILL,
        lambda text: text.replace(
            "Read a target `SKILL.md` only when that listing already showed it and the question needs more detail.",
            "Read the target `SKILL.md` before you describe that skill.",
        ),
        "target file that may be missing",
    )
    with_restore(
        ROUTING,
        lambda text: text.replace(
            "Read that skill's `SKILL.md` only when it is already in an installed skill directory and the question needs more detail.",
            "Read that skill's `SKILL.md` before you describe it.",
        ),
        "target file that may be missing",
    )
    with_restore(
        FACTS,
        lambda text: text.replace("## project-goals\n", "## gone-goals\n"),
        "missing entry for catalog skill `project-goals`",
    )
    with_restore(ROUTING, lambda text: text + "\n- `not-a-skill`\n", "unknown skill name")
    with_restore(
        ROUTING,
        lambda text: text + "\n[missing](does-not-exist.md)\n",
        "broken link",
    )
    with_restore(
        PSTACK,
        lambda text: text + "\n- `not-in-reserved`\n",
        "absent from reserved.txt",
    )
    plugin_dir = ROOT / ".claude-plugin"
    try:
        plugin_dir.mkdir()
        (plugin_dir / "plugin.json").write_text("{}\n")
        code, out = run_check()
        if code == 0:
            fail("checker passed after restoring .claude-plugin")
        if ".claude-plugin" not in out:
            fail("checker missed .claude-plugin: %s" % out)
    finally:
        if plugin_dir.exists():
            shutil.rmtree(plugin_dir)
    print("ok: ask-drew checker tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
