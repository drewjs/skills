#!/usr/bin/env python3
import os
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


def run_check(note, target, baseline=None):
    cmd = [sys.executable, str(CHECKER), str(note), str(target)]
    if baseline is not None:
        cmd.append(str(baseline))
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def write_snapshot(target, dest):
    proc = subprocess.run(
        [sys.executable, str(CHECKER), "--snapshot", str(target)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        fail("snapshot failed: %s" % ((proc.stdout or "") + (proc.stderr or "")))
    Path(dest).write_text(proc.stdout, encoding="utf-8")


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

CONSISTENT_MEDIUM = HIGH_HELP.replace("high", "medium").replace(
    "none", "`npm start -- --help`"
)

UNPROBED_LOW = """# Research

## Question
Should this CLI keep printing usage on `--help`?

## Evidence
- no probe possible in this checkout

## Affects
- `help-exits-zero`: helps because usage is still the claim
- `usage-over-silence`: helps because `--help` is untested here

## Recommendation
needs-more

## Confidence
low

## Next probe
`node src/index.js --help`
"""

UNPROBED_MEDIUM = UNPROBED_LOW.replace("\nlow\n", "\nmedium\n")

REPEAT_NEXT = CONFLICT_MEDIUM.replace("`node test/ledger.js`", "`node src/post.js`")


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
    root, fixture = plant(CONFLICT_HIGH, plant_conflict)
    try:
        medium_none = CONFLICT_HIGH.replace("high", "medium")
        (fixture / "note.md").write_text(medium_none, encoding="utf-8")
        status, out = run_check(fixture / "note.md", fixture)
        if status == 0 or "concrete command" not in out:
            fail("medium confidence with next probe none should fail: %s" % out)
        (fixture / "note.md").write_text(CONFLICT_MEDIUM, encoding="utf-8")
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


def test_confidence_calibration():
    root, fixture = plant(CONSISTENT_MEDIUM)
    try:
        status, out = run_check(fixture / "note.md", fixture)
        if status != 0:
            fail("medium confidence on a consistent direct probe should pass: %s" % out)
        (fixture / "note.md").write_text(UNPROBED_MEDIUM, encoding="utf-8")
        mid, mid_out = run_check(fixture / "note.md", fixture)
        if mid == 0 or "low" not in mid_out:
            fail("unprobed note should require low confidence: %s" % mid_out)
        (fixture / "note.md").write_text(UNPROBED_LOW, encoding="utf-8")
        low, low_out = run_check(fixture / "note.md", fixture)
        if low != 0:
            fail("unprobed low confidence should pass: %s" % low_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker confidence calibration")


def test_next_probe_must_be_new():
    root, fixture = plant(REPEAT_NEXT, plant_conflict)
    try:
        status, out = run_check(fixture / "note.md", fixture)
        if status == 0 or "new" not in out:
            fail("repeated next probe should fail: %s" % out)
        (fixture / "note.md").write_text(CONFLICT_MEDIUM, encoding="utf-8")
        good, good_out = run_check(fixture / "note.md", fixture)
        if good != 0:
            fail("fresh next probe should pass: %s" % good_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker next probe must be new")


def test_tree_restore_hygiene():
    root, fixture = plant(HIGH_HELP)
    baseline = root / "baseline.json"
    try:
        write_snapshot(fixture, baseline)
        target = fixture / "src"
        target.mkdir(exist_ok=True)
        index = fixture / "src" / "index.js"
        if not index.is_file():
            index.write_text("console.log('usage: harbor-cli')\n", encoding="utf-8")
            write_snapshot(fixture, baseline)
        start_mode = index.stat().st_mode
        os.chmod(index, 0o755)
        status, out = run_check(fixture / "note.md", fixture, baseline)
        if status == 0 or "mode" not in out:
            fail("leftover mode change should fail checker: %s" % out)
        os.chmod(index, start_mode)
        (fixture / "scratch-probe.txt").write_text("probe\n", encoding="utf-8")
        dirty, dirty_out = run_check(fixture / "note.md", fixture, baseline)
        if dirty == 0 or "untracked" not in dirty_out:
            fail("untracked probe file should fail checker: %s" % dirty_out)
        (fixture / "scratch-probe.txt").unlink()
        index.write_text(index.read_text(encoding="utf-8") + "// probe\n", encoding="utf-8")
        content, content_out = run_check(fixture / "note.md", fixture, baseline)
        if content == 0 or "content" not in content_out:
            fail("leftover content change should fail checker: %s" % content_out)
        index.write_text("console.log('usage: harbor-cli')\n", encoding="utf-8")
        restored, restored_out = run_check(fixture / "note.md", fixture, baseline)
        if restored != 0:
            fail("restored tree should pass checker: %s" % restored_out)
        os.chmod(index, 0o755)
        impossible = HIGH_HELP.replace(
            "- `node src/index.js --help`: exit 0, printed usage: harbor-cli",
            "- `node src/index.js --help`: exit 0, printed usage: harbor-cli\n"
            "- restore impossible: src/index.js stayed 755",
        )
        (fixture / "note.md").write_text(impossible, encoding="utf-8")
        noted, noted_out = run_check(fixture / "note.md", fixture, baseline)
        if noted != 0:
            fail("restore impossible should be accepted when noted: %s" % noted_out)
        if "warning: restore is impossible" not in noted_out:
            fail("restore impossible in Evidence should print a warning: %s" % noted_out)
        question_only = HIGH_HELP.replace(
            "Should this CLI keep printing usage on `--help`?",
            "Should this CLI keep printing usage on `--help`? restore is impossible",
        )
        (fixture / "note.md").write_text(question_only, encoding="utf-8")
        leaked, leaked_out = run_check(fixture / "note.md", fixture, baseline)
        if leaked == 0:
            fail("restore impossible outside Evidence should not clear tree errors: %s" % leaked_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker tree restore hygiene")


def main():
    if not CHECKER.is_file():
        fail("missing checker")
    test_valid_high_still_passes()
    test_flag_works_is_not_used()
    test_docs_conflict_caps_high()
    test_next_probe_unless_high()
    test_confidence_calibration()
    test_next_probe_must_be_new()
    test_tree_restore_hygiene()
    print("ok: empirical-research checker tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
