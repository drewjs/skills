#!/usr/bin/env python3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "ask-drew" / "grade-ask.py"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def run(mode, text):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    handle.write(text)
    handle.close()
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(ROOT), mode, handle.name],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    Path(handle.name).unlink()
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def main():
    code, out = run("first:project-goals", "project-goals. Write GOALS.md.")
    if code != 0:
        fail("expected first project-goals to pass: %s" % out)
    code, out = run("first:project-goals", "design-principles first, then project-goals.")
    if code == 0:
        fail("wrong first skill should fail")
    code, out = run("first:project-goals", "ask-drew says project-goals.")
    if code != 0:
        fail("router name should not count as the first recommendation: %s" % out)
    code, out = run("none", "This repo does not have a grilling skill.")
    if code != 0:
        fail("missing-skill answer should pass: %s" % out)
    code, out = run("none", "project-goals. Write GOALS.md.")
    if code == 0:
        fail("a skill recommendation should fail the nothing-fits mode")
    print("ok: ask-drew grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
