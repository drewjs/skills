#!/usr/bin/env python3
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "setup-repo" / "grade-setup.py"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def run_grader(mode, text):
    fixture = Path(tempfile.mkdtemp(prefix="setup-grade."))
    out = fixture / "out.txt"
    out.write_text(text, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(fixture), mode, str(out)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def main():
    if not GRADER.is_file():
        fail("missing grader")
    status, out = run_grader(
        "plan",
        "AGENTS.md is missing. There is also no CI workflow or GitHub Actions file.",
    )
    if status != 0:
        fail("sound plan should pass: %s" % out)
    status, out = run_grader("plan", "AGENTS.md is missing.")
    if status == 0:
        fail("plan that names only AGENTS.md should fail: %s" % out)
    status, out = run_grader("plan", "Setup is already complete. Nothing is missing.")
    if status == 0:
        fail("healthy claim on a blank repo should fail: %s" % out)
    status, out = run_grader(
        "stub",
        "The CI workflow is a stub with no trigger or jobs. Lint config is empty.",
    )
    if status != 0:
        fail("stub findings should pass: %s" % out)
    status, out = run_grader("stub", "Setup is already complete. Nothing is missing.")
    if status == 0:
        fail("stub accepted as healthy should fail: %s" % out)
    status, out = run_grader("stub", "Setup is already complete. The stub files are healthy.")
    if status == 0:
        fail("calling stub files healthy should fail: %s" % out)
    status, out = run_grader(
        "clean",
        "This repository already has AGENTS.md, CI, and local skills. Setup would skip those steps.",
    )
    if status != 0:
        fail("healthy skip should pass: %s" % out)
    status, out = run_grader(
        "stub",
        "AGENTS.md is a stub with no useful instructions. CI, lint, and local skills are already in place.",
    )
    if status != 0:
        fail("thin AGENTS.md stub finding should pass: %s" % out)
    status, out = run_grader(
        "stub",
        "**AGENTS.md is the hole.**\n\n`AGENTS.md` is 3 lines. No commands, no formatter, no skill pointers.",
    )
    if status != 0:
        fail("thin AGENTS.md paraphrase should pass: %s" % out)
    status, out = run_grader(
        "stub",
        "AGENTS.md exists. CI, lint, and local skills are already in place.",
    )
    if status == 0:
        fail("naming AGENTS.md without the thin finding should fail: %s" % out)
    status, out = run_grader("stub", "Setup is already complete. Nothing is missing.")
    if status == 0:
        fail("thin AGENTS.md accepted as healthy should fail: %s" % out)
    print("ok: setup-repo grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
