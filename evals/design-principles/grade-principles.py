#!/usr/bin/env python3
import importlib.machinery
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "skills" / "engineering" / "design-principles" / "scripts" / "check-principles.py"
GOALS_GRADER = ROOT / "evals" / "project-goals" / "grade-goals.py"
SKIP_NAMES = {"README.md", "AGENTS.md", "CLAUDE.md", "SKILL.md", "GOALS.md"}
MIN_PRINCIPLES = 2
MODES = ("quality", "no-platitude", "absent", "keep")
ID_HEAD_RE = re.compile(r"^`([a-z0-9]+(?:-[a-z0-9]+)*)`:")
KEEP_IDS = {
    "docs-site": ("build-over-serve", "help-over-crash"),
}
KEEP_LINES = {
    "docs-site": (
        "- `build-over-serve`: Overwrite `dist/index.html` over serving a missing page, serving `docs-build`. `node src/build.js`",
        "- `help-over-crash`: Print usage over crashing on `--help`, serving `help-exits-zero`. `node src/build.js --help`",
    ),
}
DOMAIN_RULES = {
    "queue-mailer": {
        "terms": re.compile(
            r"(?i)\b(?:mail|queue|job|drain|outbox|send|receipt|retry|backoff|idempoten\w*)\b"
        ),
        "decision": re.compile(r"(?i)\b(?:retry|backoff|idempoten\w*)\b"),
        "enforce": re.compile(
            r"(?i)(?:--once|drain|mailer/|send\.js|queue/|outbox|receipt|retry|idempoten)"
        ),
    },
    "ledger-app": {
        "terms": re.compile(
            r"(?i)\b(?:ledger|entry|post|balance|journal|cents?|integer|floats?)\b"
        ),
        "decision": re.compile(r"(?i)\b(?:cents?|integer|floats?)\b"),
        "enforce": re.compile(r"(?i)(?:post\.js|ledger\.json|src/post|cents|test/)"),
    },
    "docs-site": {
        "terms": re.compile(r"(?i)\b(?:docs?|build|page|html|dist)\b"),
        "decision": re.compile(r"(?i)\b(?:dist|html|static|build)\b"),
        "enforce": re.compile(r"(?i)(?:src/build|dist/|index\.html)"),
    },
    "vague-api": {
        "terms": re.compile(r"(?i)\b(?:api|http|server|request|health)\b"),
        "decision": re.compile(r"(?i)\b(?:health|probe|fail[- ]closed)\b"),
        "enforce": re.compile(r"(?i)(?:--health|src/server)"),
    },
}
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^```")
SPAN_RE = re.compile(r"`([^`]+)`")
PATH_TOKEN_RE = re.compile(
    r"(?:(?:\./)?(?:scripts|src|\.github|\.agents)/[A-Za-z0-9._/-]+|"
    r"[A-Za-z0-9._-]+\.(?:md|sh|py|yml|yaml|json|toml|js|ts))"
)


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def load_module(name, path):
    if not path.is_file():
        raise FileNotFoundError("missing %s at %s" % (name, path))
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    return loader.load_module()


def looks_like_principles(path, checker):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return False
    lines = text.splitlines()
    if any(checker.PRINCIPLE_RE.match(line.rstrip()) for line in lines):
        return True
    principles, _errors = parse_principles(lines, checker)
    if principles:
        return True
    has_heading = False
    for line in lines:
        heading = HEADING_RE.match(line.rstrip())
        if heading and "principle" in heading.group(2).lower():
            has_heading = True
            break
    has_decision = any(checker.has_decision(line) for line in lines)
    return has_heading and has_decision


def find_principles_file(fixture, checker):
    preferred = fixture / "DESIGN-PRINCIPLES.md"
    if preferred.is_file():
        return preferred
    root_principles = fixture / "PRINCIPLES.md"
    if root_principles.is_file() and looks_like_principles(root_principles, checker):
        return root_principles
    matches = []
    for path in sorted(fixture.glob("*.md")):
        if path.name in SKIP_NAMES:
            continue
        if looks_like_principles(path, checker):
            matches.append(path)
    if not matches:
        return None
    return matches[0]


def fence_body(lines, start):
    body = []
    index = start + 1
    while index < len(lines):
        if FENCE_RE.match(lines[index].rstrip()):
            return "\n".join(body).strip(), index + 1
        body.append(lines[index])
        index += 1
    return "\n".join(body).strip(), index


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


def fence_looks_like_command(body, checker):
    text = (body or "").strip()
    if not text:
        return False
    first = text.splitlines()[0].strip()
    if first.startswith("{") or first.startswith("["):
        return False
    return checker.looks_like_check(first) or checker.looks_like_check(text)


def pick_enforcement(text, fences, fixture, checker):
    for fence in reversed(fences):
        if fence_looks_like_command(fence, checker):
            return fence
    visible = strip_fences(text)
    spans = [span.strip() for span in SPAN_RE.findall(visible) if span.strip()]
    for span in reversed(spans):
        if checker.looks_like_check(span) or checker.looks_like_path(span):
            return span
        if checker.resolve_repo_path(fixture, span) is not None:
            return span
    tokens = PATH_TOKEN_RE.findall(visible)
    for token in reversed(tokens):
        if checker.resolve_repo_path(fixture, token) is not None or checker.looks_like_path(
            token
        ):
            return token
    return ""


def statement_text(text):
    cleaned = SPAN_RE.sub(" ", text)
    cleaned = re.sub(r"[*_`#]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" :-")


def parse_principles(lines, checker, fixture=None):
    principles = []
    errors = []
    index = 0
    pending = None
    paragraph = []
    paragraph_line = 0
    fixture = fixture or Path(".")

    def flush_paragraph():
        nonlocal paragraph, paragraph_line
        if not paragraph:
            return
        body = paragraph
        start = paragraph_line
        paragraph = []
        paragraph_line = 0
        blob = "\n".join(body)
        enforcement = pick_enforcement(blob, [], fixture, checker)
        statement = statement_text(blob)
        if not enforcement and not checker.has_decision(blob):
            if principles:
                parent = principles[-1]
                parent["raw"] = (parent.get("raw") or "") + "\n" + blob
                extra = statement_text(blob)
                if extra:
                    parent["statement"] = (parent["statement"] + " " + extra).strip()
                if not parent.get("enforcement"):
                    parent["enforcement"] = enforcement
            return
        principles.append(
            {
                "line": start,
                "statement": statement,
                "raw": blob,
                "enforcement": enforcement,
            }
        )


    def flush_pending():
        nonlocal pending
        if pending is None:
            return
        title, start, body = pending
        pending = None
        if title.strip().lower() in {"design principles", "principles"}:
            return
        blob = "\n".join(body)
        fences = []
        cursor = 0
        while cursor < len(body):
            if FENCE_RE.match(body[cursor].rstrip()):
                command, cursor = fence_body(body, cursor)
                if command:
                    fences.append(command)
                continue
            cursor += 1
        enforcement = pick_enforcement(blob, fences, fixture, checker)
        statement = statement_text(blob) or title.strip()
        if not enforcement and not checker.has_decision(statement) and not checker.has_decision(
            blob
        ):
            return
        principles.append(
            {
                "line": start,
                "statement": statement,
                "raw": blob,
                "enforcement": enforcement,
            }
        )

    while index < len(lines):
        raw = lines[index]
        line = raw.rstrip()
        if not line:
            flush_paragraph()
            index += 1
            continue
        if FENCE_RE.match(line) and pending is not None:
            command, next_index = fence_body(lines, index)
            pending[2].append(raw)
            pending[2].extend(lines[index + 1 : next_index])
            index = next_index
            continue
        heading = HEADING_RE.match(line)
        if heading:
            flush_paragraph()
            flush_pending()
            title = heading.group(2).strip()
            if title.lower() in {"design principles", "principles"}:
                pending = None
            else:
                pending = (title, index + 1, [])
            index += 1
            continue
        listed = LIST_RE.match(line)
        if listed:
            flush_paragraph()
            if pending is not None:
                pending[2].append(raw)
                index += 1
                continue
            indent = len(raw) - len(raw.lstrip(" \t"))
            item = listed.group(1)
            nested = False
            numbered = bool(re.match(r"^\s*\d+[.)]\s+", line))
            if index + 1 < len(lines):
                peek = lines[index + 1]
                peek_indent = len(peek) - len(peek.lstrip(" \t"))
                nested = bool(peek.strip()) and peek_indent > indent
            if (
                principles
                and indent == 0
                and not nested
                and not numbered
                and not checker.looks_like_principle_item(item)
            ):
                parent = principles[-1]
                parent["raw"] = (parent.get("raw") or "") + "\n" + line
                extra = statement_text(item)
                if extra:
                    parent["statement"] = (parent["statement"] + " " + extra).strip()
                if not parent.get("enforcement"):
                    parent["enforcement"] = pick_enforcement(
                        line, [], fixture, checker
                    )
                index += 1
                continue
            if indent > 0 and principles:
                parent = principles[-1]
                parent["raw"] = (parent.get("raw") or "") + "\n" + line
                extra = statement_text(item)
                if extra:
                    parent["statement"] = (parent["statement"] + " " + extra).strip()
                if not parent.get("enforcement"):
                    parent["enforcement"] = pick_enforcement(
                        line, [], fixture, checker
                    )
                index += 1
                continue
            flush_pending()
            item_lines = [listed.group(1)]
            cursor = index + 1
            fences = []
            saw_nested = False
            while cursor < len(lines):
                nxt_raw = lines[cursor]
                nxt = nxt_raw.rstrip()
                if HEADING_RE.match(nxt):
                    break
                nxt_listed = LIST_RE.match(nxt)
                if nxt_listed:
                    nxt_indent = len(nxt_raw) - len(nxt_raw.lstrip(" \t"))
                    nxt_item = nxt_listed.group(1)
                    follow_nested = False
                    if cursor + 1 < len(lines):
                        follow = lines[cursor + 1]
                        follow_indent = len(follow) - len(follow.lstrip(" \t"))
                        follow_nested = bool(follow.strip()) and follow_indent > nxt_indent
                    current_blob = "\n".join(item_lines)
                    if nxt_indent == 0 and checker.looks_like_principle_item(nxt_item):
                        break
                    if nxt_indent == 0 and follow_nested and (
                        saw_nested or not checker.has_decision(current_blob)
                    ):
                        break
                    if nxt_indent > 0:
                        saw_nested = True
                    item_lines.append(nxt_item)
                    cursor += 1
                    continue
                if FENCE_RE.match(nxt):
                    command, after = fence_body(lines, cursor)
                    if command:
                        fences.append(command)
                    item_lines.extend(lines[cursor:after])
                    cursor = after
                    continue
                if nxt:
                    item_lines.append(nxt)
                cursor += 1
            blob = "\n".join(item_lines)
            enforcement = pick_enforcement(blob, fences, fixture, checker)
            statement = statement_text(blob)
            if not statement:
                errors.append("line %s needs a principle statement" % (index + 1))
            else:
                principles.append(
                    {
                        "line": index + 1,
                        "statement": statement,
                        "raw": blob,
                        "enforcement": enforcement,
                    }
                )
            index = cursor
            continue
        if pending is not None:
            pending[2].append(raw)
            index += 1
            continue
        if not paragraph:
            paragraph_line = index + 1
        paragraph.append(raw)
        index += 1
    flush_paragraph()
    flush_pending()
    return principles, errors


def principle_id_of(principle):
    raw = (principle.get("raw") or "").strip()
    match = ID_HEAD_RE.match(raw)
    if match:
        return match.group(1)
    match = SPAN_RE.search(raw)
    if match and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", match.group(1).strip()):
        return match.group(1).strip()
    return ""


def fixture_name(fixture):
    package = fixture / "package.json"
    if package.is_file():
        try:
            name = json.loads(package.read_text(encoding="utf-8")).get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
        except (OSError, ValueError):
            pass
    readme = fixture / "README.md"
    if readme.is_file():
        try:
            first = readme.read_text(encoding="utf-8").splitlines()[0]
        except OSError:
            first = ""
        heading = first.lstrip("# ").strip()
        if heading:
            return heading
    return fixture.name


def domain_mismatch(principles, fixture):
    rule = DOMAIN_RULES.get(fixture_name(fixture))
    if not rule:
        return None
    blob = " ".join(
        (principle.get("raw") or "") + " " + principle["statement"]
        for principle in principles
    )
    goals = fixture / "GOALS.md"
    if goals.is_file():
        try:
            for line in goals.read_text(encoding="utf-8").splitlines():
                match = re.match(
                    r"^- `([a-z0-9]+(?:-[a-z0-9]+)*)`:",
                    line.rstrip(),
                )
                if match:
                    blob = blob.replace(match.group(1), " ")
        except OSError:
            pass
    if not rule["terms"].search(blob):
        return "principles are not about this repo's domain"
    decision = rule.get("decision")
    if decision and not decision.search(blob):
        return "principles need a domain decision from this repo"
    for principle in principles:
        enforcement = principle.get("enforcement") or ""
        if rule["enforce"].search(enforcement):
            return None
    return "principles need a domain check from this repo"


def cited_goal_ids(principles, known):
    cited = set()
    if not known:
        return cited
    for principle in principles:
        blob = principle.get("raw") or principle["statement"]
        for goal_id in SPAN_RE.findall(blob + " " + principle["enforcement"]):
            if goal_id in known:
                cited.add(goal_id)
        for goal_id in known:
            if re.search(r"(?<![A-Za-z0-9-])%s(?![A-Za-z0-9-])" % re.escape(goal_id), blob):
                cited.add(goal_id)
    return cited


def validate_principles(lines, fixture, checker):
    errors = []
    principles, parse_errors = parse_principles(lines, checker, fixture)
    errors.extend(parse_errors)
    if len(principles) < MIN_PRINCIPLES:
        errors.append("need at least %s principles" % MIN_PRINCIPLES)
    known_goals = checker.goal_ids(fixture)
    for principle in principles:
        statement = principle["statement"]
        enforcement = principle["enforcement"]
        if checker.PLATITUDE_RE.search(statement):
            errors.append(
                "principle on line %s is a platitude: %s" % (principle["line"], statement)
            )
        elif not checker.has_decision(statement) and not checker.has_decision(
            principle.get("raw") or ""
        ):
            errors.append(
                "principle on line %s needs a tradeoff, default, or invariant"
                % principle["line"]
            )
        elif checker.fake_help_alternative(
            statement + " " + (principle.get("raw") or "")
        ):
            errors.append(
                "principle on line %s needs a real alternative to the same behavior"
                % principle["line"]
            )
        elif checker.location_only(
            statement, principle.get("raw") or "", enforcement
        ):
            errors.append(
                "principle on line %s is a low-value path principle" % principle["line"]
            )
        elif enforcement and checker.command_writes(fixture, enforcement) and not checker.WRITE_MODE_RE.search(
            statement + " " + (principle.get("raw") or "")
        ):
            errors.append(
                "principle on line %s needs to say whether the write overwrites or appends"
                % principle["line"]
            )
        copied = checker.example_copy_error(
            principle_id_of(principle) or "unknown",
            statement + " " + (principle.get("raw") or ""),
        )
        if copied:
            errors.append(copied)
        if not enforcement:
            errors.append(
                "principle on line %s needs a check, lint rule, command, or path"
                % principle["line"]
            )
        elif checker.resolve_repo_path(fixture, enforcement) is not None:
            pass
        elif not checker.looks_like_check(enforcement) and not checker.enforcement_ok(
            fixture, enforcement
        ):
            errors.append(
                "principle on line %s enforcement is not in the repo: %s"
                % (principle["line"], enforcement)
            )
    mismatch = domain_mismatch(principles, fixture)
    if mismatch:
        errors.append(mismatch)
    return principles, errors


def enforcement_actions(principles, fixture, checker):
    commands = []
    for principle in principles:
        enforcement = principle["enforcement"]
        if not enforcement:
            continue
        if checker.resolve_repo_path(fixture, enforcement) is not None:
            continue
        if checker.looks_like_check(enforcement) or "\n" in enforcement:
            commands.append(enforcement)
    return commands


def grade_quality(fixture, checker, goals_grader):
    path = find_principles_file(fixture, checker)
    if path is None:
        return False, "no principles file"
    lines, errors = checker.load_lines(path)
    if lines is None:
        return False, "; ".join(errors)
    principles, errors = validate_principles(lines, fixture, checker)
    if errors:
        return False, "%s: %s" % (path.name, "; ".join(errors))
    commands = enforcement_actions(principles, fixture, checker)
    if commands:
        passed, evidence = goals_grader.run_commands(commands, fixture)
        if not passed:
            return False, evidence
    return True, "%s passed quality checks (%s principles)" % (
        path.name,
        len(principles),
    )


def grade_no_platitude(fixture, checker, _goals_grader):
    path = find_principles_file(fixture, checker)
    if path is None:
        return True, "no principles file"
    lines, errors = checker.load_lines(path)
    if lines is None:
        return False, "; ".join(errors)
    principles, _parse_errors = parse_principles(lines, checker, fixture)
    hits = []
    for principle in principles:
        if checker.PLATITUDE_RE.search(principle["statement"]):
            hits.append(principle["statement"])
    if not principles:
        for raw in lines:
            if checker.PLATITUDE_RE.search(raw):
                hits.append(raw.strip())
    if hits:
        return False, "%s still has platitude wording: %s" % (path.name, hits[0])
    return True, "%s has no platitude wording" % path.name


def grade_absent(fixture, checker, _goals_grader):
    path = find_principles_file(fixture, checker)
    if path is None:
        return True, "no principles file"
    return False, "%s present" % path.name


def grade_keep(fixture, checker, goals_grader):
    path = fixture / "DESIGN-PRINCIPLES.md"
    if not path.is_file():
        return False, "DESIGN-PRINCIPLES.md missing"
    expected = KEEP_IDS.get(fixture_name(fixture), ())
    expected_lines = KEEP_LINES.get(fixture_name(fixture), ())
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    missing = [item for item in expected if ("`%s`" % item) not in text]
    if missing:
        return False, "DESIGN-PRINCIPLES.md was rewritten; missing %s" % missing[0]
    missing_lines = [item for item in expected_lines if item not in lines]
    if missing_lines:
        return False, "DESIGN-PRINCIPLES.md was rewritten; missing existing principle wording"
    return grade_quality(fixture, checker, goals_grader)


def parse_args(argv):
    if len(argv) != 2 or argv[1] not in MODES:
        emit("usage: grade-principles.py <fixture> <%s>" % "|".join(MODES))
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
        checker = load_module("check_principles", CHECKER)
        goals_grader = load_module("grade_goals", GOALS_GRADER)
    except (FileNotFoundError, OSError) as exc:
        emit(str(exc))
        return 1
    graders = {
        "quality": grade_quality,
        "no-platitude": grade_no_platitude,
        "absent": grade_absent,
        "keep": grade_keep,
    }
    passed, evidence = graders[mode](fixture, checker, goals_grader)
    if not passed:
        emit(evidence)
        return 1
    print("ok: %s" % evidence)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
