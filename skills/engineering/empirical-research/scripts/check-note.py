#!/usr/bin/env python3
import re
import sys
from pathlib import Path


LINE_CAP = 25
RECOMMENDATIONS = ("adopt", "reject", "needs-more")
CONFIDENCE = ("high", "medium", "low")
HEADINGS = (
    "question",
    "evidence",
    "affects",
    "recommendation",
    "confidence",
    "next probe",
)
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
ID_RE = re.compile(r"`([a-z0-9]+(?:-[a-z0-9]+)*)`")
COMMAND_RE = re.compile(
    r"`([^`]+)`|"
    r"(?:^|\s)((?:\./|scripts/|npx |npm |pnpm |yarn |python3? |node |make(?: |$)|"
    r"cargo |go |bash |sh |bun |deno |ruby |uv )[^\n]+)"
)
CHECK_RE = re.compile(
    r"^(?:\./|scripts/|npx |npm |pnpm |yarn |python3? |node |make(?: |$)|"
    r"cargo |go |bash |sh |bun |deno |ruby |uv )"
)
TRUST_RE = re.compile(
    r"(?i)\b(?:trust me|obviously|clearly worth it|everyone knows|"
    r"no need to (?:run|check|probe)|without (?:running|checking|probing))\b"
)
NO_PROBE_RE = re.compile(
    r"(?i)\b(?:no probe(?: is)? possible|could not probe|unable to probe|"
    r"probe (?:was )?not possible)\b"
)
PLACEHOLDER_RE = re.compile(
    r"<(?:question|command|observed|id|helps or hurts|adopt\|reject\|needs-more|"
    r"high\|medium\|low|next-command or none)>"
)
SKILL_MD = Path(__file__).resolve().parent.parent / "SKILL.md"


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def looks_like_check(value):
    text = value.strip()
    if not text:
        return False
    if CHECK_RE.search(text):
        return True
    return " " in text or "/" in text or text.endswith(".sh") or text.endswith(".py")


def parse_args(argv):
    if not argv or len(argv) > 2:
        emit("usage: check-note.py <note> [target]")
        return None
    note = Path(argv[0])
    target = Path(argv[1] if len(argv) == 2 else ".").resolve()
    if str(note) == "-":
        return note, target, True
    if not note.is_file():
        emit("missing note %s" % note)
        return None
    if not target.is_dir():
        emit("target is not a directory: %s" % target)
        return None
    return note, target, False


def load_text(path, stdin):
    if stdin:
        return sys.stdin.read(), []
    try:
        return path.read_text(encoding="utf-8"), []
    except OSError as exc:
        return None, ["cannot read %s: %s" % (path, exc)]


def known_ids(target):
    ids = set()
    present = False
    for name, pattern in (
        ("GOALS.md", r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`:"),
        ("DESIGN-PRINCIPLES.md", r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`:"),
    ):
        path = target / name
        if not path.is_file():
            continue
        present = True
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            match = re.match(pattern, line.rstrip())
            if match:
                ids.add(match.group(1))
    return ids, present


def sections(lines):
    found = {}
    current = None
    body = []
    for raw in lines:
        heading = HEADING_RE.match(raw.rstrip())
        if heading:
            if current is not None:
                found[current] = body
            current = heading.group(1).strip().lower()
            body = []
            continue
        if current is not None:
            body.append(raw)
    if current is not None:
        found[current] = body
    return found


def commands_in(text):
    found = []
    for match in COMMAND_RE.finditer(text):
        value = (match.group(1) or match.group(2) or "").strip()
        if value and looks_like_check(value) and value not in found:
            found.append(value)
    return found


def observed_text(evidence_lines, commands):
    blob = "\n".join(evidence_lines)
    for command in commands:
        blob = blob.replace("`%s`" % command, " ")
        blob = blob.replace(command, " ")
    blob = re.sub(r"[`#>*_\-]+", " ", blob)
    return re.sub(r"\s+", " ", blob).strip()


def first_token(lines):
    for raw in lines:
        text = raw.strip().strip("`").lower()
        if text:
            return text.split()[0].strip(".,;:")
    return ""


def cited_ids(lines):
    ids = []
    for raw in lines:
        for item in ID_RE.findall(raw):
            if item not in ids:
                ids.append(item)
    return ids


def skill_placeholders():
    found = set()
    if SKILL_MD.is_file():
        try:
            text = SKILL_MD.read_text(encoding="utf-8")
        except OSError:
            text = ""
        for match in PLACEHOLDER_RE.findall(text):
            found.add(match)
    return found


def validate(text, target):
    errors = []
    lines = text.splitlines()
    if len(lines) > LINE_CAP:
        errors.append("note has %s lines; cap is %s" % (len(lines), LINE_CAP))
    if PLACEHOLDER_RE.search(text) or any(item in text for item in skill_placeholders()):
        errors.append("note copies the SKILL.md placeholder")
    found = sections(lines)
    for name in HEADINGS:
        if name not in found:
            if name == "next probe":
                errors.append("missing ## Next probe")
            else:
                errors.append("missing ## %s" % name.title())
    question = "\n".join(found.get("question") or []).strip()
    if "question" in found and not question:
        errors.append("question is empty")
    evidence_lines = found.get("evidence") or []
    evidence = "\n".join(evidence_lines)
    commands = commands_in(evidence)
    observed = observed_text(evidence_lines, commands)
    no_probe = bool(NO_PROBE_RE.search(evidence) or NO_PROBE_RE.search(text))
    if TRUST_RE.search(text) and (not commands or not observed):
        errors.append("unchecked claim presented as fact")
    if not no_probe:
        if not commands:
            errors.append("evidence needs at least one command")
        if not observed:
            errors.append("evidence needs observed output")
    recommendation = first_token(found.get("recommendation") or [])
    if "recommendation" in found and recommendation not in RECOMMENDATIONS:
        errors.append(
            "recommendation must be adopt, reject, or needs-more"
        )
    confidence = first_token(found.get("confidence") or [])
    if "confidence" in found and confidence not in CONFIDENCE:
        errors.append("confidence must be high, medium, or low")
    if no_probe and confidence == "high":
        errors.append("no-probe notes cannot use high confidence")
    next_probe = "\n".join(found.get("next probe") or []).strip()
    if "next probe" in found and not next_probe:
        errors.append("next probe is empty")
    known, present = known_ids(target)
    cited = cited_ids(found.get("affects") or [])
    if present:
        if not cited:
            errors.append("cite at least one GOALS.md or DESIGN-PRINCIPLES.md id")
        for item in cited:
            if item not in known:
                errors.append("cited id %s is not in GOALS.md or DESIGN-PRINCIPLES.md" % item)
    return errors


def main(argv):
    parsed = parse_args(argv)
    if parsed is None:
        return 1
    note, target, stdin = parsed
    text, errors = load_text(note, stdin)
    if text is not None:
        errors = validate(text, target)
    if errors:
        for message in errors:
            emit(message)
        return 1
    print("ok: research note valid")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
