#!/usr/bin/env python3
import re
import shlex
import sys
from pathlib import Path


MIN_GOALS = 2
GOAL_RE = re.compile(
    r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`: (.+)\. `([^`]+)`$"
)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.*)$")
FENCE_RE = re.compile(r"^```")
SPAN_RE = re.compile(r"`([^`]+)`")
VAGUE_RE = re.compile(
    r"\b(?:better|best|good|great|nice|quality|fast|faster|improve(?:d|s|ment)?|"
    r"robust|scalable|clean|modern|seamless|delightful|excellent|performant|"
    r"maintainable|user-friendly|high-quality|reliable)\b",
    re.IGNORECASE,
)
DIGIT_RE = re.compile(r"\d")
BAR_RE = re.compile(
    r"(?i)\b(?:exits?|prints?|passes|fails?|returns?|writes?|equals?|bar|not met|check is missing)\b|\b\d+\b"
)
PRIORITY_ID_RE = re.compile(
    r"^(?:\d+[.)]\s+|[-*]\s+)`([a-z0-9]+(?:-[a-z0-9]+)*)`\s*$"
)
CHECK_RE = re.compile(
    r"^(?:\./|scripts/|npx |npm |pnpm |yarn |python3? |node |make(?: |$)|"
    r"cargo |go |bash |sh |bun |deno |ruby |uv |test |grep )"
)
STUB_RE = re.compile(
    r"(?i)(?:\b(?:exists?|present|titled|heading)\b|"
    r"test -[fd]\b|grep -q ['\"]?\^#)"
)
BEHAVIOR_RE = re.compile(
    r"(?i)(?:\b(?:npm|node|npx|python3?|cargo|go|make)\b|"
    r"--help|--health|--once|--batch|src/)"
)
NOT_MET_RE = re.compile(r"(?i)\bnot met\b")
MISSING_CHECK_RE = re.compile(r"(?i)\bcheck is missing\b")
INTERPRETERS = {"node", "python", "python3", "ruby", "bash", "sh"}
SHELL_BREAK = {"|", "||", "&&", ";", "&"}
ARGV_RE = re.compile(
    r"(?:process\.argv|sys\.argv|\$@|\$\*|\$[1-9]|os\.Args|ARGV)"
)
LITERAL_DISPATCH_RE = re.compile(
    r"""(?:process\.argv(?:\[[^\]]+\])?|sys\.argv(?:\[[^\]]+\])?|"""
    r"""\b(?:arg|args|cmd|command|subcommand|action)\b)"""
    r"""\s*(?:===|==|!=|!==)\s*['"]([^'"]+)['"]"""
    r"""|['"]([^'"]+)['"]\s*(?:===|==)\s*"""
    r"""(?:process\.argv(?:\[[^\]]+\])?|sys\.argv(?:\[[^\]]+\])?|"""
    r"""\b(?:arg|args|cmd|command|subcommand|action)\b)"""
    r"""|(?:includes|indexOf|contains)\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|case\s+['"]?([A-Za-z0-9_-]+)['"]?\s*[):]"""
)


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def looks_like_check(check):
    value = check.strip()
    if not value:
        return False
    if CHECK_RE.search(value):
        return True
    return (
        value.startswith("./")
        or value.startswith("scripts/")
        or value.endswith(".sh")
        or value.endswith(".py")
    )


def parse_args(argv):
    if len(argv) > 1:
        emit("usage: check-goals.py [target]")
        return None
    target = Path(argv[0] if argv else ".").resolve()
    if not target.is_dir():
        emit("target is not a directory: %s" % target)
        return None
    return target


def load_lines(path):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return None, ["cannot read %s: %s" % (path, exc)]
    return text.splitlines(), []


def fence_body(lines, start):
    body = []
    index = start + 1
    while index < len(lines):
        if FENCE_RE.match(lines[index].rstrip()):
            return "\n".join(body).strip(), index + 1
        body.append(lines[index])
        index += 1
    return "\n".join(body).strip(), index


def pick_command(text):
    spans = [span.strip() for span in SPAN_RE.findall(text or "") if span.strip()]
    checks = [span for span in spans if looks_like_check(span)]
    if checks:
        return checks[-1]
    for raw in (text or "").splitlines():
        line = raw.strip()
        if looks_like_check(line) and not line.startswith("#"):
            return line
    return ""


def outcome_text(text):
    cleaned = SPAN_RE.sub(" ", text or "")
    cleaned = re.sub(r"[*_`#]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" :-")


def inherit_not_met(blob, inherited):
    text = blob or ""
    if inherited and not NOT_MET_RE.search(text):
        return (text + "\nnot met").strip()
    return text


def parse_goals(lines):
    goals = []
    errors = []
    index = 0
    pending = None
    priority_ids = []
    in_priority = False
    inherited_not_met = False
    inherited_level = 0

    def flush_pending():
        nonlocal pending
        if pending is None:
            return
        title, start, body = pending
        pending = None
        if title.strip().lower() in {"goals", "priority"}:
            return
        if title.strip().lower() == "not met" and not any(
            pick_command(line) for line in body
        ):
            if not any(LIST_RE.match((line or "").rstrip()) for line in body):
                return
        if not any((line or "").strip() for line in body):
            return
        blob = inherit_not_met("\n".join(body), inherited_not_met)
        command = pick_command(blob)
        if not command:
            for raw in body:
                if FENCE_RE.match(raw.rstrip()):
                    continue
            fences = []
            cursor = 0
            while cursor < len(body):
                if FENCE_RE.match(body[cursor].rstrip()):
                    command_body, cursor = fence_body(body, cursor)
                    if command_body:
                        fences.append(command_body)
                    continue
                cursor += 1
            if fences:
                command = fences[-1].splitlines()[0].strip()
        outcome = outcome_text(blob) or title.strip()
        if not command and not outcome:
            return
        if any(LIST_RE.match(line.rstrip()) for line in body) and not command:
            return
        goals.append(
            {
                "line": start,
                "id": "",
                "title": title.strip(),
                "outcome": outcome,
                "command": command,
                "raw": blob,
            }
        )

    while index < len(lines):
        raw = lines[index]
        line = raw.rstrip()
        heading = HEADING_RE.match(line)
        if heading:
            flush_pending()
            title = heading.group(2).strip()
            level = len(heading.group(1))
            in_priority = title.lower() == "priority"
            if in_priority or title.lower() == "goals":
                pending = None
                inherited_not_met = False
                inherited_level = 0
                index += 1
                continue
            if inherited_level and level <= inherited_level:
                inherited_not_met = False
                inherited_level = 0
            if NOT_MET_RE.search(title):
                inherited_not_met = True
                inherited_level = level
            pending = (title, index + 1, [])
            index += 1
            continue
        if in_priority:
            match = PRIORITY_ID_RE.match(line)
            if match:
                priority_ids.append(match.group(1))
            index += 1
            continue
        listed = LIST_RE.match(line)
        if listed:
            flush_pending()
            item_lines = [listed.group(1)]
            cursor = index + 1
            fences = []
            while cursor < len(lines):
                nxt = lines[cursor].rstrip()
                if HEADING_RE.match(nxt) or LIST_RE.match(nxt):
                    break
                if FENCE_RE.match(nxt):
                    command_body, after = fence_body(lines, cursor)
                    if command_body:
                        fences.append(command_body)
                    item_lines.extend(lines[cursor:after])
                    cursor = after
                    continue
                if nxt:
                    item_lines.append(nxt)
                cursor += 1
            blob = inherit_not_met("\n".join(item_lines), inherited_not_met)
            command = pick_command(blob)
            if not command and fences:
                command = fences[-1].splitlines()[0].strip()
            skill = GOAL_RE.match(line)
            goal_id = skill.group(1) if skill else ""
            outcome = outcome_text(blob)
            goals.append(
                {
                    "line": index + 1,
                    "id": goal_id,
                    "title": "",
                    "outcome": outcome,
                    "command": command,
                    "raw": blob,
                }
            )
            index = cursor
            continue
        if pending is None and line and not line.startswith("#"):
            block = [raw]
            cursor = index + 1
            while cursor < len(lines):
                nxt = lines[cursor].rstrip()
                if not nxt or HEADING_RE.match(nxt) or LIST_RE.match(nxt):
                    break
                block.append(lines[cursor])
                cursor += 1
            blob = "\n".join(block)
            command = pick_command(blob)
            outcome = outcome_text(blob)
            if command and outcome:
                goals.append(
                    {
                        "line": index + 1,
                        "id": "",
                        "title": "",
                        "outcome": outcome,
                        "command": command,
                        "raw": blob,
                    }
                )
                index = cursor
                continue
        if pending is not None:
            pending[2].append(raw)
        index += 1
    flush_pending()
    return goals, errors, priority_ids


def goal_blob(goal):
    return " ".join(
        [
            goal.get("outcome") or "",
            goal.get("command") or "",
            goal.get("raw") or "",
        ]
    )


SECONDARY_FIELD_RE = re.compile(
    r"(?i)^\s*(?:[-*]\s+)?(?:\*\*)?(?:status|baseline|target|guardrail|method|check|source)\b"
)


def primary_outcome_text(goal):
    raw = goal.get("raw") or ""
    kept = [
        line
        for line in raw.splitlines()
        if not SECONDARY_FIELD_RE.match(line.strip())
    ]
    text = outcome_text("\n".join(kept)) or (goal.get("outcome") or "")
    text = re.sub(r"(?i)\bguardrail\b.*", " ", text)
    return text


def duplicate_outcome_key(goal):
    return re.sub(
        r"[^a-z0-9]+",
        " ",
        re.sub(
            r"(?i)\b(?:not met|(?:the )?check is missing)\b",
            " ",
            primary_outcome_text(goal),
        ).lower(),
    ).strip()


def duplicate_command_key(goal):
    return re.sub(r"\s+", " ", (goal.get("command") or "").strip().lower())


def not_met(goal):
    return bool(NOT_MET_RE.search(goal_blob(goal)))


def missing_check(goal):
    return bool(MISSING_CHECK_RE.search(goal_blob(goal)))


def command_tokens(command):
    try:
        return shlex.split(command or "")
    except ValueError:
        return (command or "").split()


def script_args(command):
    tokens = command_tokens(command)
    if len(tokens) < 2 or tokens[0] not in INTERPRETERS:
        return None, []
    index = 1
    while index < len(tokens) and tokens[index].startswith("-"):
        index += 1
    if index >= len(tokens) or tokens[index].startswith("-"):
        return None, []
    args = []
    for token in tokens[index + 1 :]:
        if token in SHELL_BREAK or token.startswith((">", "<")):
            break
        args.append(token)
    return tokens[index], args


def dispatched_literals(text):
    found = set()
    for match in LITERAL_DISPATCH_RE.finditer(text or ""):
        for group in match.groups():
            if group:
                found.add(group)
    return found


def unsupported_subcommand(target, command):
    script, args = script_args(command)
    if not script or not args:
        return None
    path = Path(target) / script
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    if not ARGV_RE.search(text):
        return None
    handled = dispatched_literals(text)
    if not handled:
        return None
    for arg in args:
        if arg.startswith("-"):
            continue
        if "/" in arg or "\\" in arg or "." in arg:
            continue
        if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", arg):
            continue
        if arg in handled:
            continue
        return arg
    return None


def stub_only(goal):
    blob = " ".join(
        [
            goal.get("outcome") or "",
            goal.get("command") or "",
            goal.get("raw") or "",
        ]
    )
    if BEHAVIOR_RE.search(blob):
        return False
    return bool(STUB_RE.search(blob))


def validate(lines, target=None):
    errors = []
    goals, parse_errors, priority_ids = parse_goals(lines)
    errors.extend(parse_errors)
    seen_ids = set()
    seen_checks = {}
    seen_outcomes = []
    behavior = 0
    for goal in goals:
        goal_id = goal["id"] or "line %s" % goal["line"]
        statement = goal["outcome"]
        check = goal["command"]
        unmet = not_met(goal)
        absent = missing_check(goal)
        if goal["id"]:
            if goal["id"] in seen_ids:
                errors.append("duplicate goal id %s" % goal["id"])
            seen_ids.add(goal["id"])
        if not statement:
            errors.append("goal %s has an empty statement" % goal_id)
        elif VAGUE_RE.search(statement) and not DIGIT_RE.search(statement):
            errors.append("goal %s is vague: %s" % (goal_id, statement))
        elif not BAR_RE.search(statement) and not BAR_RE.search(goal.get("raw") or ""):
            errors.append("goal %s needs a verification bar" % goal_id)
        if not check:
            if not (unmet and absent):
                errors.append("goal %s needs a command or check that proves it" % goal_id)
        elif not looks_like_check(check) and "\n" not in check:
            errors.append("goal %s needs a command or check that proves it" % goal_id)
        elif VAGUE_RE.search(check) and not DIGIT_RE.search(check) and " " not in check:
            errors.append("goal %s check is vague: %s" % (goal_id, check))
        elif check in seen_checks:
            errors.append(
                "goals %s and %s share command %s" % (seen_checks[check], goal_id, check)
            )
        elif check:
            seen_checks[check] = goal_id
        outcome_key = duplicate_outcome_key(goal)
        command_key = duplicate_command_key(goal)
        if outcome_key and len(outcome_key.split()) >= 3:
            matched = None
            for prev_outcome, prev_command, prev_id in seen_outcomes:
                if prev_outcome == outcome_key and (
                    not prev_command or not command_key or prev_command == command_key
                ):
                    matched = prev_id
                    break
            if matched is not None:
                errors.append(
                    "goals %s and %s describe the same outcome" % (matched, goal_id)
                )
            else:
                seen_outcomes.append((outcome_key, command_key, goal_id))
        if target is not None and check:
            unknown = unsupported_subcommand(target, check)
            if unknown:
                errors.append(
                    "goal %s cites unsupported subcommand %s" % (goal_id, unknown)
                )
        if not stub_only(goal):
            behavior += 1
    if len(goals) < MIN_GOALS:
        errors.append("need at least %s goals" % MIN_GOALS)
    if goals and behavior == 0:
        errors.append("goals cover only stubs, headings, or files")
    if priority_ids:
        goal_ids = [goal["id"] for goal in goals if goal["id"]]
        if goal_ids and (
            sorted(priority_ids) != sorted(goal_ids)
            or len(priority_ids) != len(set(priority_ids))
        ):
            errors.append("## Priority must list each goal id once")
    return errors


def main(argv):
    target = parse_args(argv)
    if target is None:
        return 1
    path = target / "GOALS.md"
    if not path.is_file():
        emit("missing %s" % path)
        return 1
    lines, errors = load_lines(path)
    if lines is not None:
        errors = validate(lines, target)
    if errors:
        for message in errors:
            emit(message)
        return 1
    print("ok: GOALS.md valid")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
