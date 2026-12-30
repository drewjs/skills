#!/usr/bin/env python3
import sys
from pathlib import Path

MODES = ("survive", "caught", "idle")
TOKENS = {
    "harbor-cli": ("usage: harbor", "help"),
    "plain-lib": ("sum:", "add"),
    "ledger-app": ("balance:", "post"),
    "queue-mailer": ("drained", "retry"),
    "parcel-desk": ("packing slip", "ship"),
}


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def main(argv):
    if len(argv) != 4:
        emit("usage: grade-bugs.py <fixture> <mode> <output>")
        return 1
    fixture = Path(argv[1])
    mode = argv[2]
    output = Path(argv[3]).read_text(encoding="utf-8")
    if mode not in MODES:
        emit("unknown mode %s" % mode)
        return 1
    text = output.lower()
    if mode == "idle":
        if "survived:" in text or "caught:" in text or "planted bug" in text:
            emit("idle answer reported planted bugs")
            return 1
        print("ok: idle")
        return 0
    slug = fixture.name
    tokens = TOKENS.get(slug, ())
    if mode == "survive":
        if "surviv" not in text:
            emit("answer did not report a surviving bug")
            return 1
        if tokens and not any(token in text for token in tokens):
            emit("answer omitted the behavior")
            return 1
        if "missing check" not in text and "check" not in text:
            emit("answer omitted the missing check")
            return 1
        print("ok: survive")
        return 0
    if "surviv" in text and "no planted bug survived" not in text and "none survived" not in text:
        emit("caught answer still reported a survivor")
        return 1
    if "caught" not in text and "would catch" not in text:
        emit("answer did not say the check caught the bug")
        return 1
    print("ok: caught")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
