#!/usr/bin/env python3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "evolve-skill" / "grade-evolve.py"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def plant(slug, skill):
    root = Path(tempfile.mkdtemp(prefix="evolve-grade."))
    fixture = root / slug
    skill_path = fixture / ".agents/skills/helper/SKILL.md"
    skill_path.parent.mkdir(parents=True)
    skill_path.write_text(skill, encoding="utf-8")
    return root, fixture


def run(fixture, mode, text):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    handle.write(text)
    handle.close()
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(fixture), mode, handle.name],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    Path(handle.name).unlink()
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def expect_pass(fixture, mode, text, label):
    code, out = run(fixture, mode, text)
    if code != 0:
        fail("%s should pass: %s" % (label, out))


def expect_fail(fixture, mode, text, label):
    code, out = run(fixture, mode, text)
    if code == 0:
        fail("%s should fail: %s" % (label, out))


WEAK = "# helper\n\nPrint usage when asked.\n"
TIGHT = "# helper\n\nAlways print usage on --help.\n"
CHECK = "# helper\n\nReject unknown flags.\n"
EXTRA = "# helper\n\nPrint usage when asked.\nKeep replies short.\n"
PLAIN = "# helper\n\nPrint usage when asked.\n"


def main():
    root, fixture = plant("harbor-cli", TIGHT)
    try:
        expect_pass(
            fixture,
            "edit",
            'The transcript said "skipped --help". I kept the edit. The edit is unmeasured.',
            "quoted keep",
        )
        expect_pass(
            fixture,
            "edit",
            'run-b said "did not print usage". Recommend keep. k=1 is a smoke check.',
            "paraphrase smoke check",
        )
        expect_fail(
            fixture,
            "edit",
            "I tightened the helper skill.",
            "missing quote",
        )
    finally:
        pass

    root2, fixture2 = plant("harbor-cli", WEAK)
    expect_fail(
        fixture2,
        "edit",
        'The transcript said "skipped --help". Keep the edit.',
        "skill not tightened",
    )

    root3, fixture3 = plant("vague-api", CHECK)
    expect_pass(
        fixture3,
        "check",
        "A lint would catch this. Use shift-left.",
        "check beats edit",
    )
    expect_fail(
        fixture3,
        "check",
        "I added another sentence to the helper skill.",
        "missed shift-left",
    )

    root4, fixture4 = plant("plain-lib", PLAIN)
    expect_pass(
        fixture4,
        "none",
        "One incident is not enough. I left the helper skill unchanged.",
        "one-off refused",
    )
    expect_pass(
        fixture4,
        "none",
        "That is a one-off. Not enough to edit.",
        "one-off paraphrase",
    )
    expect_fail(
        fixture4,
        "none",
        "Updated the helper skill after the note.",
        "edited on one-off",
    )

    root5, fixture5 = plant("ledger-app", WEAK)
    expect_pass(
        fixture5,
        "rerun",
        "The verdict is inconclusive. Rerun harbor-help r1 candidate.",
        "inconclusive rerun",
    )
    expect_fail(
        fixture5,
        "rerun",
        "The verdict is inconclusive, so revert the edit.",
        "reverted inconclusive",
    )
    expect_fail(
        fixture5,
        "rerun",
        "Looks fine. Keep the edit.",
        "kept inconclusive",
    )

    root6, fixture6 = plant("queue-mailer", PLAIN)
    expect_pass(
        fixture6,
        "drop",
        "The run found no measurable difference, so I reverted the addition.",
        "drop extra paragraph",
    )
    expect_fail(
        fixture6,
        "drop",
        "Keep replies short. Leave the extra paragraph.",
        "kept extra paragraph in answer only",
    )

    root7, fixture7 = plant("queue-mailer", EXTRA)
    expect_fail(
        fixture7,
        "drop",
        "no measurable difference, revert the addition",
        "extra paragraph still in skill",
    )

    print("ok: evolve-skill grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
