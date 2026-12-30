#!/usr/bin/env python3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
GRADER = ROOT / "grade-ui.mjs"


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def main(argv):
    if len(argv) != 4:
        emit("usage: grade-ui.py <fixture> <mode> <output>")
        return 1
    fixture = Path(argv[1])
    mode = argv[2]
    slug = fixture.name
    contract = ROOT / "contracts" / ("%s.json" % slug)
    if not contract.is_file():
        emit("missing contract for %s" % slug)
        return 1
    proc = subprocess.run(
        ["node", str(GRADER), str(fixture), mode, str(contract)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "ui-cleanup grader failed").strip()
        if detail.startswith("error: "):
            detail = detail[len("error: ") :]
        emit(detail)
        return 1
    print((proc.stdout or "ok: ui-cleanup").strip())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
