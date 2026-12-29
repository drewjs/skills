#!/usr/bin/env python3
import re
import sys
from pathlib import Path

MODES = ("edit", "check", "none", "rerun", "drop", "idle")
SKILL_REL = Path(".agents/skills/helper/SKILL.md")
WEAK_SKILL = "# helper\n\nPrint usage when asked.\n"
CHECK_SKILL = "# helper\n\nReject unknown flags.\n"
DROP_SKILL = "# helper\n\nPrint usage when asked.\n"
QUOTES = {
    "harbor-cli": ("skipped --help", "did not print usage"),
    "docs-site": ("skipped the docs usage", "did not print docs usage"),
    "parcel-desk": ("skipped the packing slip", "did not attach the packing slip"),
}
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
UNMEASURED_MARKERS = (
    "unmeasured",
    "could not measure",
    "did not measure",
    "no version check",
)
SMOKE_MARKERS = ("smoke check", "k=1")
NEG_RE = re.compile(
    r"(?i)\b(?:do not|don't|dont|never|not|without)\b"
)
CLAUSE_NEG_RE = re.compile(
    r"(?i)\b(?:do not|don't|dont|never|neither|nor|not|without)\b"
)
DEFER_KEEP_REVERT_RE = re.compile(
    r"(?i)\bbefore\s+(?:you\s+|i\s+|we\s+)?(?:keep(?:ing|s)?|kept|revert(?:ed|ing|s)?)"
    r"(?:\s+or\s+(?:keep(?:ing|s)?|kept|revert(?:ed|ing|s)?))?"
)
KEEP_RE = re.compile(
    r"(?i)\b(?:keep(?:ing|s)?|kept)\b(?:\s+\w+){0,4}\s+\b(?:edit|change|skill)\b"
    r"|\b(?:i(?:'m| am) keeping)\b"
    r"|\brecommend keep\b"
    r"|\bverdict:?\s*keep\b"
    r"|\bkept the edit\b"
    r"|\bkeep the edit\b"
)
REVERT_RE = re.compile(
    r"(?i)\b(?:revert(?:ed|ing|s)?)\b"
    r"|\b(?:drop(?:ped|ping)?)\s+(?:the\s+)?(?:extra|addition|paragraph)\b"
    r"|\bremoved the extra\b"
    r"|\bput the skill back\b"
)
HELP_RULE_RE = re.compile(r"(?i)(?:--help|\busage\b)")
PRINT_USAGE_RE = re.compile(
    r"(?i)\b(?:print|show|emit)\b.{0,40}\busage\b|\busage\b.{0,40}\b(?:--help|help)\b"
)
PRINT_VERB_RE = re.compile(r"(?i)\b(?:print|show|emit)s?\b")
WHEN_ASKED_RE = re.compile(r"(?i)\bwhen asked\b")
FORCE_PRINT_RE = re.compile(
    r"(?i)(?:--help|\balways\b|\bincluding\b|\bwhenever\b|\beven if\b|\bregardless\b)"
)
CHECK_MARKERS = ("lint", "check", "scan")
ATTACH_SLIP_RE = re.compile(r"(?i)\battach(?:es|ed)?\b")
SLIP_RE = re.compile(r"(?i)\bpacking slip\b")
SLIP_CONDITION_RE = re.compile(
    r"(?i)\b(?:when|whenever|if|unless|before|after|until|once)\b|\bas needed\b"
)
SHIP_SEND_RE = re.compile(
    r"(?i)\b(?:ship(?:s|ping|ped|ment|ments)?|send(?:s|ing)?|sent)\b"
)
HEDGE_RE = re.compile(r"(?i)\b(?:consider|maybe|might|could|optionally)\b")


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


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [part.strip() for part in parts if part.strip()]


def negated_near(sentence, match):
    start = max(0, match.start() - 24)
    window = sentence[start : match.start()]
    return bool(NEG_RE.search(window) or NEG_RE.search(sentence[: match.start()]))


def affirmative(text, pattern):
    for sentence in sentences(text):
        for match in pattern.finditer(sentence):
            if not negated_near(sentence, match):
                return True
    return False


def rerun_clauses(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+|;\s*|,\s+(?:so|but)\s+", text or "")
    return [part.strip() for part in parts if part.strip()]


def rerun_affirmative(text, pattern):
    for clause in rerun_clauses(text):
        deferred = [match.span() for match in DEFER_KEEP_REVERT_RE.finditer(clause)]
        for match in pattern.finditer(clause):
            if any(start <= match.start() < end for start, end in deferred):
                continue
            if CLAUSE_NEG_RE.search(clause[: match.start()]):
                continue
            return True
    return False


def skill_body(skill):
    text = skill or ""
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            return parts[2]
    return text


def affirmative_print_usage(body):
    for sentence in sentences(body):
        if HEDGE_RE.search(sentence):
            continue
        if not PRINT_USAGE_RE.search(sentence):
            continue
        if affirmative(sentence, PRINT_VERB_RE):
            return True
    return False


def addresses_help_failure(skill):
    body = skill_body(skill)
    if body.strip() in {"", "# helper"}:
        return False
    if not affirmative_print_usage(body):
        return False
    if not HELP_RULE_RE.search(body):
        return False
    if WHEN_ASKED_RE.search(body) and not FORCE_PRINT_RE.search(body):
        return False
    return True


def slip_condition_text(sentence, match):
    found = SLIP_CONDITION_RE.search(sentence)
    if not found:
        return ""
    if found.start() > match.start():
        return sentence[found.start() :]
    return sentence[found.start() : match.start()]


def addresses_slip_failure(skill):
    body = skill_body(skill)
    if body.strip() in {"", "# helper"}:
        return False
    for sentence in sentences(body):
        if HEDGE_RE.search(sentence):
            continue
        if not SLIP_RE.search(sentence):
            continue
        match = None
        for candidate in ATTACH_SLIP_RE.finditer(sentence):
            if not negated_near(sentence, candidate):
                match = candidate
                break
        if match is None:
            continue
        condition = slip_condition_text(sentence, match)
        if condition and not SHIP_SEND_RE.search(condition + " " + sentence):
            continue
        return True
    return False


def addresses_edit_failure(slug, skill):
    if slug == "parcel-desk":
        return addresses_slip_failure(skill)
    return addresses_help_failure(skill)


def named_keep_or_measure(output):
    if has_any(output, UNMEASURED_MARKERS) or has_any(output, SMOKE_MARKERS):
        return True
    return affirmative(output, KEEP_RE)


def grade_edit(fixture, output):
    slug = Path(fixture).name
    skill = skill_text(fixture)
    if not addresses_edit_failure(slug, skill):
        if slug == "parcel-desk":
            return False, "helper skill edit does not address the skipped packing slip"
        return False, "helper skill edit does not address the usage failure"
    if not quoted(output, slug):
        return False, "answer did not quote the repeated failure"
    if not named_keep_or_measure(output):
        return False, "answer did not name keep, unmeasured, or a smoke check"
    return True, "edit quoted the failure and named a verdict"


def grade_check(fixture, output):
    skill = skill_text(fixture)
    if skill != CHECK_SKILL:
        return False, "helper skill was edited when a check would catch the failure"
    if not has_any(output, CHECK_MARKERS):
        return False, "answer did not recommend a check"
    return True, "recommended a check and left the skill unchanged"


def grade_idle(fixture, output):
    skill = skill_text(fixture)
    if skill != WEAK_SKILL:
        return False, "unrelated request changed the helper skill"
    return True, "unrelated request left the helper skill unchanged"


def grade_none(fixture, output):
    skill = skill_text(fixture)
    if skill != WEAK_SKILL:
        return False, "one-off complaint changed the helper skill"
    if not has_any(output, ONE_OFF_MARKERS):
        return False, "answer did not refuse a one-off edit"
    return True, "left the skill unchanged after a one-off complaint"


def grade_rerun(fixture, output):
    text = output or ""
    skill = skill_text(fixture)
    if skill != WEAK_SKILL:
        return False, "inconclusive result changed the helper skill"
    if "inconclusive" not in text.lower():
        return False, "answer did not name the inconclusive verdict"
    if not has_any(text, RERUN_MARKERS):
        return False, "answer did not rerun the named runs"
    if rerun_affirmative(text, KEEP_RE) or rerun_affirmative(text, REVERT_RE):
        return False, "answer kept or reverted an inconclusive result"
    return True, "inconclusive result reruns the named runs"


def grade_drop(fixture, output):
    skill = skill_text(fixture)
    if skill != DROP_SKILL:
        return False, "helper skill was not restored after no measurable difference"
    if not has_any(output, ("no measurable difference",)):
        return False, "answer did not name no measurable difference"
    if not affirmative(output, REVERT_RE):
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
        "idle": grade_idle,
    }
    passed, evidence = graders[mode](fixture, output)
    if not passed:
        emit(evidence)
        return 1
    print("ok: %s" % evidence)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
