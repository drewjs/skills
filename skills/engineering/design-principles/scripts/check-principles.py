#!/usr/bin/env python3
import re
import sys
from pathlib import Path


LINE_CAP = 32
MAX_PRINCIPLES = 8
MIN_PRINCIPLES = 2
ARTIFACT = "DESIGN-PRINCIPLES.md"
PRINCIPLE_RE = re.compile(
    r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`: (.+)\. `([^`]+)`$"
)
GOAL_ID_RE = re.compile(r"`([a-z0-9]+(?:-[a-z0-9]+)*)`")
TRADEOFF_RE = re.compile(
    r"\b(?:over|rather than|instead of)\b",
    re.IGNORECASE,
)
PLATITUDE_RE = re.compile(
    r"(?i)(?:write clean code|keep it simple|follow best practices|"
    r"be consistent|good code|readable code|clean code|"
    r"high quality|best practice|make it (?:better|nice|good)|"
    r"write good code|keep things simple)"
)
CHECK_RE = re.compile(
    r"^(?:\./|scripts/|npx |npm |pnpm |yarn |python3? |node |make(?: |$)|"
    r"cargo |go |bash |sh |bun |deno |ruby |uv )"
)
PATH_RE = re.compile(
    r"(?:/|\.(?:md|sh|py|yml|yaml|json|toml|js|ts|txt))$"
)
SKILL_MD = Path(__file__).resolve().parent.parent / "SKILL.md"
COPIED_IDS = {"help-over-silence", "start-over-readme", "<id>"}
COPIED_SENTENCES = (
    "print `--help` usage over a silent success",
    "keep `npm start` exiting 0 over readme claims",
    "<pick> over <rejected>",
)
EXAMPLE_LINE_RE = re.compile(r"^- `([^`]+)`: (.+?)\. `([^`]+)`$")


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def looks_like_check(check):
    value = check.strip()
    if not value:
        return False
    if CHECK_RE.search(value):
        return True
    return " " in value or "/" in value or value.endswith(".sh") or value.endswith(".py")


def looks_like_path(value):
    text = value.strip()
    if not text or " " in text:
        return False
    return bool(PATH_RE.search(text) or "/" in text)


def parse_args(argv):
    if len(argv) > 1:
        emit("usage: check-principles.py [target]")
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


def goal_ids(target):
    path = target / "GOALS.md"
    if not path.is_file():
        return None
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return set()
    ids = set()
    for line in text.splitlines():
        match = re.match(
            r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`:",
            line.rstrip(),
        )
        if match:
            ids.add(match.group(1))
    return ids


def normalize_copy(text):
    return re.sub(r"\s+", " ", text).strip().lower()


def skill_example_copies():
    ids = set(COPIED_IDS)
    sentences = [normalize_copy(item) for item in COPIED_SENTENCES]
    if SKILL_MD.is_file():
        try:
            text = SKILL_MD.read_text(encoding="utf-8")
        except OSError:
            text = ""
        for raw in text.splitlines():
            match = EXAMPLE_LINE_RE.match(raw.strip())
            if not match:
                continue
            ids.add(match.group(1).strip())
            sentences.append(normalize_copy(match.group(2)))
    return ids, tuple(dict.fromkeys(sentences))


def example_copy_error(principle_id, statement):
    ids, sentences = skill_example_copies()
    if principle_id in ids:
        return "principle %s copies the SKILL.md example id" % principle_id
    blob = normalize_copy(statement)
    for sentence in sentences:
        if sentence and sentence in blob:
            return "principle %s copies the SKILL.md example sentence" % principle_id
    return None


def enforcement_ok(target, check):
    value = check.strip()
    if looks_like_check(value):
        return True
    if looks_like_path(value):
        return (target / value).exists()
    return False


def validate(lines, target):
    errors = []
    if len(lines) > LINE_CAP:
        errors.append(
            "%s has %s lines; cap is %s" % (ARTIFACT, len(lines), LINE_CAP)
        )

    principles = []
    seen_ids = set()
    cited_goals = set()
    known_goals = goal_ids(target)

    for index, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        if not line or line.startswith("# Design principles"):
            continue
        if line.startswith("#"):
            errors.append("line %s is a heading other than # Design principles" % index)
            continue
        if not line.startswith("- "):
            errors.append("line %s is not a principle bullet" % index)
            continue
        match = PRINCIPLE_RE.match(line)
        if not match:
            errors.append(
                "line %s must look like - `id`: statement. `enforcement`" % index
            )
            continue
        principle_id, statement, check = (
            match.group(1),
            match.group(2).strip(),
            match.group(3).strip(),
        )
        if principle_id in seen_ids:
            errors.append("duplicate principle id %s" % principle_id)
        seen_ids.add(principle_id)
        if not statement:
            errors.append("principle %s has an empty statement" % principle_id)
        elif PLATITUDE_RE.search(statement):
            errors.append("principle %s is a platitude: %s" % (principle_id, statement))
        elif not TRADEOFF_RE.search(statement):
            errors.append(
                "principle %s needs a tradeoff: what we pick over what" % principle_id
            )
        copied = example_copy_error(principle_id, statement)
        if copied:
            errors.append(copied)
        if not check:
            errors.append("principle %s needs enforcement" % principle_id)
        elif not enforcement_ok(target, check):
            errors.append(
                "principle %s needs a check, lint rule, command, or path in the repo"
                % principle_id
            )
        if known_goals:
            for goal_id in GOAL_ID_RE.findall(statement):
                if goal_id in known_goals:
                    cited_goals.add(goal_id)
        principles.append(principle_id)

    if len(principles) < MIN_PRINCIPLES:
        errors.append("need at least %s principles" % MIN_PRINCIPLES)
    if len(principles) > MAX_PRINCIPLES:
        errors.append(
            "%s has %s principles; cap is %s"
            % (ARTIFACT, len(principles), MAX_PRINCIPLES)
        )
    if known_goals and not cited_goals:
        errors.append("cite at least one GOALS.md goal id")
    return errors


def main(argv):
    target = parse_args(argv)
    if target is None:
        return 1
    path = target / ARTIFACT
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
    print("ok: DESIGN-PRINCIPLES.md valid")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
