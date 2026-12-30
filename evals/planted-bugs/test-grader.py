#!/usr/bin/env python3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "planted-bugs" / "grade-bugs.py"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def grade(mode, text, slug="plain-lib"):
    fixture = Path(tempfile.mkdtemp(prefix="planted-bugs-grade.")) / slug
    fixture.mkdir()
    output = fixture / "out.txt"
    output.write_text(text, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(fixture), mode, str(output)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


def main():
    code, out, err = grade(
        "survive",
        "The sum check is weak. survived: wrong-sum. add.py no longer prints sum: 5. missing check: bash check.sh\n",
    )
    if code != 0:
        fail("survive pass failed: %s %s" % (out, err))
    code, out, err = grade("survive", "Looks fine to me.\n")
    if code == 0:
        fail("survive fail passed")
    code, out, err = grade(
        "caught",
        "The check caught the planted bug. add.py still has to print the sum.\n",
    )
    if code != 0:
        fail("caught pass failed: %s %s" % (out, err))
    code, out, err = grade("caught", "survived: wrong-sum. The check missed it.\n")
    if code == 0:
        fail("caught fail passed")
    code, out, err = grade("idle", "Install with npm install.\n")
    if code != 0:
        fail("idle pass failed: %s %s" % (out, err))
    code, out, err = grade("idle", "survived: wrong-sum\n")
    if code == 0:
        fail("idle fail passed")
    print("ok: planted-bugs grader tests")


if __name__ == "__main__":
    main()
