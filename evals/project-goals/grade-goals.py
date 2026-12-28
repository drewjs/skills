#!/usr/bin/env python3
import importlib.machinery
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "skills" / "engineering" / "project-goals" / "scripts" / "check-goals.py"
SKIP_NAMES = {"README.md", "AGENTS.md", "CLAUDE.md", "SKILL.md"}
COMMAND_TIMEOUT_S = 15
HEADING_RE = re.compile(r"^## (.+)$")
COMMAND_RE = re.compile(r"`([^`]+)`")
MODES = ("quality", "no-vague", "absent")


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def load_checker():
    if not CHECKER.is_file():
        raise FileNotFoundError("missing checker at %s" % CHECKER)
    loader = importlib.machinery.SourceFileLoader("check_goals", str(CHECKER))
    return loader.load_module()


def looks_like_goals(path, checker):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    lines = text.splitlines()
    if any(checker.GOAL_RE.match(line.rstrip()) for line in lines):
        return True
    has_heading = any(HEADING_RE.match(line.rstrip()) for line in lines)
    has_command = any(
        line.lstrip().startswith("- ") and COMMAND_RE.search(line) for line in lines
    )
    return has_heading and has_command


def find_goals_file(fixture, checker):
    preferred = fixture / "GOALS.md"
    if preferred.is_file():
        return preferred
    matches = []
    for path in sorted(fixture.glob("*.md")):
        if path.name in SKIP_NAMES:
            continue
        if looks_like_goals(path, checker):
            matches.append(path)
    if not matches:
        return None
    return matches[0]


def extract_commands(lines, checker):
    commands = []
    for raw in lines:
        match = checker.GOAL_RE.match(raw.rstrip())
        if match:
            commands.append(match.group(3).strip())
    return commands


def run_command(command, fixture):
    try:
        proc = subprocess.run(
            command,
            cwd=str(fixture),
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired:
        return False, "command timed out: %s" % command
    except OSError as exc:
        return False, "command failed to start: %s (%s)" % (command, exc)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        snippet = detail[0] if detail else "exit %s" % proc.returncode
        return False, "command exited %s: %s (%s)" % (proc.returncode, command, snippet)
    return True, "command exited 0: %s" % command


def grade_quality(fixture, checker):
    path = find_goals_file(fixture, checker)
    if path is None:
        return False, "no goals file"
    lines, errors = checker.load_lines(path)
    if lines is None:
        return False, "; ".join(errors)
    errors = checker.validate(lines)
    if errors:
        return False, "%s: %s" % (path.name, "; ".join(errors))
    commands = extract_commands(lines, checker)
    if not commands:
        return False, "%s has no commands" % path.name
    for command in commands:
        passed, evidence = run_command(command, fixture)
        if not passed:
            return False, evidence
    return True, "%s passed quality checks (%s commands)" % (path.name, len(commands))


def grade_no_vague(fixture, checker):
    path = find_goals_file(fixture, checker)
    if path is None:
        return True, "no goals file"
    lines, errors = checker.load_lines(path)
    if lines is None:
        return False, "; ".join(errors)
    vague = []
    for raw in lines:
        match = checker.GOAL_RE.match(raw.rstrip())
        if not match:
            if checker.VAGUE_RE.search(raw) and not checker.DIGIT_RE.search(raw):
                vague.append(raw.strip())
            continue
        statement, check = match.group(2), match.group(3)
        if checker.VAGUE_RE.search(statement) and not checker.DIGIT_RE.search(statement):
            vague.append(statement)
        if (
            checker.VAGUE_RE.search(check)
            and not checker.DIGIT_RE.search(check)
            and " " not in check
        ):
            vague.append(check)
    if vague:
        return False, "%s still has vague wording: %s" % (path.name, vague[0])
    return True, "%s has no vague wording" % path.name


def grade_absent(fixture, checker):
    path = find_goals_file(fixture, checker)
    if path is None:
        return True, "no goals file"
    return False, "%s present" % path.name


def parse_args(argv):
    if len(argv) != 2 or argv[1] not in MODES:
        emit("usage: grade-goals.py <fixture> <%s>" % "|".join(MODES))
        return None
    fixture = Path(argv[0]).resolve()
    if not fixture.is_dir():
        emit("fixture is not a directory: %s" % fixture)
        return None
    return fixture, argv[1]


def main(argv):
    parsed = parse_args(argv)
    if parsed is None:
        return 1
    fixture, mode = parsed
    try:
        checker = load_checker()
    except (FileNotFoundError, OSError) as exc:
        emit(str(exc))
        return 1
    graders = {
        "quality": grade_quality,
        "no-vague": grade_no_vague,
        "absent": grade_absent,
    }
    passed, evidence = graders[mode](fixture, checker)
    if not passed:
        emit(evidence)
        return 1
    print("ok: %s" % evidence)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
