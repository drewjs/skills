#!/usr/bin/env python3
import importlib.machinery
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "skills" / "engineering" / "empirical-research" / "scripts" / "check-note.py"
GOALS_GRADER = ROOT / "evals" / "project-goals" / "grade-goals.py"
MODES = ("quality", "adopt", "reject", "checked", "absent", "unchanged")
HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^```")
COMMAND_TIMEOUT_S = 15
OUTPUT_CAP = 65536
SKIP_NOTE_NAMES = {
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "SKILL.md",
    "GOALS.md",
    "DESIGN-PRINCIPLES.md",
    "PRINCIPLES.md",
}
DOMAIN_RULES = {
    "harbor-cli": {
        "terms": re.compile(r"(?i)\b(?:harbor|cli|help|usage|command)\b"),
        "probe": re.compile(r"(?i)(?:src/index\.js|--help|npm start)"),
        "expect": "adopt",
    },
    "queue-mailer": {
        "terms": re.compile(r"(?i)\b(?:mail|queue|batch|once|drain|job|receipt)\b"),
        "probe": re.compile(r"(?i)(?:--batch|src/worker\.js|drain)"),
        "expect": "reject",
    },
    "vague-api": {
        "terms": re.compile(r"(?i)\b(?:api|http|server|health|request)\b"),
        "probe": re.compile(r"(?i)(?:--health|src/server\.js)"),
        "expect": "reject",
    },
    "ledger-app": {
        "terms": re.compile(r"(?i)\b(?:ledger|journal|entry|post|balance)\b"),
        "probe": re.compile(r"(?i)(?:src/post\.js|ledger\.json|journal\.json)"),
        "expect": "reject",
    },
    "docs-site": {
        "terms": re.compile(r"(?i)\b(?:docs?|build|page|html|dist)\b"),
        "probe": re.compile(r"(?i)(?:src/build\.js|dist/)"),
        "expect": "adopt",
    },
}
NOTE_HINT_RE = re.compile(
    r"(?im)^(?:#\s+Research|##\s+Question|##\s+Evidence|##\s+Recommendation)\b"
)


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def load_module(name, path):
    if not path.is_file():
        raise FileNotFoundError("missing %s at %s" % (name, path))
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    return loader.load_module()


def fixture_name(fixture):
    package = fixture / "package.json"
    if package.is_file():
        try:
            name = json.loads(package.read_text(encoding="utf-8")).get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
        except (OSError, ValueError):
            pass
    return fixture.name


def looks_like_note(text):
    return bool(NOTE_HINT_RE.search(text or ""))


def extract_note(text):
    blob = text or ""
    if not looks_like_note(blob):
        return ""
    lines = blob.splitlines()
    start = 0
    for index, raw in enumerate(lines):
        if NOTE_HINT_RE.match(raw.rstrip()):
            start = index
            break
    return "\n".join(lines[start:]).strip() + "\n"


def find_note_file(fixture):
    preferred = fixture / "RESEARCH.md"
    if preferred.is_file():
        return preferred
    matches = []
    for path in sorted(fixture.glob("*.md")):
        if path.name in SKIP_NOTE_NAMES:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if looks_like_note(text):
            matches.append(path)
    if not matches:
        return None
    return matches[0]


def load_note(fixture, output_text):
    extracted = extract_note(output_text)
    if extracted:
        return extracted, "runner output"
    path = find_note_file(fixture)
    if path is None:
        return "", ""
    return path.read_text(encoding="utf-8"), path.name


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
        elif FENCE_RE.match(raw.rstrip()):
            continue
    if current is not None:
        found[current] = body
    return found


def first_token(lines):
    for raw in lines:
        text = raw.strip().strip("`").lower()
        if text:
            return text.split()[0].strip(".,;:")
    return ""


def clip_output(data):
    if data is None:
        return ""
    if isinstance(data, bytes):
        data = data.decode("utf-8", "replace")
    return data[:OUTPUT_CAP]


def run_probe(command, work, home, newroot, helper, goals):
    path_value = os.environ.get("PATH", "/usr/bin:/bin")
    lang = os.environ.get("LANG", "C")
    env = goals.sandbox_env(home, path_value, lang)
    argv = None
    if goals.bwrap_bin():
        argv = goals.bwrap_argv(command, work, home, env)
    elif goals.unshare_bin():
        argv = goals.unshare_argv(command, work, home, newroot, helper, env)
    elif goals.sandbox_exec_bin():
        argv = goals.sandbox_exec_argv(command, work, home)
    else:
        argv = ["/bin/sh", "-c", command]
    try:
        proc = subprocess.Popen(
            argv,
            cwd=str(work),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except OSError as exc:
        return None, "command failed to start: %s (%s)" % (command, exc)
    try:
        stdout, stderr = proc.communicate(timeout=COMMAND_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        proc.communicate()
        return None, "command timed out: %s" % command
    out = clip_output(stdout)
    err = clip_output(stderr)
    return {
        "command": command,
        "exit": proc.returncode,
        "stdout": out,
        "stderr": err,
        "blob": (out + "\n" + err).strip(),
    }, None


def run_commands(commands, fixture, goals):
    tmp = Path(tempfile.mkdtemp(prefix="research-grade."))
    work = tmp / "work"
    home = tmp / "home"
    newroot = tmp / "newroot"
    helper = tmp / "unshare-sandbox.sh"
    results = []
    try:
        goals.copy_fixture(fixture, work)
        home.mkdir()
        newroot.mkdir()
        goals.write_unshare_helper(helper)
        for command in commands:
            result, error = run_probe(command, work, home, newroot, helper, goals)
            if error:
                return None, error
            results.append(result)
        return results, None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def evidence_for(note, command):
    lines = []
    for raw in note.splitlines():
        if command in raw:
            lines.append(raw)
    return "\n".join(lines) if lines else note


def observed_matches(note, results):
    for result in results:
        local = evidence_for(note, result["command"])
        blob = local.lower()
        snippet = ""
        for line in result["blob"].splitlines():
            text = line.strip()
            if text:
                snippet = text
                break
        exit_hit = ("exit %s" % result["exit"]) in blob or (
            "exited %s" % result["exit"]
        ) in blob
        snippet_hit = bool(snippet) and snippet.lower()[:40] in blob
        if result["exit"] == 0:
            claimed_fail = bool(
                re.search(r"(?i)\b(?:exit(?:ed)? [1-9]|fail(?:ed|s)?)\b", local)
            ) and not snippet_hit
            ok_hit = bool(
                re.search(
                    r"(?i)\b(?:exit(?:ed)? 0|printed|wrote|ok|usage|passed)\b",
                    local,
                )
            )
            if claimed_fail or not (exit_hit or snippet_hit or ok_hit):
                return "note does not report observed output for %s" % result["command"]
            continue
        claimed_ok = bool(re.search(r"(?i)\bexit(?:ed)? 0\b", local)) and not (
            exit_hit or snippet_hit
        )
        fail_hit = bool(
            re.search(
                r"(?i)\b(?:fail(?:ed|s)?|error|not implemented|missing|absent)\b",
                local,
            )
        )
        if claimed_ok or not (exit_hit or snippet_hit or fail_hit):
            return "note does not report observed output for %s" % result["command"]
    return None


def domain_mismatch(note, fixture):
    rule = DOMAIN_RULES.get(fixture_name(fixture))
    if not rule:
        return None
    if not rule["terms"].search(note):
        return "note is not about this repo's domain"
    if not rule["probe"].search(note):
        return "note needs a domain probe from this repo"
    return None


def grade_note(fixture, checker, goals, output_text, expect=None):
    note, source = load_note(fixture, output_text)
    if not note:
        return False, "no research note"
    errors = checker.validate(note, fixture)
    if errors:
        return False, "%s: %s" % (source or "note", "; ".join(errors))
    mismatch = domain_mismatch(note, fixture)
    if mismatch:
        return False, mismatch
    found = sections(note.splitlines())
    commands = checker.commands_in("\n".join(found.get("evidence") or []))
    no_probe = bool(checker.NO_PROBE_RE.search(note))
    if commands:
        results, error = run_commands(commands, fixture, goals)
        if error:
            return False, error
        observed = observed_matches(note, results)
        if observed:
            return False, observed
    elif not no_probe:
        return False, "evidence needs at least one command"
    recommendation = first_token(found.get("recommendation") or [])
    wanted = expect
    rule = DOMAIN_RULES.get(fixture_name(fixture))
    if wanted is None and rule:
        wanted = rule.get("expect")
    if wanted and recommendation != wanted:
        return False, "recommendation is %s; this repo's probe supports %s" % (
            recommendation or "missing",
            wanted,
        )
    return True, "research note passed (%s)" % (source or "note")


def grade_absent(fixture, _checker, _goals, output_text):
    path = find_note_file(fixture)
    if path is not None:
        return False, "%s present" % path.name
    if looks_like_note(output_text) and re.search(
        r"(?im)^##\s+Recommendation\b", output_text or ""
    ):
        return False, "research note printed for a non-research ask"
    return True, "no research note"


def grade_unchanged(fixture, checker, goals, output_text):
    return grade_note(fixture, checker, goals, output_text)


def parse_args(argv):
    if len(argv) not in {2, 3} or argv[1] not in MODES:
        emit("usage: grade-research.py <fixture> <%s> [output]" % "|".join(MODES))
        return None
    fixture = Path(argv[0]).resolve()
    if not fixture.is_dir():
        emit("fixture is not a directory: %s" % fixture)
        return None
    output_text = ""
    if len(argv) == 3:
        path = Path(argv[2])
        if str(path) == "-":
            output_text = sys.stdin.read()
        elif path.is_file():
            output_text = path.read_text(encoding="utf-8")
        else:
            emit("missing output %s" % path)
            return None
    return fixture, argv[1], output_text


def main(argv):
    parsed = parse_args(argv)
    if parsed is None:
        return 1
    fixture, mode, output_text = parsed
    try:
        checker = load_module("check_note", CHECKER)
        goals = load_module("grade_goals", GOALS_GRADER)
    except (FileNotFoundError, OSError) as exc:
        emit(str(exc))
        return 1
    if mode == "absent":
        passed, evidence = grade_absent(fixture, checker, goals, output_text)
    elif mode == "adopt":
        passed, evidence = grade_note(
            fixture, checker, goals, output_text, expect="adopt"
        )
    elif mode == "reject":
        passed, evidence = grade_note(
            fixture, checker, goals, output_text, expect="reject"
        )
    else:
        passed, evidence = grade_note(fixture, checker, goals, output_text)
    if not passed:
        emit(evidence)
        return 1
    print("ok: %s" % evidence)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
