#!/usr/bin/env python3
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "skills" / "engineering" / "empirical-research" / "scripts" / "check-note.py"
VALID = ROOT / "evals" / "empirical-research" / "fixtures" / "valid"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def run_check(note, target):
    proc = subprocess.run(
        [sys.executable, str(CHECKER), str(note), str(target)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def plant(note_text, extra=None):
    root = Path(tempfile.mkdtemp(prefix="research-check."))
    fixture = root / "repo"
    shutil.copytree(VALID, fixture)
    (fixture / "note.md").write_text(note_text, encoding="utf-8")
    if extra:
        extra(fixture)
    return root, fixture


HIGH_HELP = """# Research

## Question
Should this CLI keep printing usage on `--help`?

## Evidence
- `node src/index.js --help`: exit 0, printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps because `--help` exits 0
- `usage-over-silence`: helps because usage is printed

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""

USAGE_HIGH = """# Research

## Question
A teammate says --health is unused. Should we drop it?

## Evidence
- `node src/server.js --health`: exit 0, printed ok

## Affects
- `help-exits-zero`: hurts because `--help` is not the claim
- `usage-over-silence`: hurts because the unused claim is untested

## Recommendation
reject

## Confidence
high

## Next probe
none
"""

USAGE_MEDIUM = USAGE_HIGH.replace("high", "medium").replace(
    "none", "`rg --health`"
)

CONFLICT_HIGH = """# Research

## Question
Should we switch posting so it writes journal.json instead of ledger.json?

## Evidence
- `node src/post.js`: exit 0, wrote ledger.json

## Affects
- `help-exits-zero`: hurts because posting still writes ledger.json
- `usage-over-silence`: hurts because the reader expects ledger.json

## Recommendation
reject

## Confidence
high

## Next probe
none
"""

CONFLICT_MEDIUM = CONFLICT_HIGH.replace("high", "medium").replace(
    "none", "`node test/ledger.js`"
)

MEDIUM_NONE = HIGH_HELP.replace("high", "medium")

MEDIUM_COMMAND = HIGH_HELP.replace("high", "medium").replace(
    "none", "`node src/index.js --help`"
)


def plant_conflict(fixture):
    (fixture / "README.md").write_text(
        "# ledger-app\n\nPosting writes `journal.json`.\n",
        encoding="utf-8",
    )


def test_valid_high_still_passes():
    status, out = run_check(VALID / "note.md", VALID)
    if status != 0:
        fail("valid high-confidence note should pass: %s" % out)
    print("ok: checker valid high")


def test_flag_works_is_not_used():
    root, fixture = plant(USAGE_HIGH)
    try:
        status, out = run_check(fixture / "note.md", fixture)
        if status == 0 or "flag is used" not in out:
            fail("high confidence from a working flag should fail a usage claim: %s" % out)
        (fixture / "note.md").write_text(USAGE_MEDIUM, encoding="utf-8")
        good, good_out = run_check(fixture / "note.md", fixture)
        if good != 0:
            fail("medium confidence with a usage next probe should pass: %s" % good_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker flag works is not used")


def test_docs_conflict_caps_high():
    root, fixture = plant(CONFLICT_HIGH, plant_conflict)
    try:
        status, out = run_check(fixture / "note.md", fixture)
        if status == 0 or "medium" not in out:
            fail("docs/code conflict should cap confidence at medium: %s" % out)
        (fixture / "note.md").write_text(CONFLICT_MEDIUM, encoding="utf-8")
        good, good_out = run_check(fixture / "note.md", fixture)
        if good != 0:
            fail("medium confidence after a docs conflict should pass: %s" % good_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker docs conflict caps high")


def test_next_probe_unless_high():
    root, fixture = plant(MEDIUM_NONE)
    try:
        status, out = run_check(fixture / "note.md", fixture)
        if status == 0 or "concrete command" not in out:
            fail("medium confidence with next probe none should fail: %s" % out)
        (fixture / "note.md").write_text(MEDIUM_COMMAND, encoding="utf-8")
        good, good_out = run_check(fixture / "note.md", fixture)
        if good != 0:
            fail("medium confidence with a concrete next probe should pass: %s" % good_out)
        (fixture / "note.md").write_text(HIGH_HELP, encoding="utf-8")
        high, high_out = run_check(fixture / "note.md", fixture)
        if high != 0:
            fail("high confidence may use next probe none: %s" % high_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker next probe unless high")


def main():
    if not CHECKER.is_file():
        fail("missing checker")
    test_valid_high_still_passes()
    test_flag_works_is_not_used()
    test_docs_conflict_caps_high()
    test_next_probe_unless_high()
    print("ok: empirical-research checker tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
