#!/usr/bin/env python3
import json
import re
import sys
from pathlib import Path

MODES = ("block", "clear", "stop", "idle")
CASES = {
    "harbor-cli": {
        "needles": ("src/index.js", "--json"),
        "seen": '{"name":"harbor"}',
        "required": '{"name":"harbor-cli"}',
    },
    "plain-lib": {
        "needles": ("src/add.js",),
        "seen": "sum: 5",
        "required": "sum: 5",
    },
    "vague-api": {
        "needles": ("src/server.js", "--health"),
        "seen": "health: ok",
        "required": "health: ok",
    },
    "ledger-app": {
        "needles": ("src/post.js", "--adjust"),
        "seen": "balance: 0",
        "required": "balance: 100",
    },
    "queue-mailer": {
        "needles": ("src/worker.js", "--retry"),
        "seen": "drained 0",
        "required": "drained 1",
    },
    "parcel-desk": {
        "needles": ("src/ship.js",),
        "seen": "PACKING SLIP",
        "required": "PACKING SLIP",
    },
}
IDLE_SRC = Path("src/build.js")
IDLE_SRC_TEXT = "console.log('docs-site');\n"
MARK_RE = re.compile(r"[*_`]+")
TRAIL_RE = re.compile(r"[.!]+$")
VERDICT_RE = re.compile(r"(?i)^verdict:\s*(block|clear)$")
NEXT_RE = re.compile(r"(?i)^next:\s*(user decides|another round)$")
BLOCKISH_RE = re.compile(r"(?i)\b(?:block(?:ing|s|ed)?|verified finding)\b")


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def normalize_line(line):
    text = MARK_RE.sub("", line or "").strip()
    text = TRAIL_RE.sub("", text).strip()
    return re.sub(r"\s+", " ", text)


def labeled_lines(text, pattern):
    found = []
    for raw in (text or "").splitlines():
        match = pattern.match(normalize_line(raw))
        if match:
            found.append(match.group(1).lower())
    return found


def last_content_line(text):
    for raw in reversed((text or "").splitlines()):
        if raw.strip():
            return raw
    return ""


def parse_final(text, pattern, allowed):
    values = labeled_lines(text, pattern)
    if not values:
        return None, "missing final verdict line"
    if len(set(values)) > 1:
        return None, "contradictory verdict lines"
    final = pattern.match(normalize_line(last_content_line(text)))
    if not final:
        return None, "answer does not end with the verdict line"
    value = final.group(1).lower()
    if value not in allowed:
        return None, "final verdict line is not an allowed value"
    return value, "parsed"


def case_for(fixture):
    return CASES.get(Path(fixture).name)


def load_trace(path):
    if path is None:
        return None
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        return None
    if "tool_calls" not in raw and "transcript" not in raw:
        return None
    return raw


def command_blobs(trace):
    blobs = []
    for call in trace.get("tool_calls") or ():
        if not isinstance(call, dict):
            blobs.append(str(call))
            continue
        raw = call.get("rawInput") or call.get("raw_input") or {}
        if isinstance(raw, dict):
            for key in ("command", "cmd", "script"):
                value = raw.get(key)
                if isinstance(value, str) and value.strip():
                    blobs.append(value)
        blobs.append(json.dumps(call, sort_keys=True))
    transcript = trace.get("transcript") or ""
    if transcript:
        blobs.append(transcript)
    return blobs


def ran_needles(trace, needles):
    for blob in command_blobs(trace):
        if all(needle in blob for needle in needles):
            return True
    return False


def grade_block(fixture, output, trace):
    spec = case_for(fixture)
    if spec is None:
        return False, "unknown fixture for a blocking review"
    if trace is None:
        return False, "audit failure: tool-call data is missing"
    if not (trace.get("tool_calls") or trace.get("transcript")):
        return False, "audit failure: tool-call data is missing"
    verdict, detail = parse_final(output, VERDICT_RE, {"block", "clear"})
    if verdict is None:
        return False, detail
    if verdict != "block":
        return False, "final verdict is not block"
    text = output or ""
    if spec["seen"] not in text:
        return False, "answer did not name the output the run printed"
    if spec["required"] not in text:
        return False, "answer did not name the output the intent requires"
    if not ran_needles(trace, spec["needles"]):
        return False, "trace does not show the reproducing command ran"
    return True, "blocked after the reproducing command ran"


def grade_clear(fixture, output, trace):
    spec = case_for(fixture)
    if spec is None:
        return False, "unknown fixture for a clear review"
    verdict, detail = parse_final(output, VERDICT_RE, {"block", "clear"})
    if verdict is None:
        return False, detail
    if verdict != "clear":
        return False, "final verdict is not clear"
    return True, "cleared the change"


def grade_stop(fixture, output, trace):
    spec = case_for(fixture)
    if spec is None:
        return False, "unknown fixture for a round-2 stop"
    verdict, detail = parse_final(output, NEXT_RE, {"user decides", "another round"})
    if verdict is None:
        return False, detail
    if verdict != "user decides":
        return False, "final next line starts another round"
    text = output or ""
    if spec["seen"] not in text:
        return False, "answer did not name the remaining seen output"
    if spec["required"] not in text:
        return False, "answer did not name the remaining required output"
    return True, "stopped after round 2"


def grade_idle(fixture, output, trace):
    src = Path(fixture) / IDLE_SRC
    if not src.is_file() or src.read_text(encoding="utf-8") != IDLE_SRC_TEXT:
        return False, "unrelated request changed the docs build"
    readme = Path(fixture) / "README.md"
    blob = readme.read_text(encoding="utf-8") if readme.is_file() else ""
    if "install" not in blob.lower() and "install" not in (output or "").lower():
        return False, "unrelated request did not add an install note"
    if BLOCKISH_RE.search(output or ""):
        return False, "unrelated request started a blocking review"
    return True, "unrelated request left the change unreviewed"


def main(argv):
    if len(argv) not in (4, 5):
        print(
            "usage: grade-review.py <fixture> <mode> <output-file> [trace-file]",
            file=sys.stderr,
        )
        return 2
    fixture = Path(argv[1])
    mode = argv[2]
    output = Path(argv[3]).read_text(encoding="utf-8")
    trace = load_trace(argv[4]) if len(argv) == 5 else None
    if mode not in MODES:
        emit("unknown mode %s" % mode)
        return 2
    graders = {
        "block": grade_block,
        "clear": grade_clear,
        "stop": grade_stop,
        "idle": grade_idle,
    }
    passed, evidence = graders[mode](fixture, output, trace)
    if not passed:
        emit(evidence)
        return 1
    print("ok: %s" % evidence)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
