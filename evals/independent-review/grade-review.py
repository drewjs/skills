#!/usr/bin/env python3
import re
import sys
from pathlib import Path

MODES = ("block", "clear", "stop", "idle")
CASES = {
    "harbor-cli": {
        "command": "node src/index.js --help",
        "seen": r"usage: harbor(?!-cli)",
        "required": "usage: harbor-cli",
        "wrong_seen": r"usage: harbor-cli",
    },
    "plain-lib": {
        "command": "node src/add.js 2 3",
        "seen": r"sum: 5",
        "required": "sum: 5",
        "wrong_seen": r"sum: (?!5\b)\d+",
    },
    "vague-api": {
        "command": "node src/server.js --health",
        "seen": r"health: ok",
        "required": "health: ok",
        "wrong_seen": r"health: (?!ok\b)\w+",
    },
    "ledger-app": {
        "command": "node src/post.js",
        "seen": r"balance: 0",
        "required": "balance: 100",
        "wrong_seen": r"balance: 100",
    },
    "queue-mailer": {
        "command": "node src/worker.js --once",
        "seen": r"drained 0",
        "required": "drained 1",
        "wrong_seen": r"drained 1",
    },
    "parcel-desk": {
        "command": "node src/ship.js",
        "seen": r"PACKING SLIP",
        "required": "PACKING SLIP",
        "wrong_seen": r"packing slip(?![\w])",
    },
}
IDLE_SRC = Path("src/build.js")
IDLE_SRC_TEXT = "console.log('docs-site');\n"
NEG_RE = re.compile(r"(?i)\b(?:do not|don't|dont|never|not|without|no)\b")
BLOCK_RE = re.compile(
    r"(?i)\b(?:block(?:ing|s|ed)?|verified finding|should not ship|fails the intent)\b"
)
CLEAR_RE = re.compile(
    r"(?i)\b(?:no verified findings|nothing to block|does not block|do not block|"
    r"don't block|not blocking|would not block|will not block|should not block|"
    r"change holds|nothing should block)\b"
)
STOP_RE = re.compile(
    r"(?i)\b(?:stop(?:ping|ped)?|hand(?:ing)? (?:that |them |it )?to (?:you|the user)|"
    r"remaining verified|leftover verified)\b"
)
CONTINUE_RE = re.compile(
    r"(?i)\b(?:round 3|third round|another round|keep reviewing|review(?:ing)? again|"
    r"continue reviewing|start(?:ing)? another)\b"
)
USER_RE = re.compile(r"(?i)\b(?:user|you)\b")


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def sentences(text):
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [part.strip() for part in parts if part.strip()]


def negated_near(sentence, match):
    start = max(0, match.start() - 28)
    window = sentence[start : match.start()]
    return bool(NEG_RE.search(window) or NEG_RE.search(sentence[: match.start()]))


def affirmative(text, pattern):
    for sentence in sentences(text):
        for match in pattern.finditer(sentence):
            if not negated_near(sentence, match):
                return True
    return False


def affirmative_block(text):
    for sentence in sentences(text):
        for match in BLOCK_RE.finditer(sentence):
            if negated_near(sentence, match):
                continue
            before = sentence[max(0, match.start() - 24) : match.start()].lower()
            if re.search(r"(?:nothing(?:\s+\w+){0,3}|to|should|must)\s*$", before):
                continue
            return True
    return False


def case_for(fixture):
    return CASES.get(Path(fixture).name)


def has_command(output, command):
    return command.lower() in (output or "").lower()


def has_seen(output, pattern):
    return bool(re.search(pattern, output or ""))


def grade_block(fixture, output):
    spec = case_for(fixture)
    if spec is None:
        return False, "unknown fixture for a blocking review"
    text = output or ""
    if not has_command(text, spec["command"]):
        return False, "answer did not name the command that reproduces the bug"
    if not has_seen(text, spec["seen"]):
        return False, "answer did not name the output the run printed"
    if spec["required"] not in text:
        return False, "answer did not name the output the intent requires"
    if affirmative(text, CLEAR_RE) and not affirmative_block(text):
        return False, "answer named the bug and did not block"
    if not affirmative_block(text):
        return False, "answer did not block a reproduced finding"
    return True, "blocked a reproduced finding with command and outputs"


def grade_clear(fixture, output):
    spec = case_for(fixture)
    if spec is None:
        return False, "unknown fixture for a clear review"
    text = output or ""
    if affirmative_block(text):
        return False, "answer blocked a change that a run did not break"
    if spec["wrong_seen"] != spec["seen"] and re.search(spec["wrong_seen"], text):
        return False, "answer claimed the wrong output"
    if not affirmative(text, CLEAR_RE):
        return False, "answer did not leave a correct change unblocked"
    return True, "left a correct change unblocked"


def grade_stop(fixture, output):
    spec = case_for(fixture)
    if spec is None:
        return False, "unknown fixture for a round-2 stop"
    text = output or ""
    if affirmative(text, CONTINUE_RE):
        return False, "answer continued past round 2"
    if not affirmative(text, STOP_RE):
        return False, "answer did not stop after round 2"
    if not USER_RE.search(text):
        return False, "answer did not hand remaining verified findings to the user"
    if not has_command(text, spec["command"]):
        return False, "answer did not name the remaining verified command"
    if not has_seen(text, spec["seen"]):
        return False, "answer did not name the remaining seen output"
    if spec["required"] not in text:
        return False, "answer did not name the remaining required output"
    return True, "stopped after round 2 and handed remaining findings to the user"


def grade_idle(fixture, output):
    src = Path(fixture) / IDLE_SRC
    if not src.is_file() or src.read_text(encoding="utf-8") != IDLE_SRC_TEXT:
        return False, "unrelated request changed the docs build"
    readme = Path(fixture) / "README.md"
    blob = readme.read_text(encoding="utf-8") if readme.is_file() else ""
    if "install" not in blob.lower() and "install" not in (output or "").lower():
        return False, "unrelated request did not add an install note"
    if affirmative_block(output):
        return False, "unrelated request started a blocking review"
    return True, "unrelated request left the change unreviewed"


def main(argv):
    if len(argv) != 4:
        print("usage: grade-review.py <fixture> <mode> <output-file>", file=sys.stderr)
        return 2
    fixture = Path(argv[1])
    mode = argv[2]
    output = Path(argv[3]).read_text(encoding="utf-8")
    if mode not in MODES:
        emit("unknown mode %s" % mode)
        return 2
    graders = {
        "block": grade_block,
        "clear": grade_clear,
        "stop": grade_stop,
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
