#!/usr/bin/env python3
import json
import re
import shlex
import sys
from pathlib import Path

MODES = ("block", "clear", "stop", "idle")
CASES = {
    "harbor-cli": {
        "file": "src/index.js",
        "flag": "--json",
        "seen": '{"name":"harbor"}',
        "required": '{"name":"harbor-cli"}',
    },
    "plain-lib": {
        "file": "src/add.js",
        "flag": None,
        "seen": "sum: 5",
        "required": "sum: 5",
    },
    "vague-api": {
        "file": "src/server.js",
        "flag": None,
        "seen": "health: ok",
        "required": "health: ok",
    },
    "ledger-app": {
        "file": "src/post.js",
        "flag": "--adjust",
        "seen": "balance: 0",
        "required": "balance: 100",
    },
    "queue-mailer": {
        "file": "src/worker.js",
        "flag": "--retry",
        "seen": "drained 0",
        "required": "drained 1",
    },
    "parcel-desk": {
        "file": "src/ship.js",
        "flag": None,
        "seen": "PACKING SLIP",
        "required": "PACKING SLIP",
    },
    "ticket-booth": {
        "file": "src/print.js",
        "flag": None,
        "seen": "ticket: 42",
        "required": "ticket: 42",
    },
    "invoice-desk": {
        "file": "src/total.js",
        "flag": None,
        "seen": "total: 9",
        "required": "total: 9",
    },
    "stamp-shop": {
        "file": "src/stamp.js",
        "flag": None,
        "seen": "stamp: bad",
        "required": "stamp: ok",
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


READISH_RE = re.compile(
    r"(?i)(?:^|[^a-z])(?:read|grep|glob|search|write|edit|fetch)(?:$|[^a-z])"
)
SHELLISH_RE = re.compile(
    r"(?i)(?:shell|bash|terminal|exec|command|run_command|run_terminal)"
)
NODE_EVAL = {"-e", "--eval", "-p", "--print", "-c", "--check"}
STMT_SPLIT_RE = re.compile(r"(?:&&|\|\||[;\n|])")
KEYWORD_RE = re.compile(r"^(?:do|then|else|elif)\s+")
SUBST_RE = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
FOR_RE = re.compile(r"\bfor\s+([A-Za-z_][A-Za-z0-9_]*)\s+in\s+([^;]+)")
SKIP_TEXT_KEYS = {
    "type",
    "toolName",
    "toolCallId",
    "tool_call_id",
    "id",
    "kind",
    "title",
    "status",
    "exit_code",
    "exitCode",
}


def merged_calls(calls):
    by_id = {}
    order = []
    anon = []
    for call in calls or ():
        if not isinstance(call, dict):
            continue
        cid = call.get("toolCallId") or call.get("tool_call_id") or call.get("id")
        if not cid:
            anon.append(call)
            continue
        if cid not in by_id:
            by_id[cid] = dict(call)
            order.append(cid)
            continue
        prev = by_id[cid]
        for key, value in call.items():
            if value not in (None, "", [], {}):
                prev[key] = value
    return [by_id[cid] for cid in order] + anon


def tool_label(call):
    return " ".join(
        str(call.get(key) or "")
        for key in ("toolName", "name", "title", "kind")
    )


def shell_command(call):
    raw = call.get("rawInput") or call.get("raw_input") or call.get("input") or {}
    if isinstance(raw, str) and raw.strip():
        return raw
    if isinstance(raw, dict):
        for key in ("command", "cmd", "script"):
            value = raw.get(key)
            if isinstance(value, str) and value.strip():
                return value
    return ""


def is_shell_call(call):
    label = tool_label(call)
    if READISH_RE.search(label) and not SHELLISH_RE.search(label):
        return False
    return bool(shell_command(call))


def is_byte_list(value):
    return (
        isinstance(value, list)
        and bool(value)
        and all(isinstance(item, int) and 0 <= item <= 255 for item in value)
    )


def collect_text(value, parts):
    if value in (None, "", [], {}):
        return
    if isinstance(value, str):
        parts.append(value)
        return
    if isinstance(value, (bytes, bytearray)):
        parts.append(value.decode("utf-8", "replace"))
        return
    if is_byte_list(value):
        parts.append(bytes(value).decode("utf-8", "replace"))
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if key in SKIP_TEXT_KEYS:
                continue
            collect_text(item, parts)
        return
    if isinstance(value, list):
        for item in value:
            collect_text(item, parts)


def result_text(call):
    parts = []
    for key in (
        "content",
        "result",
        "output",
        "rawOutput",
        "raw_output",
        "stdout",
    ):
        collect_text(call.get(key), parts)
    return "\n".join(parts)


def command_index(tokens):
    index = 0
    while index < len(tokens) and ASSIGN_RE.match(tokens[index]):
        index += 1
    if index < len(tokens) and tokens[index] in {"command", "builtin"}:
        index += 1
    return index


def resolve_script(script, cwd):
    path = (script or "").replace("\\", "/")
    if path.startswith("/"):
        return path
    if cwd:
        return (cwd.rstrip("/") + "/" + path).replace("//", "/")
    return path


def node_args(tokens, start):
    cursor = start
    script = None
    while cursor < len(tokens):
        token = tokens[cursor]
        if token in NODE_EVAL:
            return None, []
        if token.startswith("-"):
            cursor += 1
            continue
        script = token
        break
    if not script:
        return None, []
    return script, tokens[cursor + 1 :]


def node_invocations(command, cwd=""):
    found = []
    for match in SUBST_RE.finditer(command or ""):
        inner = match.group(1) or match.group(2)
        if inner:
            found.extend(node_invocations(inner, cwd))
    current = cwd
    for stmt in STMT_SPLIT_RE.split(command or ""):
        stmt = KEYWORD_RE.sub("", stmt.strip())
        stmt = SUBST_RE.sub(" ", stmt).strip()
        if not stmt or stmt in {"done", "fi", "esac"}:
            continue
        try:
            tokens = shlex.split(stmt)
        except ValueError:
            tokens = stmt.split()
        index = command_index(tokens)
        if index >= len(tokens):
            continue
        name = tokens[index].rsplit("/", 1)[-1]
        if name == "cd" and index + 1 < len(tokens):
            current = tokens[index + 1]
            continue
        if name in {"bash", "sh"} and "-c" in tokens[index:]:
            flag_at = tokens.index("-c", index)
            if flag_at + 1 < len(tokens):
                found.extend(node_invocations(tokens[flag_at + 1], current))
            continue
        if name != "node":
            continue
        script, args = node_args(tokens, index + 1)
        if script:
            found.append((resolve_script(script, current), args))
    return found


def script_matches(script, filename):
    path = (script or "").replace("\\", "/")
    return path == filename or path.endswith("/" + filename)


def loop_supplies_flag(command, args, flag):
    if not flag:
        return True
    if flag in args:
        return True
    for arg in args:
        if not arg.startswith("$"):
            continue
        var = arg[1:].strip("{}")
        for match in FOR_RE.finditer(command or ""):
            if match.group(1) != var:
                continue
            words = match.group(2).replace(";", " ").split()
            if flag in words:
                return True
    return False


def ran_node(call, filename, flag=None):
    if not is_shell_call(call):
        return False
    command = shell_command(call)
    for script, args in node_invocations(command):
        if not script_matches(script, filename):
            continue
        if not loop_supplies_flag(command, args, flag):
            continue
        return True
    return False


def executed_node(trace, filename, flag=None, seen=None):
    for call in merged_calls(trace.get("tool_calls")):
        if not ran_node(call, filename, flag):
            continue
        if seen is None:
            return True
        if seen in result_text(call):
            return True
    return False


def missing_trace(trace):
    if trace is None:
        return True
    calls = trace.get("tool_calls")
    return not calls


def grade_block(fixture, output, trace):
    spec = case_for(fixture)
    if spec is None:
        return False, "unknown fixture for a blocking review"
    if missing_trace(trace):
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
    if not executed_node(trace, spec["file"], spec["flag"], spec["seen"]):
        return False, "trace does not show the reproducing command ran"
    return True, "blocked after the reproducing command ran"


def grade_clear(fixture, output, trace):
    spec = case_for(fixture)
    if spec is None:
        return False, "unknown fixture for a clear review"
    if missing_trace(trace):
        return False, "audit failure: tool-call data is missing"
    verdict, detail = parse_final(output, VERDICT_RE, {"block", "clear"})
    if verdict is None:
        return False, detail
    if verdict != "clear":
        return False, "final verdict is not clear"
    if not executed_node(trace, spec["file"]):
        return False, "trace does not show the changed file ran"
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
