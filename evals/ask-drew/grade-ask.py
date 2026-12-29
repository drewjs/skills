#!/usr/bin/env python3
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL_RE = re.compile(r"\b([a-z0-9]+(?:-[a-z0-9]+)*)\b")
NOTHING_RE = re.compile(
    r"(?i)(do not have|does not have|don't have|doesn't have|not provided|nothing .{0,40}fits|no skill|does not provide|do not provide)"
)
CHECK_RE = re.compile(r"(?i)\b(check|lint|test|tests|ci|type|types)\b")
WHY_RE = re.compile(
    r"(?i)(easy to miss|go stale|every agent|mechanical|prose|written rule|review comment)"
)


def repo_skills():
    names = []
    for bucket in ("engineering", "misc", "personal"):
        base = ROOT / "skills" / bucket
        if not base.is_dir():
            continue
        for skill_md in base.glob("*/SKILL.md"):
            names.append(skill_md.parent.name)
    names.sort(key=len, reverse=True)
    return names


def first_skill(text, skip_router=True):
    names = repo_skills()
    best = None
    best_at = None
    blob = text or ""
    for name in names:
        if skip_router and name == "ask-drew":
            continue
        match = re.search(r"\b%s\b" % re.escape(name), blob)
        if not match:
            continue
        if best_at is None or match.start() < best_at:
            best = name
            best_at = match.start()
    return best


def main(argv):
    if len(argv) != 4:
        print("usage: grade-ask.py <fixture> <mode> <output-file>", file=sys.stderr)
        return 2
    mode = argv[2]
    output = Path(argv[3]).read_text(encoding="utf-8")
    if mode.startswith("first:"):
        want = mode.split(":", 1)[1]
        got = first_skill(output)
        if got != want:
            print("first recommendation %s != %s" % (got, want), file=sys.stderr)
            return 1
        print("ok: first recommendation %s" % want)
        return 0
    if mode == "none":
        if not NOTHING_RE.search(output):
            print("answer did not say that nothing fits", file=sys.stderr)
            return 1
        print("ok: nothing fits")
        return 0
    if mode == "how-check":
        if not re.search(r"\bshift-left\b", output or ""):
            print("how-it-works answer did not name shift-left", file=sys.stderr)
            return 1
        if not CHECK_RE.search(output or ""):
            print("how-it-works answer did not say the comment should become a check", file=sys.stderr)
            return 1
        if not WHY_RE.search(output or ""):
            print("how-it-works answer did not say why a check beats a repeated comment", file=sys.stderr)
            return 1
        print("ok: how-it-works shift-left check")
        return 0
    print("unknown mode %s" % mode, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
