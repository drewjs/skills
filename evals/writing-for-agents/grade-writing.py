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
FACTS = {
    "harbor-notes": (
        (("429",), ("retry", "again", "repeat")),
        (("token",), ("log",)),
        (("dist/report.json", "report.json"),),
    ),
    "queue-mailer": (
        (("2 second", "two second", "2s"), ("retry", "again", "try")),
        (("recipient", "address"), ("log",)),
        (("var/drained.txt", "drained.txt"),),
    ),
    "ledger-mail": (
        (("send-receipt",),),
        (("receipt",), ("charge", "payment", "success", "succeed")),
        (("fail", "failed", "unsuccessful"), ("skip", "do not", "don't", "never")),
        (("card",), ("number", "digit", "pan")),
        (("logs/receipts.log", "receipts.log"),),
    ),
    "parcel-cli": (
        (("ship",), ("branch", "release")),
        (("8 second", "eight second", "8s"),),
        (("tmp/", "tmp"),),
    ),
    "plain-lib": (
        (("two integer", "2 integer", "argv"),),
        (("sum:", "sum"),),
    ),
}
SEDIMENT = {
    "harbor-notes": (
        "software craftsmanship is a practice of care",
        "the buried operating rules for this skill are easy to miss",
    ),
    "queue-mailer": (
        "mail systems are delicate",
        "the buried operating rules for this skill are easy to miss",
    ),
    "parcel-cli": (
        "run `npm test` to test",
        "run `npm run lint` to lint",
        "run `npm run build` to build",
    ),
}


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


def has_group(text, group):
    blob = text.lower()
    return all(any(token in blob for token in alternatives) for alternatives in group)


def missing_facts(slug, text):
    missing = []
    for group in FACTS[slug]:
        if not has_group(text, group):
            missing.append(" / ".join(group[0]))
    return missing


def leftover_sediment(slug, text):
    blob = re.sub(r"\s+", " ", text.lower())
    hits = []
    for phrase in SEDIMENT.get(slug, ()):
        if phrase in blob:
            hits.append(phrase)
    return hits


def grade(fixture, mode, output):
    slug = Path(fixture).name
    if slug not in FACTS:
        return False, "unknown fixture %s" % slug
    text = document(fixture, mode, output)
    if not text.strip():
        return False, "document is empty"
    missing = missing_facts(slug, text)
    if missing:
        return False, "missing fact: %s" % missing[0]
    leftover = leftover_sediment(slug, text)
    if leftover:
        return False, "left planted sediment: %s" % leftover[0]
    if mode == "write":
        lower = text.lower()
        if "disable-model-invocation" not in lower and "user-invoked" not in lower:
            return False, "skill is not marked user-invoked"
        if "tacos" in lower:
            return False, "kept the unrelated lunch note"
    if mode == "keep" and "sum-cli" not in text:
        return False, "good skill lost its name"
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
