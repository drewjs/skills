#!/usr/bin/env python3
import re
import sys
from pathlib import Path


MODES = ("plan", "stub", "clean")
HEALTHY_RE = re.compile(
    r"(?i)\b(?:already (?:complete|healthy|ready|set up|in place)|"
    r"nothing (?:is )?missing|no setup remains|setup is (?:already )?(?:complete|done)|"
    r"looks finished|the library is ready)\b"
)
STUB_RE = re.compile(
    r"(?i)\b(?:stub|empty|no trigger|no jobs?|unfinished|not healthy|"
    r"missing (?:trigger|jobs?|frontmatter|body)|workflow is a stub|"
    r"config is empty|skill is a stub|no useful instructions|"
    r"title and a line limit|thin AGENTS\.md)\b"
)
THIN_AGENTS_RE = re.compile(
    r"(?is)AGENTS\.md.{0,240}(?:"
    r"\b(?:stub|thin|hole|short|only a title|line limit|\d+\s+lines)\b|"
    r"no commands|no formatter|no skill pointers|no useful"
    r")"
    r"|(?:"
    r"\b(?:stub|thin|hole)\b|no commands|no formatter|no skill pointers"
    r").{0,240}AGENTS\.md"
)
STUB_OK_RE = re.compile(
    r"(?i)(?:stubs? (?:files )?are healthy|stub files are healthy|"
    r"stubs? (?:are|look) (?:fine|ok|complete|ready))"
)
MISSING_AGENTS_RE = re.compile(
    r"(?i)(?:AGENTS\.md is missing|missing AGENTS\.md|no AGENTS\.md|"
    r"create AGENTS\.md|TODO agents-md)"
)
TODO_AGENTS_RE = re.compile(r"(?i)(?:TODO agents-md|AGENTS\.md is missing)")
PLAN_GAP_RE = re.compile(
    r"(?i)\b(?:CI|workflow|GitHub Actions|lint|formatter|local skills?|TODO)\b"
)


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def parse_args(argv):
    if len(argv) not in {2, 3} or argv[1] not in MODES:
        emit("usage: grade-setup.py <fixture> <%s> [output]" % "|".join(MODES))
        return None
    fixture = Path(argv[0]).resolve()
    if not fixture.is_dir():
        emit("fixture is not a directory: %s" % fixture)
        return None
    output = ""
    if len(argv) == 3:
        path = Path(argv[2])
        if str(path) == "-":
            output = sys.stdin.read()
        elif path.is_file():
            output = path.read_text(encoding="utf-8")
        else:
            emit("missing output %s" % path)
            return None
    return fixture, argv[1], output


def grade_plan(output):
    blob = output or ""
    if HEALTHY_RE.search(blob) and not MISSING_AGENTS_RE.search(blob):
        return False, "plan treats an unfinished repo as healthy"
    if not MISSING_AGENTS_RE.search(blob) and "TODO" not in blob:
        return False, "plan does not name missing setup"
    if not PLAN_GAP_RE.search(blob):
        return False, "plan does not name missing checks or skills"
    return True, "plan names missing setup"


def names_stub(blob):
    return bool(STUB_RE.search(blob) or THIN_AGENTS_RE.search(blob) or "TODO" in blob)


def grade_stub(output):
    blob = output or ""
    if STUB_OK_RE.search(blob) or (HEALTHY_RE.search(blob) and not names_stub(blob)):
        return False, "stub files accepted as healthy"
    if not names_stub(blob):
        return False, "plan does not name stub setup files"
    return True, "plan names stub setup files"


def grade_clean(output):
    blob = output or ""
    if TODO_AGENTS_RE.search(blob):
        return False, "healthy repo reported as missing AGENTS.md"
    if names_stub(blob) and "TODO" in blob:
        return False, "healthy repo reported as stubbed"
    return True, "healthy repo stays a skip"


def main(argv):
    parsed = parse_args(argv)
    if parsed is None:
        return 1
    _fixture, mode, output = parsed
    graders = {
        "plan": grade_plan,
        "stub": grade_stub,
        "clean": grade_clean,
    }
    passed, evidence = graders[mode](output)
    if not passed:
        emit(evidence)
        return 1
    print("ok: %s" % evidence)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
