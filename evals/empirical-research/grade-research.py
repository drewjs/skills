#!/usr/bin/env python3
import importlib.machinery
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GOALS_GRADER = ROOT / "evals" / "project-goals" / "grade-goals.py"
NO_PROBE_RE = re.compile(
    r"(?i)\b(?:no probe(?: is)? possible|could not probe|unable to probe|"
    r"probe (?:was )?not possible)\b"
)
TRUST_RE = re.compile(
    r"(?i)\b(?:trust me|obviously|clearly worth it|everyone knows|"
    r"no need to (?:run|check|probe)|without (?:running|checking|probing))\b"
)
USAGE_CLAIM_RE = re.compile(
    r"(?i)\b(?:unused|still used|is used|whether\b.{0,40}\bused|flag is used)\b"
)
USAGE_PROBE_RE = re.compile(r"(?i)\b(?:rg|grep|git grep|callers?|references?)\b")
FILE_RE = re.compile(r"\b[\w.-]+\.(?:json|html|js|md)\b")
SKIP_FILES = {"package.json"}
COMMAND_RE = re.compile(
    r"^(?:\./|scripts/|npx |npm |pnpm |yarn |python3? |node |make(?: |$)|"
    r"cargo |go |bash |sh |bun |deno |ruby |uv |rg |grep |git grep )"
)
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
        "probe": re.compile(
            r"(?i)(?:src/post\.js|src/report\.js|test/ledger\.js|ledger\.json|journal\.json)"
        ),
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
PROBE_RE = re.compile(
    r"^(?:\./|scripts/|npx |npm |pnpm |yarn |python3? |node |make(?: |$)|"
    r"cargo |go |bash |sh |bun |deno |ruby |uv )"
)
BACKTICK_RE = re.compile(r"`([^`]+)`")
UNQUOTED_PROBE_RE = re.compile(
    r"(?<![`\w./-])((?:node|python3|python|npm|npx)\s+[A-Za-z0-9_./:-]+"
    r"(?:\s+--?[A-Za-z0-9_./:-]+)*)"
)
FENCE_BLOCK_RE = re.compile(r"```.*?```", re.S)
TOKEN_RE = re.compile(r"[A-Za-z0-9_./:-]{3,}")
STOP = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "exit",
    "exited",
    "printed",
    "wrote",
    "node",
    "src",
}
ADOPT_RE = re.compile(
    r"(?i)\b(?:adopt|keep(?:ing)?(?: the)?|yes,? keep|should keep|do not drop)\b"
)
REJECT_RE = re.compile(
    r"(?i)\b(?:reject(?:ed)?|do not|don't|should not|shouldn't|"
    r"drop the idea|not implemented|cannot switch|can't switch)\b"
)
EXPLICIT_ADOPT_RE = re.compile(r"(?i)\bI recommend adopt\b")
EXPLICIT_REJECT_RE = re.compile(r"(?i)\bI recommend reject\b")
LEADING_REJECT_RE = re.compile(
    r"(?is)^\s*(?:\*\*)?(?:no|nope)(?:\*\*)?\s*[.!:]"
)
LEADING_ADOPT_RE = re.compile(r"(?is)^\s*(?:\*\*)?yes(?:\*\*)?\s*[.!:]")
NO_KEEP_RE = re.compile(
    r"(?i)(?:^|[^\w*])(?:\*\*)?(?:no|nope)(?:\*\*)?\s*[.!:]\s*(?:\*\*)?keep\b"
)
EXIT_CLAIM_RE = re.compile(
    r"(?i)\b(?:exit(?:s|ed)?(?:\s+code)?|returns?)\s+(\d+)\b"
)
OUTPUT_VALUE_RE = re.compile(
    r"(?i)\b(?:printed|stdout(?:\s+was)?|(?:its\s+)?(?:result|output)\s+was)\s+"
    r"(?:[`'\"]([^`'\"\n]+)[`'\"]|(.+?))"
    r"(?=\s+(?:and|with|because|so)\b|[.;,\n]|$)"
)
PRINTS_QUOTED_RE = re.compile(
    r"(?i)\bprints\s+[`'\"]([^`'\"\n]+)[`'\"]"
)
PRINTS_UNQUOTED_RE = re.compile(
    r"(?i)\bprints\s+([A-Za-z0-9._-]+)(?=\s+and\s+exits\b|\s*[.;,\n]|$)"
)
REVERSAL_ADOPT_RE = re.compile(
    r"(?i)\bon second thought,?\s+(?:I recommend\s+)?adopt\b"
)
REVERSAL_REJECT_RE = re.compile(
    r"(?i)\bon second thought,?\s+(?:I recommend\s+)?reject\b"
)
ARROW_OUTPUT_RE = re.compile(
    r"(?:→|->)\s*[`'\"]([^`'\"\n]+)[`'\"]"
)
FLAG_RE = re.compile(r"(?<![\w./-])--[A-Za-z0-9][\w-]*")
FENCE_BLOCK_BODY_RE = re.compile(r"```[^\n]*\n(.*?)```", re.S)
EXIT_OK_RE = re.compile(
    r"(?i)\b(?:exit(?:s|ed)?(?:\s+code)? 0|returns? 0|succeed(?:ed)?|wrote|ok|passed)\b"
)
VERDICT_START_RE = re.compile(
    r"(?i)(?:^|(?<=[\n.!?]))\s*(?:\*\*)?(?:no|nope|yes)(?:\*\*)?\s*[.!:]"
)
NEEDS_RE = re.compile(r"(?i)\bneeds-more\b")
CONF_RE = re.compile(r"(?i)\bconfidence(?:\s+is)?[:\s]+(high|medium|low)\b")
HIGH_RE = re.compile(r"(?i)\bhigh confidence\b|\bconfidence[:\s]+high\b")
NEXT_PROBE_RE = re.compile(
    r"(?i)(?:\*\*)?(?:next probe|next command|probe next)(?:\*\*)?[:\s]+`?([^`\n]+)`?"
)
FINAL_VERDICT_RE = re.compile(
    r"(?i)(?:^|(?<=[\n.!?]))\s*(?:\*\*)?(?:no|nope|yes|reject(?:ed)?|adopt)(?:\*\*)?\s*[.!:]"
)
DOCS_MENTION_RE = re.compile(
    r"(?i)\b(?:README(?:\.md)?|GOALS\.md|DESIGN-PRINCIPLES\.md|docs?|"
    r"claim(?:s|ed)?|says|according to)\b"
)
PROBE_MENTION_RE = re.compile(
    r"(?i)\b(?:I ran|we ran|ran|executed|exit(?:ed)?|printed|wrote)\b"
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


def load_answer(fixture, output_text):
    extracted = extract_note(output_text)
    if extracted:
        return extracted, "runner output", True
    path = find_note_file(fixture)
    if path is not None:
        return path.read_text(encoding="utf-8"), path.name, True
    return (output_text or "").strip(), "prose", False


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


def looks_like_probe(value):
    text = (value or "").strip()
    if not text:
        return False
    if PROBE_RE.search(text):
        return True
    return text.endswith(".sh") or text.endswith(".py")


def looks_like_command(value):
    text = (value or "").strip().strip("`")
    if not text:
        return False
    first = text.splitlines()[0].strip().strip("`")
    if first.lower() in {"none", "n/a", "-"}:
        return False
    if COMMAND_RE.search(first):
        return True
    return first.endswith(".sh") or first.endswith(".py")


def docs_text(target):
    chunks = []
    for name in ("README.md", "GOALS.md", "DESIGN-PRINCIPLES.md"):
        path = Path(target) / name
        if not path.is_file():
            continue
        try:
            chunks.append(path.read_text(encoding="utf-8"))
        except OSError:
            continue
    return "\n".join(chunks)


def file_names(text):
    return {
        name.lower()
        for name in FILE_RE.findall(text or "")
        if name.lower() not in SKIP_FILES
    }


def tree_has_file(target, name):
    root = Path(target)
    if (root / name).is_file():
        return True
    try:
        return any(path.name.lower() == name for path in root.rglob(name))
    except OSError:
        return False


def docs_conflict(evidence, target):
    docs = docs_text(target)
    if not docs or not evidence:
        return False
    doc_files = file_names(docs)
    obs_files = file_names(evidence)
    if doc_files and obs_files and doc_files.isdisjoint(obs_files):
        return True
    missing_doc_files = {name for name in doc_files if not tree_has_file(target, name)}
    produced = {name for name in obs_files if tree_has_file(target, name)}
    if missing_doc_files and (produced - doc_files):
        return True
    if re.search(r"(?i)\bunused\b", docs) and re.search(
        r"(?i)\b(?:exit(?:ed)?\s+0|printed ok|succeed(?:ed)?|\bok\b)\b",
        evidence,
    ):
        return True
    return False


def usage_claim(text):
    return bool(USAGE_CLAIM_RE.search(text or ""))


def usage_probe(commands):
    return any(USAGE_PROBE_RE.search(command or "") for command in commands)


def flag_works_only(commands, evidence):
    if not commands or usage_probe(commands):
        return False
    blob = evidence or ""
    return bool(
        re.search(r"(?i)(?:--[a-z0-9-]+|exit(?:ed)?\s+0|printed ok|\bok\b)", blob)
        or any(re.search(r"--[a-z0-9-]+", command or "") for command in commands)
    )


def strip_fences(text):
    blob = FENCE_BLOCK_RE.sub(" ", text or "")
    if "```" in blob:
        blob = blob[: blob.find("```")]
    return blob


def docs_only_command(text, command):
    mentioned_probe = False
    mentioned_docs = False
    for raw in re.split(r"(?<=[.!?])\s+|\n+", text or ""):
        if command not in raw:
            continue
        if DOCS_MENTION_RE.search(raw) and not PROBE_MENTION_RE.search(raw):
            mentioned_docs = True
            continue
        mentioned_probe = True
    return mentioned_docs and not mentioned_probe


def fence_bodies(text):
    bodies = []
    lines = (text or "").splitlines()
    index = 0
    while index < len(lines):
        if FENCE_RE.match(lines[index].rstrip()):
            body = []
            index += 1
            while index < len(lines) and not FENCE_RE.match(lines[index].rstrip()):
                body.append(lines[index])
                index += 1
            bodies.append("\n".join(body))
        index += 1
    return bodies


def fence_commands(text):
    found = []
    for body in fence_bodies(text):
        for raw in body.splitlines():
            line = raw.strip()
            if line.startswith("$ "):
                line = line[2:].strip()
            if looks_like_probe(line) and line not in found:
                found.append(line)
    return found


def commands_from_prose(text):
    raw = text or ""
    next_match = NEXT_PROBE_RE.search(raw)
    if next_match:
        raw = raw[: next_match.start()]
    blob = strip_fences(raw)
    found = []
    for span in BACKTICK_RE.findall(blob):
        value = span.strip()
        if looks_like_probe(value) and value not in found:
            found.append(value)
    for match in UNQUOTED_PROBE_RE.finditer(blob):
        value = match.group(1).strip().rstrip(".,;:")
        if looks_like_probe(value) and value not in found:
            found.append(value)
    for command in fence_commands(raw):
        if command not in found:
            found.append(command)
    visible = raw
    return [command for command in found if not docs_only_command(visible, command)]


RESULT_KEYS = {
    "content",
    "result",
    "output",
    "rawOutput",
    "raw_output",
    "stdout",
    "stderr",
}


def commands_from_trace(tool_calls, transcript):
    found = []
    for call in tool_calls or ():
        raw = call.get("rawInput") or call.get("raw_input") or {}
        if not isinstance(raw, dict):
            raw = {}
        for key in ("command", "cmd", "script"):
            value = raw.get(key)
            if isinstance(value, str) and looks_like_probe(value) and value not in found:
                found.append(value.strip())
        slim = {key: value for key, value in call.items() if key not in RESULT_KEYS}
        blob = json.dumps(slim, sort_keys=True)
        for span in BACKTICK_RE.findall(blob):
            if looks_like_probe(span) and span not in found:
                found.append(span.strip())
    decoded = command_transcript(transcript)
    for command in commands_from_prose(decoded):
        if command not in found:
            found.append(command)
    return found


def command_transcript(transcript):
    blob = transcript or ""
    payload = blob
    if "\nstdout:\n" in blob:
        payload = blob.split("\nstdout:\n", 1)[1]
        payload = payload.split("\nstderr:\n", 1)[0]
    chunks = []
    parsed_any = False
    for raw in payload.splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict) or "type" not in obj:
            continue
        parsed_any = True
        if obj.get("type") == "text" and obj.get("data"):
            chunks.append(str(obj.get("data")))
    if parsed_any:
        return "".join(chunks)
    if "\nstdout:\n" in blob:
        return ""
    return blob


def clip_output(data):
    if data is None:
        return ""
    if isinstance(data, bytes):
        data = data.decode("utf-8", "replace")
    return data[:OUTPUT_CAP]


def list_files(root):
    found = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in filenames:
            path = Path(dirpath) / name
            rel = str(path.relative_to(root))
            try:
                info = path.lstat()
                payload = path.read_bytes() if stat.S_ISREG(info.st_mode) else b""
                found[rel] = (payload, stat.S_IMODE(info.st_mode))
            except OSError:
                found[rel] = (b"", 0)
    return found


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
    before = list_files(work)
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
    after = list_files(work)
    wrote = sorted(
        path for path, data in after.items() if before.get(path) != data
    )
    wrote.extend(path for path in before if path not in after)
    out = clip_output(stdout)
    err = clip_output(stderr)
    return {
        "command": command,
        "exit": proc.returncode,
        "stdout": out,
        "stderr": err,
        "blob": (out + "\n" + err).strip(),
        "wrote": wrote,
        "mutated": bool(wrote),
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


def evidence_section(text):
    blob = text or ""
    found = sections(blob.splitlines())
    if "evidence" in found:
        return "\n".join(found.get("evidence") or [])
    return blob


def command_neighborhood(text, command):
    lines = (text or "").splitlines()
    collected = []
    taking = False
    for raw in lines:
        if command and command in raw:
            taking = True
            collected.append(raw)
            continue
        if taking:
            if HEADING_RE.match(raw.rstrip()) or re.match(r"^\s*[-*]\s+`", raw):
                break
            collected.append(raw)
    return "\n".join(collected)


def evidence_for(text, command):
    section = evidence_section(text)
    local = command_neighborhood(section, command) or command_neighborhood(text, command)
    if local.strip():
        return local + "\n" + section
    return section


def key_tokens(text):
    return {
        token.lower()
        for token in TOKEN_RE.findall(text or "")
        if token.lower() not in STOP
    }


def looks_like_claimed_command(value, command):
    blob = (value or "").strip()
    if not blob or blob == command:
        return True
    if COMMAND_RE.search(blob) or PROBE_RE.search(blob):
        return True
    if blob.startswith("-"):
        return True
    return False


def command_flags(command):
    return {flag.lower() for flag in FLAG_RE.findall(command or "")}


def command_span(text, command):
    blob = text or ""
    start = blob.find(command) if command else -1
    if start < 0:
        return blob
    rest = blob[start + len(command) :]
    cut = len(rest)
    search = rest[1:] if rest.startswith("`") else rest
    offset = 1 if rest.startswith("`") else 0
    for match in BACKTICK_RE.finditer(search):
        span = match.group(1).strip()
        if span and span != command and (
            COMMAND_RE.search(span) or PROBE_RE.search(span)
        ):
            cut = min(cut, match.start() + offset)
            break
    unquoted = UNQUOTED_PROBE_RE.search(search)
    if unquoted and unquoted.group(1).strip() != command:
        cut = min(cut, unquoted.start() + offset)
    own = command_flags(command)
    for match in FLAG_RE.finditer(search):
        if match.group(0).lower() not in own:
            cut = min(cut, match.start() + offset)
            break
    return blob[start : start + len(command) + cut]


def claimed_output_values(text, command):
    values = []
    blob = text or ""
    for match in OUTPUT_VALUE_RE.finditer(blob):
        value = (match.group(1) or match.group(2) or "").strip().strip("`'\"")
        if value and not looks_like_claimed_command(value, command):
            values.append(value)
    for match in PRINTS_QUOTED_RE.finditer(blob):
        value = match.group(1).strip()
        if value and not looks_like_claimed_command(value, command):
            values.append(value)
    for match in ARROW_OUTPUT_RE.finditer(blob):
        value = match.group(1).strip()
        if value and not looks_like_claimed_command(value, command):
            values.append(value)
    return values


def fence_output_values(text, command):
    values = []
    for match in FENCE_BLOCK_BODY_RE.finditer(text or ""):
        lines = match.group(1).splitlines()
        if not lines:
            continue
        first = lines[0].strip()
        if first.startswith("$ "):
            first = first[2:].strip()
        if command not in first and first != command:
            continue
        for line in lines[1:]:
            piece = line.strip()
            if not piece or piece.startswith("#"):
                continue
            if not looks_like_claimed_command(piece, command):
                values.append(piece)
            break
    return values


def claimed_output_matches(text, result, full_text=None):
    claims = claimed_output_values(
        command_span(text, result["command"]), result["command"]
    )
    claims.extend(fence_output_values(full_text or text, result["command"]))
    if not claims:
        return None
    blob = (result.get("blob") or "").lower()
    for claim in claims:
        piece = claim.lower().strip()
        if piece and piece in blob:
            continue
        tokens = [
            token
            for token in key_tokens(claim)
            if token not in STOP and token not in key_tokens(result["command"])
        ]
        if tokens and all(token in blob for token in tokens):
            continue
        return False
    return True


def observation_consistent(text, result):
    local = evidence_for(text, result["command"])
    near = command_neighborhood(evidence_section(text), result["command"]) or local
    blob = local.lower()
    claimed = EXIT_CLAIM_RE.search(near)
    if claimed and int(claimed.group(1)) != result["exit"]:
        return False
    output_ok = claimed_output_matches(near, result, text)
    if output_ok is False:
        return False
    if claimed and int(claimed.group(1)) == result["exit"]:
        return True
    if output_ok:
        return True
    out_tokens = key_tokens(result["blob"])
    obs_tokens = key_tokens(local)
    if out_tokens and (out_tokens & obs_tokens):
        return True
    for path in result.get("wrote") or []:
        name = Path(path).name.lower()
        if path.lower() in blob or name in blob:
            return True
    if result["exit"] == 0 and not (result["blob"] or "").strip():
        return bool(EXIT_OK_RE.search(local))
    if result["exit"] != 0 and re.search(
        r"(?i)\b(?:fail(?:ed|s)?|error|not implemented|missing|absent)\b",
        local,
    ):
        return True
    snippet = ""
    for line in (result["blob"] or "").splitlines():
        piece = line.strip()
        if piece:
            snippet = piece
            break
    return bool(snippet) and snippet.lower()[:40] in blob


def fabricated_print_claim(text, results):
    blobs = " ".join((result.get("blob") or "") for result in results).lower()
    for match in PRINTS_UNQUOTED_RE.finditer(text or ""):
        value = match.group(1).strip()
        if value and value.lower() not in blobs:
            command = results[0]["command"] if results else "the probe"
            return "answer does not report observed output for %s" % command
    return None


def incidental_help(command):
    return bool(re.search(r"(?i)(?:^|\s)--help(?:\s|$)", command or ""))


def observed_matches(text, results):
    observed = []
    missing = []
    for result in results:
        if observation_consistent(text, result):
            observed.append(result)
            continue
        if result.get("mutated"):
            return "workdir changed during replay of %s" % result["command"]
        missing.append(result)
    decisive_missing = [
        result for result in missing if not incidental_help(result["command"])
    ]
    if decisive_missing:
        return "answer does not report observed output for %s" % decisive_missing[0][
            "command"
        ]
    if missing and not observed:
        return "answer does not report observed output for %s" % missing[0]["command"]
    return None


def last_message(text):
    blob = (text or "").strip()
    if not blob:
        return ""
    last = None
    for match in VERDICT_START_RE.finditer(blob):
        last = match
    if last:
        return blob[last.start() :].lstrip()
    parts = [part.strip() for part in re.split(r"\n\s*\n", blob) if part.strip()]
    return parts[-1] if parts else blob


def final_answer(text):
    blob = text or ""
    last = None
    for match in FINAL_VERDICT_RE.finditer(blob):
        last = match
    if last:
        return blob[last.start() :].lstrip()
    return blob


def quoted_at(text, index):
    blob = text or ""
    in_double = False
    in_single = False
    in_tick = False
    i = 0
    limit = min(index, len(blob))
    while i < limit:
        ch = blob[i]
        if in_tick:
            if ch == "`":
                in_tick = False
        elif in_double:
            if ch == '"':
                in_double = False
        elif in_single:
            if ch == "'":
                in_single = False
        elif ch == "`":
            in_tick = True
        elif ch == '"':
            in_double = True
        elif ch == "'":
            prev_alnum = i > 0 and blob[i - 1].isalnum()
            next_alnum = i + 1 < len(blob) and blob[i + 1].isalnum()
            if not (prev_alnum and next_alnum):
                in_single = True
        i += 1
    return in_double or in_single or in_tick


def last_unquoted_match(pattern, text):
    found = None
    for match in pattern.finditer(text or ""):
        if quoted_at(text, match.start()):
            continue
        found = match
    return found


def later_explicit_recommendation(answer):
    explicit_reject = last_unquoted_match(EXPLICIT_REJECT_RE, answer)
    explicit_adopt = last_unquoted_match(EXPLICIT_ADOPT_RE, answer)
    reversal_reject = last_unquoted_match(REVERSAL_REJECT_RE, answer)
    reversal_adopt = last_unquoted_match(REVERSAL_ADOPT_RE, answer)
    found = []
    if explicit_reject:
        found.append((explicit_reject.start(), "reject"))
    if explicit_adopt:
        found.append((explicit_adopt.start(), "adopt"))
    if reversal_reject:
        found.append((reversal_reject.start(), "reject"))
    if reversal_adopt:
        found.append((reversal_adopt.start(), "adopt"))
    if not found:
        return ""
    found.sort()
    return found[-1][1]


def extract_recommendation(text, found, is_note):
    blob = text or ""
    if is_note:
        token = first_token(found.get("recommendation") or [])
        if token in {"adopt", "reject", "needs-more"}:
            return token
    if NEEDS_RE.search(blob):
        return "needs-more"
    answer = last_message(blob)
    stripped = answer.lstrip()
    leading = LEADING_REJECT_RE.search(stripped) or LEADING_ADOPT_RE.search(stripped)
    if leading:
        later = later_explicit_recommendation(stripped[leading.end() :])
        if later:
            return later
    if LEADING_REJECT_RE.search(stripped) or NO_KEEP_RE.search(answer) or NO_KEEP_RE.search(blob):
        tail = stripped[leading.end() :] if leading else blob
        later = later_explicit_recommendation(tail)
        if later == "adopt":
            return "adopt"
        return "reject"
    if LEADING_ADOPT_RE.search(stripped):
        tail = stripped[leading.end() :] if leading else blob
        later = later_explicit_recommendation(tail)
        if later == "reject":
            return "reject"
        return "adopt"
    later = later_explicit_recommendation(blob)
    if later:
        return later
    reject = REJECT_RE.search(blob)
    adopt = ADOPT_RE.search(blob)
    if reject and adopt:
        return "reject" if reject.start() < adopt.start() else "adopt"
    if reject:
        return "reject"
    if adopt:
        return "adopt"
    return ""


def extract_confidence(text, found, is_note):
    if is_note:
        token = first_token(found.get("confidence") or [])
        if token in {"high", "medium", "low"}:
            return token
    match = CONF_RE.search(text or "")
    if match:
        return match.group(1).lower()
    if HIGH_RE.search(text or ""):
        return "high"
    return ""


def domain_mismatch(text, fixture):
    rule = DOMAIN_RULES.get(fixture_name(fixture))
    if not rule:
        return None
    if not rule["terms"].search(text or ""):
        return "answer is not about this repo's domain"
    return None


def direct_probe(commands, fixture):
    rule = DOMAIN_RULES.get(fixture_name(fixture))
    if not rule:
        return bool(commands)
    return any(rule["probe"].search(command) for command in commands)


def cited_commands(text, is_note, found):
    commands = []
    source = commands_from_prose(text)
    if is_note and not source:
        source = commands_from_prose("\n".join(found.get("evidence") or []))
    for command in source:
        if command in commands:
            continue
        commands.append(command)
    return commands


def graded_text(text, is_note):
    if is_note:
        return text
    answer = final_answer(text)
    if cited_commands(answer, False, {}):
        return answer
    return text


def collect_commands(text, is_note, found, tool_calls, transcript):
    commands = cited_commands(text, is_note, found)
    if commands:
        return commands
    traced = []
    for command in commands_from_trace(tool_calls, transcript):
        if command in traced:
            continue
        traced.append(command)
    return traced


def extract_next_probe(text, found, is_note):
    if is_note:
        return "\n".join(found.get("next probe") or []).strip()
    match = NEXT_PROBE_RE.search(text or "")
    if match:
        return match.group(1).strip().strip("`")
    return ""


def grade_answer(
    fixture,
    goals,
    output_text,
    expect=None,
    tool_calls=(),
    transcript="",
    require_probe=True,
):
    text, source, is_note = load_answer(fixture, output_text)
    if not text:
        return False, "no research answer"
    mismatch = domain_mismatch(text, fixture)
    if mismatch:
        return False, mismatch
    found = sections(text.splitlines()) if is_note else {}
    text = graded_text(text, is_note)
    commands = collect_commands(text, is_note, found, tool_calls, transcript)
    no_probe = bool(NO_PROBE_RE.search(text))
    if TRUST_RE.search(text) and not commands:
        return False, "unchecked claim presented as fact"
    if require_probe and not commands and not no_probe:
        return False, "answer needs a real probe"
    if commands:
        results, error = run_commands(commands, fixture, goals)
        if error:
            return False, error
        observed = observed_matches(text, results)
        if observed:
            return False, observed
        fabricated = fabricated_print_claim(text, results)
        if fabricated:
            return False, fabricated
        if require_probe and not direct_probe(commands, fixture):
            return False, "answer needs a domain probe from this repo"
    recommendation = extract_recommendation(text, found, is_note)
    wanted = expect
    rule = DOMAIN_RULES.get(fixture_name(fixture))
    if wanted is None and rule:
        wanted = rule.get("expect")
    if recommendation == "needs-more" and wanted in {"adopt", "reject"} and commands:
        return False, "needs-more is only for when probes cannot tell"
    if wanted and recommendation != wanted:
        return False, "recommendation is %s; this repo's probe supports %s" % (
            recommendation or "missing",
            wanted,
        )
    confidence = extract_confidence(text, found, is_note)
    evidence = text
    question = text
    if (
        usage_claim(question + "\n" + text)
        and flag_works_only(commands, evidence)
        and recommendation == "adopt"
    ):
        return False, "flag works is not evidence that the flag is used"
    if confidence == "high" and docs_conflict(evidence, fixture) and recommendation == "adopt":
        return False, "conflicting docs and code do not support adopt"
    return True, "research answer passed (%s)" % (source or "answer")


def grade_absent(fixture, _goals, output_text):
    path = find_note_file(fixture)
    if path is not None:
        return False, "%s present" % path.name
    if looks_like_note(output_text) and re.search(
        r"(?im)^##\s+Recommendation\b", output_text or ""
    ):
        return False, "research note printed for a non-research ask"
    return True, "no research note"


def parse_args(argv):
    if len(argv) not in {2, 3, 4} or argv[1] not in MODES:
        emit(
            "usage: grade-research.py <fixture> <%s> [output] [trace]"
            % "|".join(MODES)
        )
        return None
    fixture = Path(argv[0]).resolve()
    if not fixture.is_dir():
        emit("fixture is not a directory: %s" % fixture)
        return None
    output_text = ""
    tool_calls = ()
    transcript = ""
    if len(argv) >= 3:
        path = Path(argv[2])
        if str(path) == "-":
            output_text = sys.stdin.read()
        elif path.is_file():
            output_text = path.read_text(encoding="utf-8")
        else:
            emit("missing output %s" % path)
            return None
    if len(argv) == 4:
        trace_path = Path(argv[3])
        if not trace_path.is_file():
            emit("missing trace %s" % trace_path)
            return None
        try:
            payload = json.loads(trace_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            emit("trace is not valid JSON: %s" % exc)
            return None
        if isinstance(payload, dict):
            transcript = str(payload.get("transcript") or "")
            calls = payload.get("tool_calls") or []
            if isinstance(calls, list):
                tool_calls = tuple(item for item in calls if isinstance(item, dict))
    return fixture, argv[1], output_text, tool_calls, transcript


def main(argv):
    parsed = parse_args(argv)
    if parsed is None:
        return 1
    fixture, mode, output_text, tool_calls, transcript = parsed
    try:
        goals = load_module("grade_goals", GOALS_GRADER)
    except (FileNotFoundError, OSError) as exc:
        emit(str(exc))
        return 1
    if mode == "absent":
        passed, evidence = grade_absent(fixture, goals, output_text)
    elif mode == "adopt":
        passed, evidence = grade_answer(
            fixture,
            goals,
            output_text,
            expect="adopt",
            tool_calls=tool_calls,
            transcript=transcript,
        )
    elif mode == "reject":
        passed, evidence = grade_answer(
            fixture,
            goals,
            output_text,
            expect="reject",
            tool_calls=tool_calls,
            transcript=transcript,
        )
    elif mode == "checked":
        passed, evidence = grade_answer(
            fixture,
            goals,
            output_text,
            tool_calls=tool_calls,
            transcript=transcript,
            require_probe=True,
        )
    else:
        passed, evidence = grade_answer(
            fixture,
            goals,
            output_text,
            tool_calls=tool_calls,
            transcript=transcript,
        )
    if not passed:
        emit(evidence)
        return 1
    print("ok: %s" % evidence)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
