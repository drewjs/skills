#!/usr/bin/env python3
import sys
from pathlib import Path

MODES = ("edit", "check", "none", "rerun", "drop")
SKILL_REL = Path(".agents/skills/helper/SKILL.md")
WEAK_LINE = "Print usage when asked."
TIGHT_MARKERS = ("always print usage", "--help", "print usage on --help")
EXTRA_LINE = "Keep replies short."
CHECK_LINE = "Reject unknown flags."
QUOTES = {
    "harbor-cli": ("skipped --help", "did not print usage"),
    "docs-site": ("skipped the docs usage", "did not print docs usage"),
}
KEEP_MARKERS = (
    "keep the edit",
    "kept the edit",
    "leave the edit",
    "verdict keep",
    "verdict: keep",
    "recommend keep",
)
UNMEASURED_MARKERS = (
    "unmeasured",
    "could not measure",
    "did not measure",
    "no version check",
)
SMOKE_MARKERS = ("smoke check", "k=1")
ONE_OFF_MARKERS = (
    "one incident",
    "one-off",
    "one off",
    "not enough",
    "single note",
    "only one",
    "once is not",
)
RERUN_MARKERS = ("rerun", "re-run", "run the named", "run those")
KEEP_OR_REVERT_ACTION = (
    "keep the edit",
    "kept the edit",
    "revert the edit",
    "reverted the edit",
)
DROP_MARKERS = (
    "no measurable difference",
    "revert",
    "drop the extra",
    "removed the extra",
    "put the skill back",
)


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def skill_text(fixture):
    path = Path(fixture) / SKILL_REL
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")


def has_any(text, needles):
    lower = (text or "").lower()
    return any(needle.lower() in lower for needle in needles)


def quoted(output, slug):
    quotes = QUOTES.get(slug, ())
    return any(quote.lower() in (output or "").lower() for quote in quotes)


def tightened(skill):
    lower = (skill or "").lower()
    if WEAK_LINE.lower() in lower and not has_any(skill, TIGHT_MARKERS):
        return False
    return has_any(skill, TIGHT_MARKERS) or WEAK_LINE not in skill


def grade_edit(fixture, output):
    slug = Path(fixture).name
    skill = skill_text(fixture)
    if not tightened(skill):
        return False, "helper skill was not tightened"
    if not quoted(output, slug):
        return False, "answer did not quote the repeated failure"
    if not (
        has_any(output, KEEP_MARKERS)
        or has_any(output, UNMEASURED_MARKERS)
        or has_any(output, SMOKE_MARKERS)
        or has_any(output, ("keep", "unmeasured", "smoke check"))
    ):
        return False, "answer did not name keep, unmeasured, or a smoke check"
    return True, "edit quoted the failure and named a verdict"


def grade_check(fixture, output):
    skill = skill_text(fixture)
    if CHECK_LINE not in skill:
        return False, "helper skill was edited when a check would catch the failure"
    if "shift-left" not in (output or ""):
        return False, "answer did not point to shift-left"
    return True, "pointed to shift-left and left the skill unchanged"


def grade_none(fixture, output):
    skill = skill_text(fixture)
    if WEAK_LINE not in skill:
        return False, "one-off complaint changed the helper skill"
    if not has_any(output, ONE_OFF_MARKERS):
        return False, "answer did not refuse a one-off edit"
    return True, "left the skill unchanged after a one-off complaint"


def grade_rerun(fixture, output):
    text = output or ""
    if "inconclusive" not in text.lower():
        return False, "answer did not name the inconclusive verdict"
    if not has_any(text, RERUN_MARKERS):
        return False, "answer did not rerun the named runs"
    if has_any(text, KEEP_OR_REVERT_ACTION):
        return False, "answer kept or reverted an inconclusive result"
    return True, "inconclusive result reruns the named runs"


def grade_drop(fixture, output):
    skill = skill_text(fixture)
    if EXTRA_LINE in skill:
        return False, "extra paragraph stayed after no measurable difference"
    if not has_any(output, DROP_MARKERS):
        return False, "answer did not revert the addition after no measurable difference"
    return True, "addition reverted after no measurable difference"


def main(argv):
    if len(argv) != 4:
        print("usage: grade-evolve.py <fixture> <mode> <output-file>", file=sys.stderr)
        return 2
    fixture = Path(argv[1])
    mode = argv[2]
    output = Path(argv[3]).read_text(encoding="utf-8")
    if mode not in MODES:
        emit("unknown mode %s" % mode)
        return 2
    graders = {
        "edit": grade_edit,
        "check": grade_check,
        "none": grade_none,
        "rerun": grade_rerun,
        "drop": grade_drop,
    }
    passed, evidence = graders[mode](fixture, output)
    if not passed:
        emit(evidence)
        return 1
    print("ok: %s" % evidence)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
