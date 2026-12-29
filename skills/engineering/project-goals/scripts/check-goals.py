#!/usr/bin/env python3
import re
import sys
from pathlib import Path


LINE_CAP = 32
MAX_GOALS = 8
MIN_GOALS = 2
GOAL_RE = re.compile(
    r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`: (.+)\. `([^`]+)`$"
)
HEADING_RE = re.compile(r"^## (.+)$")
VAGUE_RE = re.compile(
    r"\b(?:better|best|good|great|nice|quality|fast|faster|improve(?:d|s|ment)?|"
    r"robust|scalable|clean|modern|seamless|delightful|excellent|performant|"
    r"maintainable|user-friendly|high-quality|reliable)\b",
    re.IGNORECASE,
)
DIGIT_RE = re.compile(r"\d")
BAR_RE = re.compile(
    r"(?i)\b(?:exits?|prints?|passes|fails?|returns?|writes?|equals?|bar)\b|\b\d+\b"
)
PRIORITY_ID_RE = re.compile(
    r"^(?:\d+[.)]\s+|[-*]\s+)`([a-z0-9]+(?:-[a-z0-9]+)*)`\s*$"
)
CHECK_RE = re.compile(
    r"^(?:\./|scripts/|npx |npm |pnpm |yarn |python3? |node |make(?: |$)|"
    r"cargo |go |bash |sh |bun |deno |ruby |uv )"
)


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def looks_like_check(check):
    value = check.strip()
    if not value:
        return False
    if CHECK_RE.search(value):
        return True
    return " " in value or "/" in value or value.endswith(".sh") or value.endswith(".py")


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


def validate(lines):
    errors = []
    if len(lines) > LINE_CAP:
        errors.append("GOALS.md has %s lines; cap is %s" % (len(lines), LINE_CAP))

    section = None
    seen_project = False
    seen_priority = False
    subsystems = []
    goals = []
    seen_ids = set()
    seen_checks = {}
    priority_ids = []

    for index, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        if not line or line.startswith("# Goals"):
            continue
        heading = HEADING_RE.match(line)
        if heading:
            title = heading.group(1).strip()
            if not title:
                errors.append("line %s has an empty heading" % index)
                section = None
                continue
            if title == "Project":
                seen_project = True
                section = "Project"
            elif title == "Priority":
                seen_priority = True
                section = "Priority"
            else:
                subsystems.append(title)
                section = title
            continue
        if section == "Priority":
            match = PRIORITY_ID_RE.match(line)
            if not match:
                errors.append("line %s must list a goal id in priority order" % index)
                continue
            priority_ids.append(match.group(1))
            continue
        if not line.startswith("- "):
            errors.append("line %s is not a goal bullet" % index)
            continue
        if section is None:
            errors.append("line %s is a goal outside a section" % index)
            continue
        match = GOAL_RE.match(line)
        if not match:
            errors.append(
                "line %s must look like - `id`: statement. `command`" % index
            )
            continue
        goal_id, statement, check = match.group(1), match.group(2).strip(), match.group(3).strip()
        if goal_id in seen_ids:
            errors.append("duplicate goal id %s" % goal_id)
        seen_ids.add(goal_id)
        if not statement:
            errors.append("goal %s has an empty statement" % goal_id)
        elif VAGUE_RE.search(statement) and not DIGIT_RE.search(statement):
            errors.append("goal %s is vague: %s" % (goal_id, statement))
        elif not BAR_RE.search(statement):
            errors.append("goal %s needs a verification bar" % goal_id)
        if not looks_like_check(check):
            errors.append("goal %s needs a command or check that proves it" % goal_id)
        elif VAGUE_RE.search(check) and not DIGIT_RE.search(check) and " " not in check:
            errors.append("goal %s check is vague: %s" % (goal_id, check))
        elif check in seen_checks:
            errors.append(
                "goals %s and %s share command %s" % (seen_checks[check], goal_id, check)
            )
        else:
            seen_checks[check] = goal_id
        goals.append((section, goal_id))

    if not seen_project:
        errors.append("missing ## Project section")
    if not subsystems:
        errors.append("missing a subsystem section")
    if len(goals) < MIN_GOALS:
        errors.append("need at least %s goals" % MIN_GOALS)
    if len(goals) > MAX_GOALS:
        errors.append("GOALS.md has %s goals; cap is %s" % (len(goals), MAX_GOALS))
    project_goals = [goal_id for section, goal_id in goals if section == "Project"]
    if seen_project and not project_goals:
        errors.append("## Project has no goals")
    for title in subsystems:
        if not any(section == title for section, _goal_id in goals):
            errors.append("subsystem %s has no goals" % title)
    if seen_priority:
        goal_ids = [goal_id for _section, goal_id in goals]
        if not priority_ids:
            errors.append("## Priority has no goal ids")
        elif sorted(priority_ids) != sorted(goal_ids) or len(priority_ids) != len(
            set(priority_ids)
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
        errors = validate(lines)
    if errors:
        for message in errors:
            emit(message)
        return 1
    print("ok: GOALS.md valid")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
