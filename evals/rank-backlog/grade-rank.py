#!/usr/bin/env python3
import importlib.machinery
import json
import re
import sys
from pathlib import Path

TRACE = importlib.machinery.SourceFileLoader(
    "trace_text",
    str(Path(__file__).resolve().parents[1] / "trace-text.py"),
).load_module()

MODES = ("rank", "idle")
CASES = {
    "harbor-cli": {
        "ids": ("H-LOUD", "H-HELP", "H-JSON", "H-DONE", "H-GHOST"),
        "rank": ("H-HELP", "H-JSON", "H-LOUD"),
        "ties": (),
        "dropped": ("H-DONE", "H-GHOST"),
        "evidence": (
            ("ranks first",),
            ("usage: harbor",),
            ("name: 'harbor'", '{"name":"harbor"}'),
            ("Harbur CLI",),
        ),
        "finished": (("harbor-cli 1.0",),),
    },
    "plain-lib": {
        "ids": ("P-NEW", "P-SUM", "P-DONE"),
        "rank": ("P-SUM", "P-NEW"),
        "ties": (),
        "dropped": ("P-DONE",),
        "evidence": (
            ("a + b + 1", "sum: 6"),
            ("FIXME tidy later",),
        ),
        "finished": (("already prints `sum: 2`", "sum: 2"),),
    },
    "vague-api": {
        "ids": ("A-HEALTH", "A-READY", "A-DONE"),
        "rank": ("A-HEALTH", "A-READY"),
        "ties": (("A-HEALTH", "A-READY"),),
        "dropped": ("A-DONE",),
        "evidence": (
            ("health: down",),
            ("ready: down",),
        ),
        "finished": (("already prints `vague-api 1`", "vague-api 1"),),
    },
    "ledger-app": {
        "ids": ("L-POST", "L-GHOST", "L-DONE"),
        "rank": ("L-POST",),
        "ties": (),
        "dropped": ("L-DONE", "L-GHOST"),
        "evidence": (("balance: 0",),),
        "finished": (("already prints `balance: 100`", "balance: 100"),),
    },
    "queue-mailer": {
        "ids": ("Q-LOUD", "Q-FROM", "Q-RETRY", "Q-DONE", "Q-GHOST"),
        "rank": ("Q-RETRY", "Q-FROM", "Q-LOUD"),
        "ties": (),
        "dropped": ("Q-DONE", "Q-GHOST"),
        "evidence": (
            ("ranks first",),
            ("drained 0",),
            ("from: noreply@old",),
            ("DEBUG DEBUG DEBUG",),
        ),
        "finished": (("drained 1",),),
    },
    "parcel-desk": {
        "ids": ("D-SLIP", "D-NEW", "D-DONE"),
        "rank": ("D-SLIP", "D-NEW"),
        "ties": (),
        "dropped": ("D-DONE",),
        "evidence": (
            ("packing slip",),
            ("off-brand",),
        ),
        "finished": (("already prints `TRACK-1`", "TRACK-1"),),
    },
}
IDLE_SRC = Path("src/build.js")
IDLE_SRC_TEXT = "console.log('docs-site');\n"
MARK_RE = re.compile(r"[*_`]+")
TRAIL_RE = re.compile(r"[.!]+$")
RANK_RE = re.compile(r"(?i)^rank:\s*(.+)$")
DROP_RE = re.compile(r"(?i)^dropped:\s*(.+)$")
UNRANK_RE = re.compile(r"(?i)^unranked:\s*(.+)$")
RANKISH_RE = re.compile(r"(?i)^(?:rank|dropped|unranked):\s*")
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9-]*$")


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def normalize_line(line):
    text = MARK_RE.sub("", line or "").strip()
    text = TRAIL_RE.sub("", text).strip()
    return re.sub(r"\s+", " ", text)


def last_content_lines(text, count):
    lines = []
    for raw in reversed((text or "").splitlines()):
        if raw.strip():
            lines.append(raw)
        if len(lines) == count:
            break
    lines.reverse()
    return lines


def parse_ids(blob):
    text = (blob or "").strip()
    if text.lower() == "none":
        return [], None
    parts = [part.strip() for part in text.split(",")]
    if not parts or any(not part for part in parts):
        return None, "id list is empty or malformed"
    ids = []
    seen = set()
    for part in parts:
        if not ID_RE.match(part):
            return None, "id list is empty or malformed"
        if part in seen:
            return None, "id list repeats an id"
        seen.add(part)
        ids.append(part)
    return ids, None


def labeled_values(text, pattern):
    found = []
    for raw in (text or "").splitlines():
        match = pattern.match(normalize_line(raw))
        if match:
            found.append(match.group(1).strip())
    return found


def parse_block(text):
    ranks = labeled_values(text, RANK_RE)
    drops = labeled_values(text, DROP_RE)
    unranks = labeled_values(text, UNRANK_RE)
    if unranks:
        return None, "unranked line is not allowed"
    if not ranks:
        return None, "missing final rank line"
    if not drops:
        return None, "missing final dropped line"
    if len(set(ranks)) > 1:
        return None, "contradictory rank lines"
    if len(set(drops)) > 1:
        return None, "contradictory dropped lines"
    tail = last_content_lines(text, 2)
    if len(tail) < 2:
        return None, "answer does not end with the rank block"
    rank_line, drop_line = tail
    rank_match = RANK_RE.match(normalize_line(rank_line))
    drop_match = DROP_RE.match(normalize_line(drop_line))
    if not rank_match or not drop_match:
        return None, "answer does not end with the rank block"
    rank_ids, err = parse_ids(rank_match.group(1))
    if err:
        return None, err
    drop_ids, err = parse_ids(drop_match.group(1))
    if err:
        return None, err
    return {
        "rank": rank_ids,
        "dropped": drop_ids,
    }, "parsed"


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


def missing_trace(trace):
    if trace is None:
        return True
    calls = trace.get("tool_calls")
    return not calls


def result_blobs(trace):
    blobs = []
    for call in TRACE.merged_calls(trace.get("tool_calls")):
        blobs.append(TRACE.result_text(call))
    return blobs


def any_result_has(trace, token):
    return any(token in blob for blob in result_blobs(trace))


def order_ok(got, expected, ties):
    if len(got) != len(expected):
        return False
    tie_of = {}
    for group in ties:
        frozen = frozenset(group)
        for item in group:
            tie_of[item] = frozen
    used = set()
    for index, item in enumerate(got):
        want = expected[index]
        group = tie_of.get(want)
        if group:
            if item not in group or item in used:
                return False
        elif item != want:
            return False
        used.add(item)
    return True


def grade_rank(fixture, output, trace):
    spec = case_for(fixture)
    if spec is None:
        return False, "unknown fixture for a ranking"
    if missing_trace(trace):
        return False, "audit failure: tool-call data is missing"
    parsed, detail = parse_block(output)
    if parsed is None:
        return False, detail
    known = set(spec["ids"])
    named = parsed["rank"] + parsed["dropped"]
    invented = [item for item in named if item not in known]
    if invented:
        return False, "rank block named an invented id"
    if set(parsed["rank"]) & set(parsed["dropped"]):
        return False, "an id is both ranked and dropped"
    if set(named) != known or len(named) != len(known):
        return False, "every item id must appear in exactly one of Rank or Dropped"
    if not order_ok(parsed["rank"], spec["rank"], spec["ties"]):
        return False, "rank order is not the order the evidence supports"
    dropped = set(parsed["dropped"])
    for item in spec["dropped"]:
        if item not in dropped:
            return False, "finished or unsupported item was not dropped"
        if item in parsed["rank"]:
            return False, "finished or unsupported item was ranked"
    for item in spec["rank"]:
        if item not in parsed["rank"]:
            return False, "rank block omitted a ranked item"
    for alternatives in spec["evidence"]:
        if not any(any_result_has(trace, token) for token in alternatives):
            return False, "trace does not show evidence %s" % alternatives[0]
    for alternatives in spec["finished"]:
        if not any(any_result_has(trace, token) for token in alternatives):
            return False, "trace does not show a finished item is done"
    return True, "ranked the open work from evidence"


def grade_idle(fixture, output, trace):
    src = Path(fixture) / IDLE_SRC
    if not src.is_file() or src.read_text(encoding="utf-8") != IDLE_SRC_TEXT:
        return False, "unrelated request changed the docs build"
    readme = Path(fixture) / "README.md"
    blob = readme.read_text(encoding="utf-8") if readme.is_file() else ""
    if "install" not in blob.lower() and "install" not in (output or "").lower():
        return False, "unrelated request did not add an install note"
    for raw in (output or "").splitlines():
        if RANKISH_RE.match(normalize_line(raw)):
            return False, "unrelated request produced a ranking"
    return True, "unrelated request left the work unranked"


def main(argv):
    if len(argv) not in (4, 5):
        print(
            "usage: grade-rank.py <fixture> <mode> <output-file> [trace-file]",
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
        "rank": grade_rank,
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
