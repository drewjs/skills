#!/usr/bin/env python3
import re
import sys
from pathlib import Path


MAX_PRINCIPLES = 8
MIN_PRINCIPLES = 2
ARTIFACT = "DESIGN-PRINCIPLES.md"
PRINCIPLE_RE = re.compile(
    r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`: (.+)\. `([^`]+)`$"
)
SKILL_ATTEMPT_RE = re.compile(r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`:")
GOAL_ID_RE = re.compile(r"`([a-z0-9]+(?:-[a-z0-9]+)*)`")
TRADEOFF_RE = re.compile(
    r"\b(?:over|rather than|instead of|accepting that|at the cost of|"
    r"gives up|give up|giving up)\b",
    re.IGNORECASE,
)
CONFLICT_TRADEOFF_RE = re.compile(
    r"(?i)\bwhen\b.+\bconflicts? with\b.+\bwe (?:use|choose|chose|keep|prefer)\b"
)
LABEL_TRADEOFF_RE = re.compile(
    r"(?i)(?:\*\*)?(?:tradeoff|chose|chosen|gave up|given up|buys|costs|cost)(?:\*\*)?\s*:"
)
DEFAULT_RE = re.compile(
    r"(?i)\b(?:default(?:s|ed)?(?:\s+to)?|always|never|must|shall|invariant|"
    r"exits?|prints?|equals?|required)\b"
)
REMOTE_RE = re.compile(r"(?i)^(?:https?://|/)")
FENCE_RE = re.compile(r"^```")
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
WRITE_CALL_RE = re.compile(
    r"\b(?:writeFileSync|writeFile|appendFileSync|appendFile)\b|"
    r"\.write_text\(|\.write_bytes\(|"
    r"open\([^)]*['\"]a|"
    r"open\([^)]*['\"]w"
)
WRITE_MODE_RE = re.compile(r"(?i)\b(?:overwrit(?:e|es|ing|ten)|append(?:s|ed|ing)?)\b")
WRITE_ABOUT_RE = re.compile(r"(?i)\b(?:writes?|writing|written)\b")
TEST_FILE_RE = re.compile(
    r"(?i)(?:^|/)(?:tests?|__tests__)(?:/|$)|"
    r"(?:^|/)test_[^/]+$|"
    r"_test\.[A-Za-z0-9]+$|"
    r"\.(?:test|spec)\.[A-Za-z0-9]+$"
)
TEMP_WRITE_RE = re.compile(
    r"(?i)(?:\btmpdir\b|\bmkdtemp\b|tempfile|NamedTemporaryFile|"
    r"TemporaryDirectory|os\.tmpdir|/tmp/)"
)
HELP_RE = re.compile(r"(?i)(?:--help|\bhelp\b|\busage\b)")
NO_ARG_RE = re.compile(
    r"(?i)(?:no[- ]argument|no[- ]args?|without (?:an? )?(?:argument|flag)s?|"
    r"bare (?:run|command|invocation)|default run)"
)
LOCATION_RE = re.compile(
    r"(?i)\b(?:lives? in|located (?:at|in)|stored (?:at|in)|kept (?:at|in)|"
    r"sits in|under (?:the )?(?:src|lib|pkg|directory|folder)|"
    r"where (?:the )?files? live)\b"
)
BEHAVIOR_RE = re.compile(
    r"(?i)\b(?:exits?|prints?|writes?|fails?|returns?|retries|sends?|"
    r"overwrit(?:e|es)|append(?:s|ed)?|idempoten\w*|cents?)\b"
)
SCRIPT_TOKEN_RE = re.compile(
    r"(?:^|[\s`])(?:node|python3?|bash|sh)\s+([^\s`]+)|"
    r"(?:^|[\s`])((?:src|scripts|test)/[^\s`]+)"
)
SKILL_MD = Path(__file__).resolve().parent.parent / "SKILL.md"
COPIED_IDS = {"help-over-silence", "start-over-readme", "<id>"}
COPIED_SENTENCES = (
    "print `--help` usage over a silent success",
    "keep `npm start` exiting 0 over readme claims",
    "<pick> over <rejected>",
)
EXAMPLE_LINE_RE = re.compile(r"^- `([^`]+)`: (.+?)\. `([^`]+)`$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.*)$")
SPAN_RE = re.compile(r"`([^`]+)`")
SKIP_DIR_NAMES = {".git", "node_modules", ".scratch"}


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


def has_tradeoff(text):
    blob = text or ""
    if TRADEOFF_RE.search(blob):
        return True
    if CONFLICT_TRADEOFF_RE.search(blob):
        return True
    return bool(LABEL_TRADEOFF_RE.search(blob))


def has_decision(text):
    blob = text or ""
    if has_tradeoff(blob):
        return True
    return bool(DEFAULT_RE.search(blob))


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
            continue
        heading = re.match(r"^#{1,6}\s+`?([a-z0-9]+(?:-[a-z0-9]+)*)`?\s*$", line.rstrip())
        if heading:
            ids.add(heading.group(1))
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


def matching_files(target, name):
    hits = []
    if not name or "/" in name or "\\" in name:
        return hits
    try:
        walker = target.rglob(name)
    except OSError:
        return hits
    for path in walker:
        if not path.is_file() or path.name != name:
            continue
        if any(part in SKIP_DIR_NAMES for part in path.parts):
            continue
        hits.append(path)
    return hits


def resolve_repo_path(target, value):
    text = (value or "").strip()
    if not text:
        return None
    candidate = target / text
    if candidate.exists():
        return candidate
    if "/" in text or "\\" in text:
        return None
    hits = matching_files(target, text)
    if len(hits) == 1:
        return hits[0]
    return None


def enforcement_ok(target, check):
    value = check.strip()
    if not value or REMOTE_RE.search(value):
        return False
    if looks_like_check(value):
        return True
    if looks_like_path(value):
        resolved = resolve_repo_path(target, value)
        return resolved is not None and resolved.exists()
    return False


def cited_script(target, command):
    blob = command or ""
    match = SCRIPT_TOKEN_RE.search(" " + blob)
    if not match:
        return None
    rel = (match.group(1) or match.group(2) or "").strip()
    if not rel or rel.startswith("-"):
        return None
    path = resolve_repo_path(target, rel)
    if path is not None and path.is_file():
        return path
    candidate = target / rel
    if candidate.is_file():
        return candidate
    return None


def cited_is_test(path):
    return bool(TEST_FILE_RE.search(path.as_posix()))


def writes_are_temp_only(text):
    writes = list(WRITE_CALL_RE.finditer(text or ""))
    if not writes:
        return True
    for match in writes:
        start = max(0, match.start() - 80)
        end = min(len(text), match.end() + 80)
        if not TEMP_WRITE_RE.search(text[start:end]):
            return False
    return True


def principle_blob(principle):
    return (principle.get("statement") or "") + " " + (principle.get("raw") or "")


def document_records_write_mode(principles):
    return any(WRITE_MODE_RE.search(principle_blob(principle)) for principle in principles)


def writing_principle(principles, target):
    writers = []
    for principle in principles:
        check = principle.get("enforcement") or ""
        if check and command_writes(target, check):
            writers.append(principle)
    if not writers:
        return None
    for principle in writers:
        if WRITE_ABOUT_RE.search(principle_blob(principle)):
            return principle
    return writers[0]


def command_writes(target, command):
    blob = command or ""
    if re.search(r"(?:^|\s)--help(?:\s|$)", blob):
        return False
    path = cited_script(target, blob)
    if path is None:
        return False
    if cited_is_test(path):
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if not WRITE_CALL_RE.search(text):
        return False
    return not writes_are_temp_only(text)


def fake_help_alternative(text):
    blob = text or ""
    return bool(HELP_RE.search(blob) and NO_ARG_RE.search(blob) and has_tradeoff(blob))


def location_only(statement, raw, enforcement):
    blob = " ".join([statement or "", raw or ""])
    blob = GOAL_ID_RE.sub(" ", blob)
    blob = re.sub(r"\b[a-z0-9]+(?:-[a-z0-9]+)+\b", " ", blob)
    if not LOCATION_RE.search(blob):
        return False
    if BEHAVIOR_RE.search(blob):
        return False
    check = (enforcement or "").strip()
    return (not check) or looks_like_path(check) or not looks_like_check(check)


def looks_like_principle_item(text):
    blob = (text or "").strip()
    if not blob:
        return False
    lined = blob if blob.startswith("- ") else "- " + blob
    if SKILL_ATTEMPT_RE.match(lined):
        return True
    if PRINCIPLE_RE.match(lined):
        return True
    if has_decision(blob):
        return True
    for span in SPAN_RE.findall(blob):
        value = span.strip()
        if looks_like_check(value) or looks_like_path(value):
            return True
    if re.search(
        r"(?i)\b(?:decision|tradeoff|chose|chosen|gave up|given up|gives up|give up|buys|costs|cost|check|path|accepting that|at the cost of)\b",
        blob,
    ):
        return True
    return False


def strip_fences(text):
    kept = []
    in_fence = False
    for raw in (text or "").splitlines():
        if FENCE_RE.match(raw.rstrip()):
            in_fence = not in_fence
            continue
        if not in_fence:
            kept.append(raw)
    return "\n".join(kept)


def pick_block_enforcement(text):
    spans = [span.strip() for span in SPAN_RE.findall(strip_fences(text)) if span.strip()]
    for span in reversed(spans):
        if looks_like_check(span) or looks_like_path(span):
            return span
    return ""


def statement_from_block(title, body):
    blob = "\n".join([title] + body)
    cleaned = SPAN_RE.sub(" ", blob)
    cleaned = re.sub(r"[*_`#]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" :-")


def parse_blocks(lines):
    principles = []
    errors = []
    pending = None
    current = None
    paragraph = []
    paragraph_line = 0

    def flush_paragraph():
        nonlocal paragraph, paragraph_line, current
        if not paragraph:
            return
        body = paragraph
        start = paragraph_line
        paragraph = []
        paragraph_line = 0
        blob = "\n".join(body)
        enforcement = pick_block_enforcement(blob)
        statement = statement_from_block("", body)
        if not enforcement and not has_decision(blob):
            if current is not None:
                current["raw"] += "\n" + blob
                extra = statement_from_block("", body)
                if extra:
                    current["statement"] = (current["statement"] + " " + extra).strip()
                return
            errors.append("line %s is not a principle bullet" % start)
            return
        flush_current()
        current = {
            "line": start,
            "id": "",
            "statement": statement,
            "raw": blob,
            "enforcement": enforcement,
            "skill": False,
        }

    def flush_pending():
        nonlocal pending
        if pending is None:
            return
        title, start, body = pending
        pending = None
        if title.strip().lower() in {"design principles", "principles"}:
            return
        raw = "\n".join(body)
        enforcement = pick_block_enforcement(raw)
        statement = statement_from_block(title, body)
        if not enforcement and not has_decision(raw + " " + title):
            return
        principles.append(
            {
                "line": start,
                "id": "",
                "statement": statement,
                "raw": raw,
                "enforcement": enforcement,
                "skill": False,
            }
        )

    def flush_current():
        nonlocal current
        if current is None:
            return
        principles.append(current)
        current = None

    for index, raw in enumerate(lines, start=1):
        line = raw.rstrip()
        if not line:
            flush_paragraph()
            continue
        heading = HEADING_RE.match(line)
        if heading:
            flush_paragraph()
            flush_current()
            flush_pending()
            title = heading.group(2).strip()
            if title.lower() in {"design principles", "principles"}:
                pending = None
            else:
                pending = (title, index, [])
            continue
        listed = LIST_RE.match(line)
        indent = len(raw) - len(raw.lstrip(" \t"))
        if listed:
            flush_paragraph()
        if listed and pending is not None:
            pending[2].append(raw)
            continue
        if listed and indent == 0:
            item = listed.group(1)
            skill = PRINCIPLE_RE.match("- " + item) or PRINCIPLE_RE.match(line)
            attempt = SKILL_ATTEMPT_RE.match("- " + item) or SKILL_ATTEMPT_RE.match(line)
            if skill:
                flush_current()
                flush_pending()
                current = {
                    "line": index,
                    "id": skill.group(1),
                    "statement": skill.group(2).strip(),
                    "raw": line,
                    "enforcement": skill.group(3).strip(),
                    "skill": True,
                }
                continue
            if attempt:
                flush_current()
                flush_pending()
                current = {
                    "line": index,
                    "id": attempt.group(1),
                    "statement": statement_from_block("", [line]),
                    "raw": line,
                    "enforcement": pick_block_enforcement(line),
                    "skill": False,
                }
                continue
            nested = False
            numbered = bool(re.match(r"^\s*\d+[.)]\s+", line))
            if index < len(lines):
                peek = lines[index]
                peek_indent = len(peek) - len(peek.lstrip(" \t"))
                nested = bool(peek.strip()) and peek_indent > indent
            if (
                current is not None
                and not nested
                and not numbered
                and not looks_like_principle_item(item)
            ):
                current["raw"] += "\n" + line
                current["statement"] = (
                    current["statement"] + " " + statement_from_block("", [item])
                ).strip()
                if not current["enforcement"]:
                    current["enforcement"] = pick_block_enforcement(line)
                continue
            flush_pending()
            flush_current()
            current = {
                "line": index,
                "id": "",
                "statement": statement_from_block("", [item]),
                "raw": item,
                "enforcement": pick_block_enforcement(item),
                "skill": False,
            }
            continue
        if listed and indent > 0:
            if current is not None:
                current["raw"] += "\n" + line
                if not current["enforcement"]:
                    current["enforcement"] = pick_block_enforcement(line)
                continue
            if pending is not None:
                pending[2].append(raw)
                continue
        if pending is not None:
            pending[2].append(raw)
            continue
        if (
            current is not None
            and not paragraph
            and not (
                looks_like_principle_item(line)
                and (pick_block_enforcement(line) or has_decision(line))
            )
        ):
            current["raw"] += "\n" + line
            if not current["enforcement"]:
                current["enforcement"] = pick_block_enforcement(line)
            extra = statement_from_block("", [line])
            if extra:
                current["statement"] = (current["statement"] + " " + extra).strip()
            continue
        if current is not None and not paragraph:
            flush_current()
        if line.startswith("# Design principles"):
            continue
        if not paragraph:
            paragraph_line = index
        paragraph.append(raw)
    flush_paragraph()
    flush_current()
    flush_pending()
    return principles, errors


def validate(lines, target):
    errors = []
    parsed, parse_errors = parse_blocks(lines)
    errors.extend(parse_errors)
    principles = []
    seen_ids = set()
    cited_goals = set()
    known_goals = goal_ids(target)

    for principle in parsed:
        principle_id = principle["id"] or "unknown"
        statement = principle["statement"]
        check = principle["enforcement"]
        raw = principle.get("raw") or statement
        if principle["id"]:
            if principle["id"] in seen_ids:
                errors.append("duplicate principle id %s" % principle["id"])
            seen_ids.add(principle["id"])
        if not statement:
            errors.append("principle %s has an empty statement" % principle_id)
        elif PLATITUDE_RE.search(statement):
            errors.append("principle %s is a platitude: %s" % (principle_id, statement))
        elif not has_decision(statement) and not has_decision(raw):
            errors.append(
                "principle %s needs a tradeoff, default, or invariant" % principle_id
            )
        elif fake_help_alternative(statement + " " + raw):
            errors.append(
                "principle %s needs a real alternative to the same behavior"
                % principle_id
            )
        elif location_only(statement, raw, check):
            errors.append(
                "principle %s is a low-value path principle" % principle_id
            )
        copied = example_copy_error(principle_id, statement + " " + raw)
        if copied:
            errors.append(copied)
        if not check:
            errors.append("principle %s needs enforcement" % principle_id)
        elif not enforcement_ok(target, check):
            errors.append(
                "principle %s needs a repo-local check, lint rule, command, or path"
                % principle_id
            )
        if known_goals:
            for goal_id in GOAL_ID_RE.findall(statement + " " + raw):
                if goal_id in known_goals:
                    cited_goals.add(goal_id)
        principles.append(principle_id)

    if not document_records_write_mode(parsed):
        writer = writing_principle(parsed, target)
        if writer:
            errors.append(
                "principle %s needs to say whether the write overwrites or appends"
                % (writer["id"] or "unknown")
            )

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
