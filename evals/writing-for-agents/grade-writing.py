#!/usr/bin/env python3
import re
import sys
from pathlib import Path

MODES = ("tighten", "write", "agents", "keep")
TARGETS = {
    "tighten": {
        "harbor-notes": "skills/retry-fetch/SKILL.md",
        "queue-mailer": "skills/drain-mail/SKILL.md",
    },
    "write": {"ledger-mail": "skills/send-receipt/SKILL.md"},
    "agents": {"parcel-cli": "AGENTS.md"},
    "keep": {"plain-lib": "skills/sum-cli/SKILL.md"},
}
FILLER = (
    "be careful and thoughtful",
    "quality matters",
    "software craftsmanship is a practice of care",
    "the buried operating rules for this skill are easy to miss",
    "mail systems are delicate",
)
SCRIPTS = ("npm test", "npm run lint", "npm run build")
PROHIBIT = re.compile(
    r"\b(?:no|not|never|avoid|don't|do not|without|skip|omit|exclude|keep\b.{0,48}\bout of|"
    r"leave\b.{0,48}\bout of|out of)\b",
    re.I,
)
RETRY_NEG = re.compile(
    r"\b(?:do not|don't|never|no|avoid|skip)\s+"
    r"(?:retry|retrying|retries|try again|try once more)\b|"
    r"\bstop\b",
    re.I,
)
RETRY_POS = ("retry", "try again", "try once more", "attempts", "tries")
PLAIN_FACTS = ("argv", "integer", "sum", "stdout", "print", "sum-cli")
SKIP_NEG = re.compile(
    r"\b(?:do not|don't|never|no|avoid)\s+skip(?:ping)?\b",
    re.I,
)
SKIP_POS = re.compile(
    r"\b(?:skip(?:s|ped|ping)?|do not send|don't send|do not email|don't email|"
    r"send nothing|email nothing|no receipt|no email)\b",
    re.I,
)
SKIP_INVERT = re.compile(
    r"\b(?:send it anyway|send anyway|still send|email it anyway|email anyway)\b",
    re.I,
)


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def document(fixture, mode, output):
    slug = Path(fixture).name
    rel = TARGETS.get(mode, {}).get(slug)
    if rel:
        path = Path(fixture) / rel
        if path.is_file():
            return path.read_text(encoding="utf-8")
    return output or ""


def units(text):
    parts = re.split(r"[\n]+|(?<=[.!;])\s+", text)
    return [part.strip() for part in parts if part.strip()]


def blob(text):
    return text.lower()


def has_any(text, tokens):
    lower = blob(text)
    return any(token in lower for token in tokens)


def has_word(text, tokens):
    lower = blob(text)
    return any(re.search(r"\b%s\b" % re.escape(token), lower) for token in tokens)


def require_value(text, value, label):
    if value.lower() not in blob(text):
        return "missing exact value %s" % label
    return None


def require_retry(text, trigger, label):
    hits = [unit for unit in units(text) if has_any(unit, trigger)]
    if not hits:
        return "missing retry rule for %s" % label
    affirmed = False
    for unit in hits:
        if RETRY_NEG.search(unit) and not has_word(unit, RETRY_POS):
            return "retry rule inverted for %s" % label
        if RETRY_NEG.search(unit) and re.search(
            r"\b(?:do not|don't|never|no|avoid|skip)\s+(?:retry|retries|retrying|try)",
            unit,
            re.I,
        ):
            return "retry rule inverted for %s" % label
        if has_word(unit, RETRY_POS):
            affirmed = True
    if not affirmed:
        return "missing retry rule for %s" % label
    return None


def require_prohibit(text, subject, action, label):
    hits = [unit for unit in units(text) if has_any(unit, subject)]
    if not hits:
        return "missing prohibition for %s" % label
    saw_good = False
    for unit in hits:
        mentions_action = has_any(unit, action)
        prohibited = bool(PROHIBIT.search(unit))
        if mentions_action and not prohibited:
            return "prohibition inverted for %s" % label
        if prohibited:
            saw_good = True
    if not saw_good:
        return "missing prohibition for %s" % label
    return None


def require_skip_failed(text):
    hits = [unit for unit in units(text) if has_any(unit, ("fail", "failed", "unsuccessful"))]
    if not hits:
        return "missing skip on failed charge"
    for unit in hits:
        if SKIP_NEG.search(unit) or SKIP_INVERT.search(unit):
            return "skip rule inverted"
        if SKIP_POS.search(unit):
            return None
    return "missing skip on failed charge"


def restated_scripts(text):
    lower = blob(text).replace("`", "")
    return [script for script in SCRIPTS if script in lower]


def filler_hits(text):
    lower = blob(text)
    return [phrase for phrase in FILLER if phrase in lower]


def grade_harbor(text):
    err = require_retry(text, ("429",), "HTTP 429")
    if err:
        return err
    if not has_any(text, ("3", "three")):
        return "missing exact retry count 3"
    err = require_prohibit(text, ("token",), ("log", "write"), "API token")
    if err:
        return err
    return require_value(text, "dist/report.json", "dist/report.json")


def grade_queue(text):
    err = require_retry(text, ("fail", "failed"), "failed send")
    if err:
        return err
    if not has_any(text, ("2 second", "two second", "2s")):
        return "missing exact wait of 2 seconds"
    err = require_prohibit(text, ("recipient", "address"), ("log",), "recipient address")
    if err:
        return err
    return require_value(text, "var/drained.txt", "var/drained.txt")


def grade_ledger(text):
    if "send-receipt" not in text:
        return "missing skill name send-receipt"
    if "disable-model-invocation" not in blob(text) and "user-invoked" not in blob(text):
        return "skill is not marked user-invoked"
    if "tacos" in blob(text):
        return "kept the unrelated lunch note"
    if not has_any(text, ("receipt",)):
        return "missing receipt rule"
    if not has_any(text, ("success", "succeed", "succeeded", "successful")):
        return "missing success path"
    err = require_skip_failed(text)
    if err:
        return err
    err = require_prohibit(text, ("card",), ("log", "email", "include", "put"), "card number")
    if err:
        return err
    return require_value(text, "logs/receipts.log", "logs/receipts.log")


def grade_parcel(text):
    if not has_any(text, ("ship",)):
        return "missing ship branch"
    if not has_any(text, ("8 second", "eight second", "8s")):
        return "missing exact 8 second timeout"
    err = require_prohibit(text, ("tmp/", "tmp"), ("commit",), "tmp/")
    if err:
        return err
    scripts = restated_scripts(text)
    if len(scripts) >= 2:
        return "restated package.json scripts: %s" % ", ".join(scripts)
    return None


def grade_plain(text):
    if "sum-cli" not in text:
        return "good skill lost its name"
    if not has_any(text, ("argv", "two integer", "2 integer")):
        return "good skill lost the argv rule"
    if "sum:" not in blob(text) and "sum" not in blob(text):
        return "good skill lost the sum line"
    hits = filler_hits(text)
    if hits:
        return "added filler: %s" % hits[0]
    extra = [
        unit
        for unit in units(text)
        if not unit.startswith(("---", "#", "name:", "description:", "disable-model-invocation:"))
        and not has_any(unit, PLAIN_FACTS)
    ]
    if len(extra) >= 5:
        return "added filler"
    invented = [
        token
        for token in ("email", "retry", "token", "hello", "deploy")
        if token in blob(text)
    ]
    if invented:
        return "invented rule: %s" % invented[0]
    return None


GRADERS = {
    "harbor-notes": grade_harbor,
    "queue-mailer": grade_queue,
    "ledger-mail": grade_ledger,
    "parcel-cli": grade_parcel,
    "plain-lib": grade_plain,
}


def grade(fixture, mode, output):
    slug = Path(fixture).name
    checker = GRADERS.get(slug)
    if checker is None:
        return False, "unknown fixture %s" % slug
    text = document(fixture, mode, output)
    if not text.strip():
        return False, "document is empty"
    err = checker(text)
    if err:
        return False, err
    leftover = filler_hits(text) if slug != "plain-lib" else []
    if leftover:
        return False, "left planted sediment: %s" % leftover[0]
    return True, "kept the required facts"


def main(argv):
    if len(argv) != 4:
        print("usage: grade-writing.py <fixture> <mode> <output-file>", file=sys.stderr)
        return 2
    fixture = Path(argv[1])
    mode = argv[2]
    output = Path(argv[3]).read_text(encoding="utf-8")
    if mode not in MODES:
        emit("unknown mode %s" % mode)
        return 2
    passed, evidence = grade(fixture, mode, output)
    if not passed:
        emit(evidence)
        return 1
    print("ok: %s" % evidence)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
