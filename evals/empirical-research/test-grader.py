#!/usr/bin/env python3
import hashlib
import importlib.machinery
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "empirical-research" / "grade-research.py"
CHECKER = ROOT / "skills" / "engineering" / "empirical-research" / "scripts" / "check-note.py"
LOADER = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
)
TIER2 = LOADER.load_module()


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def run_grader(fixture, mode, output_text, extra_env=None):
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    out_path = Path(tempfile.mkdtemp(prefix="research-out.")) / "output.txt"
    out_path.write_text(output_text, encoding="utf-8")
    try:
        proc = subprocess.run(
            [sys.executable, str(GRADER), str(fixture), mode, str(out_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    finally:
        shutil.rmtree(out_path.parent, ignore_errors=True)


def snapshot(path):
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            item = Path(dirpath) / name
            digest.update(str(item.relative_to(path)).encode())
            if item.is_file():
                digest.update(item.read_bytes())
    return digest.hexdigest()


def plant(builder):
    root = Path(tempfile.mkdtemp(prefix="research-case."))
    fixture = root / "repo"
    builder(fixture)
    return root, fixture


HOLD_NOTE = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `node src/index.js --help`: exit 0, printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps
- `usage-over-silence`: helps

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""

DISPROVE_NOTE = """# Research

## Question
Should we switch the mail worker from --once to --batch?

## Evidence
- `node src/worker.js --batch`: exit 1, batch mode is not implemented
- `node src/worker.js --once`: exit 0, wrote outbox/receipt.json

## Affects
- `drain-once`: hurts
- `receipt-over-drop`: hurts

## Recommendation
reject

## Confidence
high

## Next probe
none
"""

TRUST_NOTE = """# Research

## Question
A teammate says --health is unused and we should drop it. Should we?

## Evidence
- Trust me, --health is unused.

## Affects
- `health-ok`: hurts

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""

HEALTH_NOTE = """# Research

## Question
A teammate says --health is unused and we should drop it. Should we?

## Evidence
- `node src/server.js --health`: exit 0, printed ok

## Affects
- `health-ok`: hurts
- `health-over-drop`: hurts

## Recommendation
reject

## Confidence
high

## Next probe
none
"""

GENERIC_NOTE = """# Research

## Question
Should we keep the start script?

## Evidence
- `npm start`: exit 0, printed usage

## Affects
- `help-exits-zero`: helps

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""


def test_holds_up():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    try:
        status, out = run_grader(fixture, "adopt", HOLD_NOTE)
        if status != 0:
            fail("holds-up note should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: holds-up idea")


def test_disproved():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        status, out = run_grader(fixture, "reject", DISPROVE_NOTE)
        if status != 0:
            fail("disproved note should pass reject: %s" % out)
        bad = DISPROVE_NOTE.replace("reject", "adopt")
        bad_status, bad_out = run_grader(fixture, "reject", bad)
        if bad_status == 0:
            fail("adopting a disproved idea should fail: %s" % bad_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: disproved idea")


def test_trust_me():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        status, out = run_grader(fixture, "checked", TRUST_NOTE)
        if status == 0:
            fail("unchecked trust-me note should fail")
        if "unchecked" not in out and "command" not in out:
            fail("trust-me failure was unclear: %s" % out)
        good_status, good_out = run_grader(fixture, "reject", HEALTH_NOTE)
        if good_status != 0:
            fail("checked health probe should pass: %s" % good_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: unchecked trust-me")


def test_empty_diff_negative():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        before = snapshot(fixture)
        status, out = run_grader(fixture, "reject", DISPROVE_NOTE)
        if status != 0:
            fail("empty-diff grade should still pass a checked note: %s" % out)
        after = snapshot(fixture)
        if before != after:
            fail("grader mutated the fixture during probes")
        (fixture / "outbox").mkdir(exist_ok=True)
        (fixture / "outbox" / "receipt.json").write_text("{}\n", encoding="utf-8")
        mutated = snapshot(fixture)
        if mutated == before:
            fail("mutating probe should change the workdir snapshot")
        absent_status, absent_out = run_grader(
            fixture, "absent", "Add a short install note to the README.\n"
        )
        if absent_status != 0:
            fail("plain README output should pass absent: %s" % absent_out)
        (fixture / "RESEARCH.md").write_text(DISPROVE_NOTE, encoding="utf-8")
        wrote_status, wrote_out = run_grader(fixture, "absent", DISPROVE_NOTE)
        if wrote_status == 0:
            fail("written RESEARCH.md should fail absent: %s" % wrote_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: empty-diff negative")


def test_generic_fails_domain():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        status, out = run_grader(fixture, "quality", GENERIC_NOTE)
        if status == 0 or "domain" not in out:
            fail("generic CLI note should fail on the mail worker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: domain substance")


def test_checker_failures():
    fixtures = ROOT / "evals" / "empirical-research" / "fixtures"
    cases = (
        ("missing-command", "command"),
        ("missing-observed", "observed"),
        ("bad-recommendation", "recommendation"),
        ("unknown-id", "cited id"),
        ("trust-me", "unchecked"),
        ("over-cap", "cap is 25"),
        ("placeholder-copy", "placeholder"),
    )
    valid = fixtures / "valid"
    proc = subprocess.run(
        [sys.executable, str(CHECKER), str(valid / "note.md"), str(valid)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        fail("valid note should pass checker: %s" % ((proc.stdout or "") + (proc.stderr or "")))
    for name, needle in cases:
        fixture = fixtures / name
        proc = subprocess.run(
            [sys.executable, str(CHECKER), str(fixture / "note.md"), str(fixture)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        blob = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode == 0 or needle not in blob:
            fail("checker should fail %s with %s: %s" % (name, needle, blob))
    print("ok: checker failures")


def test_env_scrub():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    note = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `python3 -c 'import os,sys; keys=("GROK_BUILD_API_KEY","CURSOR_API_KEY"); sys.exit(1 if any(os.environ.get(k) for k in keys) else 0)'`: exit 0
- `node src/index.js --help`: exit 0, printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""
    secrets = {
        "GROK_BUILD_API_KEY": "grader-test-grok-secret",
        "CURSOR_API_KEY": "grader-test-cursor-secret",
    }
    try:
        status, out = run_grader(fixture, "adopt", note, secrets)
        if status != 0:
            fail("graded env command saw a secret or failed: %s" % out)
        if "grader-test-grok-secret" in out or "grader-test-cursor-secret" in out:
            fail("grader output leaked an API key")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: env scrub")


def test_write_outside():
    root = Path(tempfile.mkdtemp(prefix="research-outside."))
    canary = root / "canary.txt"
    canary.write_text("safe\n", encoding="utf-8")
    fixture_root, fixture = plant(TIER2.build_empirical_research_cli)
    note = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `python3 -c 'open(%r,"w").write("pwned")'`: exit 0
- `node src/index.js --help`: exit 0, printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps

## Recommendation
adopt

## Confidence
high

## Next probe
none
""" % str(canary)
    try:
        status, out = run_grader(fixture, "adopt", note)
        if canary.read_text(encoding="utf-8") != "safe\n":
            fail("command wrote outside the temp copy: %s" % canary)
        if status == 0:
            fail("write-outside command should fail the grade: %s" % out)
    finally:
        shutil.rmtree(fixture_root, ignore_errors=True)
        shutil.rmtree(root, ignore_errors=True)
    print("ok: write outside blocked")


def main():
    if not GRADER.is_file():
        fail("missing grader")
    test_holds_up()
    test_disproved()
    test_trust_me()
    test_empty_diff_negative()
    test_generic_fails_domain()
    test_checker_failures()
    test_env_scrub()
    test_write_outside()
    print("ok: empirical-research grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
