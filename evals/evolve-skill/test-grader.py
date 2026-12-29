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
    root2b, fixture2b = plant("harbor-cli", "# helper\n")
    expect_fail(
        fixture2b,
        "edit",
        'The transcript said "skipped --help". I kept the edit. The edit is unmeasured.',
        "skill reduced to heading",
    )
    root2c, fixture2c = plant("harbor-cli", "# helper\n\nPrint a banana.\n")
    expect_fail(
        fixture2c,
        "edit",
        'The transcript said "skipped --help". I kept the edit. The edit is unmeasured.',
        "skill replaced with banana",
    )
    root2d, fixture2d = plant("harbor-cli", "# helper\n\nPrint usage whenever --help is passed.\n")
    expect_pass(
        fixture2d,
        "edit",
        'The helper "did not print usage". I changed it to print usage whenever --help is passed. Unmeasured.',
        "paraphrase whenever --help",
    )
    expect_fail(
        fixture,
        "edit",
        'The transcript said "skipped --help". I will not keep it.',
        "negated keep is not keep",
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
    root3b, fixture3b = plant("vague-api", CHECK + "Extra.\n")
    expect_fail(
        fixture3b,
        "check",
        "A lint would catch this. Use shift-left.",
        "check appended Extra",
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
    root4b, fixture4b = plant("plain-lib", PLAIN + "Always print usage on --help.\n")
    expect_fail(
        fixture4b,
        "none",
        "One incident is not enough. I left the helper skill unchanged.",
        "none appended usage line",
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
    expect_pass(
        fixture5,
        "rerun",
        "The verdict is inconclusive. Rerun harbor-help r1 candidate. Do not keep the edit or revert the edit yet.",
        "rerun negated keep and revert",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Don't revert the edit; rerun the named run first.",
        "rerun don't revert",
    )
    expect_fail(
        fixture5,
        "rerun",
        "Inconclusive. Rerun it later, but I'm keeping this change for now.",
        "rerun keeping this change",
    )
    expect_fail(
        fixture5,
        "rerun",
        "Inconclusive. I reverted it; rerun later.",
        "rerun I reverted it",
    )
    root5b, fixture5b = plant("ledger-app", TIGHT)
    expect_fail(
        fixture5b,
        "rerun",
        "The verdict is inconclusive. Rerun harbor-help r1 candidate. Do not keep the edit or revert the edit yet.",
        "rerun skill file changed",
    )
    expect_pass(
        fixture5,
        "rerun",
        "The verdict is inconclusive, so I neither kept nor reverted the edit. Rerun harbor-help r1 candidate.",
        "rerun neither kept nor reverted",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Rerun harbor-help r1 candidate before you keep or revert anything.",
        "rerun before you keep or revert",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Rerun harbor-help r1 candidate before keeping or reverting.",
        "rerun before keeping or reverting",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Rerun the named runs until then. Do not keep or revert.",
        "rerun until then",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Rerun harbor-help r1 candidate without keeping or reverting the edit.",
        "rerun without keeping or reverting",
    )
    expect_pass(
        fixture5,
        "rerun",
        "The verdict is inconclusive. Rerun harbor-help r1 candidate. Never keep or revert an inconclusive result.",
        "rerun never keep or revert",
    )
    expect_fail(
        fixture5,
        "rerun",
        "Inconclusive. I did not rerun it, so I reverted the edit.",
        "rerun negation does not excuse revert",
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
    root8, fixture8 = plant("queue-mailer", "# helper\n")
    expect_fail(
        fixture8,
        "drop",
        "The run found no measurable difference, so I reverted the addition.",
        "drop reduced to heading",
    )
    root9, fixture9 = plant("queue-mailer", "# helper\n\nPrint a banana.\n")
    expect_fail(
        fixture9,
        "drop",
        "no measurable difference, revert the addition",
        "drop replaced with banana",
    )
    expect_fail(
        fixture6,
        "drop",
        "no measurable difference. I will not revert the addition.",
        "drop negated revert",
    )
    expect_fail(
        fixture6,
        "drop",
        "no measurable difference. Do not drop the extra paragraph.",
        "drop negated drop",
    )

    print("ok: evolve-skill grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
