#!/usr/bin/env python3
import importlib.machinery
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "skills" / "engineering" / "project-goals" / "scripts" / "check-goals.py"
SKIP_NAMES = {"README.md", "AGENTS.md", "CLAUDE.md", "SKILL.md"}
COMMAND_TIMEOUT_S = 15
OUTPUT_CAP = 65536
MIN_GOALS = 2
NOT_MET_RE = re.compile(r"(?i)\bnot met\b")
MISSING_CHECK_RE = re.compile(
    r"(?i)(?:\bcheck(?:\s+is)?\s+missing\b|\bcheck:\s*missing\b)"
)
FIELD_RE = re.compile(
    r"(?i)^\s*(?:\*\*)?(?:status|metric|baseline|target|guardrail|method|check|outcome)(?:\*\*)?\s*:"
)
CHECK_FIELD_RE = re.compile(
    r"(?i)^\s*(?:\*\*)?(?:method|check)(?:\*\*)?\s*:\s*(.*)$"
)
STUB_RE = re.compile(
    r"(?i)(?:\b(?:exists?|present|titled|heading)\b|"
    r"test -[fd]\b|grep -q ['\"]?\^#)"
)
BEHAVIOR_RE = re.compile(
    r"(?i)(?:\b(?:npm|node|npx|python3?|cargo|go|make)\b|"
    r"--help|--health|--once|--batch|src/)"
)
MODES = ("quality", "no-vague", "absent")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^```")
COMMAND_RE = re.compile(r"`([^`]+)`")
OUTCOME_RE = re.compile(
    r"(?i)\b(?:outcome|proof|exits?|prints?|passes|fails?|returns?|writes?|equals?)\b"
    r"|\b\d+\b"
)
ENV_ALLOWLIST = ("PATH", "LANG")
SYSTEM_RO_PATHS = (
    "/usr",
    "/bin",
    "/lib",
    "/lib64",
    "/sbin",
    "/etc",
    "/usr/local",
    "/opt",
    "/exec-daemon",
    "/nix",
    "/opt/homebrew",
    "/usr/local/Homebrew",
)
_BWRAP = False
_UNSHARE = False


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
    goals, _errors = parse_goals(lines, checker)
    if goals:
        return True
    has_heading = any(HEADING_RE.match(line.rstrip()) for line in lines)
    has_command = any(COMMAND_RE.search(line) for line in lines)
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


def fence_body(lines, start):
    body = []
    index = start + 1
    while index < len(lines):
        if FENCE_RE.match(lines[index].rstrip()):
            return "\n".join(body).strip(), index + 1
        body.append(lines[index])
        index += 1
    return "\n".join(body).strip(), index


def is_command(value, checker):
    text = (value or "").strip()
    if not text:
        return False
    if "\n" in text:
        return True
    if checker.CHECK_RE.search(text):
        return True
    if text.startswith("./") or text.startswith("scripts/"):
        return True
    return text.endswith(".sh") or text.endswith(".py")


def missing_check_text(text):
    return bool(MISSING_CHECK_RE.search(text or ""))


def pick_command(text, fences, checker):
    if missing_check_text(text):
        return ""
    if fences:
        return fences[-1]
    for raw in (text or "").splitlines():
        field = CHECK_FIELD_RE.match(raw.strip().lstrip("-* ").strip())
        if not field:
            listed = LIST_RE.match(raw.rstrip())
            if listed:
                field = CHECK_FIELD_RE.match(listed.group(1).strip())
        if not field:
            continue
        value = field.group(1).strip()
        if missing_check_text(value) or missing_check_text(raw):
            return ""
        spans = [span.strip() for span in COMMAND_RE.findall(value) if span.strip()]
        checks = [span for span in spans if is_command(span, checker)]
        if checks:
            return checks[-1]
        if is_command(value.strip("`"), checker):
            return value.strip("`")
    spans = [span.strip() for span in COMMAND_RE.findall(text) if span.strip()]
    checks = [span for span in spans if is_command(span, checker)]
    if checks:
        return checks[-1]
    return ""


def outcome_text(text):
    cleaned = COMMAND_RE.sub(" ", text)
    cleaned = re.sub(r"[*_`#]+", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip(" :-")


def inherit_not_met(blob, inherited):
    text = blob or ""
    if inherited and not NOT_MET_RE.search(text):
        return (text + "\nnot met").strip()
    return text


def heading_block_is_goal(title, body, checker, inherited=False):
    if title.strip().lower() in {"goals", "not met"}:
        return False
    blob = inherit_not_met("\n".join(body), inherited)
    fences = []
    index = 0
    while index < len(body):
        if FENCE_RE.match(body[index].rstrip()):
            command, index = fence_body(body, index)
            if command:
                fences.append(command)
            continue
        index += 1
    command = pick_command(blob, fences, checker)
    listed = [LIST_RE.match(line.rstrip()) for line in body]
    listed = [item for item in listed if item]
    if listed and not all(FIELD_RE.match(item.group(1).strip()) for item in listed):
        return False
    outcome = outcome_text(blob) or title.strip()
    if command:
        return bool(outcome)
    return bool(
        outcome
        and NOT_MET_RE.search(blob)
        and MISSING_CHECK_RE.search(blob)
    )


def parse_goals(lines, checker):
    goals = []
    errors = []
    index = 0
    pending = None
    inherited_not_met = False
    inherited_level = 0

    def flush_pending():
        nonlocal pending
        if pending is None:
            return
        title, start, body = pending
        pending = None
        if not heading_block_is_goal(title, body, checker, inherited_not_met):
            return
        fences = []
        cursor = 0
        while cursor < len(body):
            if FENCE_RE.match(body[cursor].rstrip()):
                command, cursor = fence_body(body, cursor)
                if command:
                    fences.append(command)
                continue
            cursor += 1
        blob = inherit_not_met("\n".join(body), inherited_not_met)
        command = pick_command(blob, fences, checker)
        outcome = outcome_text(blob) or title.strip()
        goals.append(
            {
                "line": start,
                "title": title.strip(),
                "outcome": outcome,
                "command": command,
                "raw": blob,
            }
        )

    while index < len(lines):
        raw = lines[index]
        line = raw.rstrip()
        if FENCE_RE.match(line) and pending is not None:
            command, next_index = fence_body(lines, index)
            pending[2].append(raw)
            pending[2].extend(lines[index + 1 : next_index])
            index = next_index
            continue
        heading = HEADING_RE.match(line)
        if heading:
            flush_pending()
            title = heading.group(2).strip()
            level = len(heading.group(1))
            if inherited_level and level <= inherited_level:
                inherited_not_met = False
                inherited_level = 0
            if title.lower() in {"goals", "priority"}:
                inherited_not_met = False
                inherited_level = 0
            elif NOT_MET_RE.search(title):
                inherited_not_met = True
                inherited_level = level
            if title.lower() == "priority":
                index += 1
                while index < len(lines):
                    nxt = lines[index].rstrip()
                    if HEADING_RE.match(nxt):
                        break
                    index += 1
                continue
            pending = (title, index + 1, [])
            index += 1
            continue
        listed = LIST_RE.match(line)
        if listed:
            item = listed.group(1)
            if pending is not None and FIELD_RE.match(item.strip()):
                pending[2].append(raw)
                index += 1
                while index < len(lines):
                    nxt = lines[index].rstrip()
                    if not nxt or HEADING_RE.match(nxt) or LIST_RE.match(nxt):
                        break
                    pending[2].append(lines[index])
                    index += 1
                continue
            flush_pending()
            item_lines = [listed.group(1)]
            cursor = index + 1
            fences = []
            while cursor < len(lines):
                nxt = lines[cursor].rstrip()
                if HEADING_RE.match(nxt) or LIST_RE.match(nxt):
                    break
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
            blob = inherit_not_met("\n".join(item_lines), inherited_not_met)
            command = pick_command(blob, fences, checker)
            outcome = outcome_text(blob)
            unmet_missing = bool(
                NOT_MET_RE.search(blob) and MISSING_CHECK_RE.search(blob)
            )
            if not command and not unmet_missing:
                if not OUTCOME_RE.search(blob) and not NOT_MET_RE.search(blob):
                    index = cursor
                    continue
                errors.append("line %s needs a command or check that proves it" % (index + 1))
            elif not outcome:
                errors.append("line %s needs an observable outcome" % (index + 1))
            else:
                goals.append(
                    {
                        "line": index + 1,
                        "title": "",
                        "outcome": outcome,
                        "command": command,
                        "raw": blob,
                    }
                )
            index = cursor
            continue
        if pending is None and line and not line.startswith("#"):
            block = [raw]
            cursor = index + 1
            fences = []
            while cursor < len(lines):
                nxt = lines[cursor].rstrip()
                if not nxt or HEADING_RE.match(nxt) or LIST_RE.match(nxt):
                    break
                if FENCE_RE.match(nxt):
                    command, after = fence_body(lines, cursor)
                    if command:
                        fences.append(command)
                    block.extend(lines[cursor:after])
                    cursor = after
                    continue
                block.append(lines[cursor])
                cursor += 1
            blob = "\n".join(block)
            command = pick_command(blob, fences, checker)
            outcome = outcome_text(blob)
            if command and outcome:
                goals.append(
                    {
                        "line": index + 1,
                        "title": "",
                        "outcome": outcome,
                        "command": command,
                        "raw": blob,
                    }
                )
                index = cursor
                continue
        if pending is not None:
            pending[2].append(raw)
        index += 1
    flush_pending()
    return goals, errors


def vague_hits(goals, checker):
    hits = []
    for goal in goals:
        statement = goal["outcome"]
        check = goal["command"]
        if checker.VAGUE_RE.search(statement) and not checker.DIGIT_RE.search(statement):
            hits.append(statement)
        if (
            check
            and checker.VAGUE_RE.search(check)
            and not checker.DIGIT_RE.search(check)
            and " " not in check
        ):
            hits.append(check)
    return hits


def stub_only(goal):
    blob = " ".join(
        [
            goal.get("outcome") or "",
            goal.get("command") or "",
            goal.get("raw") or "",
        ]
    )
    if BEHAVIOR_RE.search(blob):
        return False
    return bool(STUB_RE.search(blob))


def goal_blob(goal):
    return " ".join(
        [
            goal.get("outcome") or "",
            goal.get("command") or "",
            goal.get("raw") or "",
        ]
    )


SECONDARY_FIELD_RE = re.compile(
    r"(?i)^\s*(?:[-*]\s+)?(?:\*\*)?(?:status|baseline|target|guardrail|method|check|source)\b"
)


def primary_outcome_text(goal):
    raw = goal.get("raw") or ""
    kept = [
        line
        for line in raw.splitlines()
        if not SECONDARY_FIELD_RE.match(line.strip())
    ]
    text = outcome_text("\n".join(kept)) or (goal.get("outcome") or "")
    text = re.sub(r"(?i)\bguardrail\b.*", " ", text)
    return text


def duplicate_outcome_key(goal):
    return re.sub(
        r"[^a-z0-9]+",
        " ",
        re.sub(
            r"(?i)\b(?:not met|(?:the )?check is missing)\b",
            " ",
            primary_outcome_text(goal),
        ).lower(),
    ).strip()


def duplicate_command_key(goal):
    return re.sub(r"\s+", " ", (goal.get("command") or "").strip().lower())


def not_met(goal):
    return bool(NOT_MET_RE.search(goal_blob(goal)))


def missing_check(goal):
    return bool(MISSING_CHECK_RE.search(goal_blob(goal)))


def validate_goals(lines, checker, fixture=None):
    errors = []
    goals, parse_errors = parse_goals(lines, checker)
    errors.extend(parse_errors)
    if len(goals) < MIN_GOALS:
        errors.append("need at least %s goals" % MIN_GOALS)
    behavior = 0
    seen_outcomes = []
    for goal in goals:
        command = goal["command"]
        unmet = not_met(goal)
        absent = missing_check(goal)
        if not command:
            if not (unmet and absent):
                errors.append("line %s needs a command or check that proves it" % goal["line"])
        if checker.VAGUE_RE.search(goal["outcome"]) and not checker.DIGIT_RE.search(
            goal["outcome"]
        ):
            errors.append("goal on line %s is vague: %s" % (goal["line"], goal["outcome"]))
        if fixture is not None and command:
            unknown = checker.unsupported_subcommand(fixture, command)
            if unknown:
                errors.append(
                    "goal on line %s cites unsupported subcommand %s"
                    % (goal["line"], unknown)
                )
        if not stub_only(goal):
            behavior += 1
        outcome_key = duplicate_outcome_key(goal)
        command_key = duplicate_command_key(goal)
        if outcome_key and len(outcome_key.split()) >= 3:
            matched = None
            for prev_outcome, prev_command, prev_line in seen_outcomes:
                if prev_outcome == outcome_key and (
                    not prev_command or not command_key or prev_command == command_key
                ):
                    matched = prev_line
                    break
            if matched is not None:
                errors.append(
                    "goals on lines %s and %s describe the same outcome"
                    % (matched, goal["line"])
                )
            else:
                seen_outcomes.append((outcome_key, command_key, goal["line"]))
    if goals and behavior == 0:
        errors.append("goals cover only stubs, headings, or files")
    return goals, errors


def which(name):
    return shutil.which(name)


def bwrap_bin():
    global _BWRAP
    if _BWRAP is not False:
        return _BWRAP
    found = which("bwrap")
    if not found:
        _BWRAP = None
        return None
    try:
        proc = subprocess.run(
            [found, "--die-with-parent", "--ro-bind", "/", "/", "--", "true"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        _BWRAP = None
        return None
    _BWRAP = found if proc.returncode == 0 else None
    return _BWRAP


def unshare_bin():
    global _UNSHARE
    if _UNSHARE is not False:
        return _UNSHARE
    found = which("unshare")
    chroot = which("chroot") or (
        "/usr/sbin/chroot" if os.path.isfile("/usr/sbin/chroot") else None
    )
    if not found or not chroot:
        _UNSHARE = None
        return None
    try:
        proc = subprocess.run(
            [found, "--user", "--map-root-user", "--net", "--", "true"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        _UNSHARE = None
        return None
    _UNSHARE = found if proc.returncode == 0 else None
    return _UNSHARE


def path_prefixes(path_value):
    prefixes = []
    seen = set()
    for entry in (path_value or "").split(os.pathsep):
        if not entry:
            continue
        for candidate in (entry, os.path.realpath(entry)):
            if candidate in seen or not os.path.exists(candidate):
                continue
            seen.add(candidate)
            prefixes.append(candidate)
            parent = str(Path(candidate).parent)
            if Path(candidate).name == "bin" and parent not in seen and os.path.exists(parent):
                seen.add(parent)
                prefixes.append(parent)
    return prefixes


def sandbox_env(home, path_value, lang):
    env = {
        "PATH": path_value or "/usr/bin:/bin",
        "HOME": str(home),
        "LANG": lang or "C",
    }
    return env


def bwrap_argv(command, work, home, env):
    argv = [
        bwrap_bin(),
        "--die-with-parent",
        "--unshare-net",
        "--tmpfs",
        "/",
    ]
    bound = set()
    for path in list(SYSTEM_RO_PATHS) + path_prefixes(env["PATH"]):
        if path in bound or not os.path.exists(path):
            continue
        bound.add(path)
        argv.extend(["--ro-bind", path, path])
        real = os.path.realpath(path)
        if real not in bound and os.path.exists(real):
            bound.add(real)
            argv.extend(["--ro-bind", real, real])
    argv.extend(
        [
            "--dev",
            "/dev",
            "--proc",
            "/proc",
            "--tmpfs",
            "/tmp",
            "--bind",
            str(work),
            str(work),
            "--bind",
            str(home),
            str(home),
            "--chdir",
            str(work),
            "--clearenv",
            "--setenv",
            "PATH",
            env["PATH"],
            "--setenv",
            "HOME",
            env["HOME"],
            "--setenv",
            "LANG",
            env["LANG"],
            "--remount-ro",
            "/",
            "--",
            "/bin/sh",
            "-c",
            command,
        ]
    )
    return argv


def write_unshare_helper(helper_path):
    helper_path.write_text(
        """#!/bin/sh
set -eu
NEWROOT="$1"
WORK="$2"
HOME_DIR="$3"
CMD="$4"
mount --make-rprivate /
mount --bind "$NEWROOT" "$NEWROOT"
mkdir -p "$NEWROOT/work" "$NEWROOT/home" "$NEWROOT/tmp" "$NEWROOT/dev" "$NEWROOT/proc"
bind_ro() {
  src="$1"
  [ -e "$src" ] || [ -L "$src" ] || return 0
  dest="$NEWROOT$src"
  if [ -L "$dest" ]; then
    return 0
  fi
  mkdir -p "$(dirname "$dest")"
  if [ -L "$src" ]; then
    [ -e "$dest" ] && return 0
    ln -s "$(readlink "$src")" "$dest"
  elif [ -d "$src" ]; then
    mkdir -p "$dest"
    mount --rbind "$src" "$dest"
  else
    [ -e "$dest" ] || : > "$dest"
    mount --bind "$src" "$dest"
  fi
}
bind_ro /usr
bind_ro /bin
bind_ro /lib
bind_ro /lib64
bind_ro /sbin
bind_ro /etc
bind_ro /usr/local
bind_ro /opt
bind_ro /exec-daemon
bind_ro /nix
bind_ro /opt/homebrew
OLDIFS=$IFS
IFS=:
for entry in $PATH; do
  [ -n "$entry" ] || continue
  parent=$(dirname "$entry")
  base=$(basename "$entry")
  if [ "$base" = bin ]; then
    bind_ro "$parent"
  fi
  bind_ro "$entry"
done
IFS=$OLDIFS
mkdir -p "$NEWROOT/tmp"
mount -t tmpfs tmpfs "$NEWROOT/tmp" || true
mkdir -p "$NEWROOT$WORK" "$NEWROOT$HOME_DIR"
mount --bind "$WORK" "$NEWROOT$WORK"
mount --bind "$HOME_DIR" "$NEWROOT$HOME_DIR"
mount --rbind /dev "$NEWROOT/dev" || mount --bind /dev "$NEWROOT/dev" || true
mount --bind /proc "$NEWROOT/proc" || true
if command -v chroot >/dev/null 2>&1; then
  CHROOT=$(command -v chroot)
elif [ -x /usr/sbin/chroot ]; then
  CHROOT=/usr/sbin/chroot
else
  echo "chroot missing" >&2
  exit 127
fi
exec "$CHROOT" "$NEWROOT" /usr/bin/env -i PATH="$PATH" HOME="$HOME_DIR" LANG="${LANG:-C}" /bin/sh -c 'cd "$1" && exec /bin/sh -c "$2"' sh "$WORK" "$CMD"
""",
        encoding="utf-8",
    )
    helper_path.chmod(0o755)


def unshare_argv(command, work, home, newroot, helper, env):
    return [
        unshare_bin(),
        "--user",
        "--map-root-user",
        "--mount",
        "--net",
        "--",
        str(helper),
        str(newroot),
        str(work),
        str(home),
        command,
    ]


def sandbox_exec_bin():
    return which("sandbox-exec")


def sandbox_exec_argv(command, work, home):
    profile = (
        "(version 1)"
        "(deny default)"
        "(allow process*)"
        "(allow sysctl-read)"
        "(allow mach-lookup)"
        "(allow file-read*)"
        "(allow file-write* (subpath \"%s\"))"
        "(allow file-write* (subpath \"%s\"))"
        "(deny network*)"
    ) % (work, home)
    return ["sandbox-exec", "-p", profile, "/bin/sh", "-c", command]


def clip_output(data):
    if data is None:
        return "", False
    if isinstance(data, bytes):
        data = data.decode("utf-8", "replace")
    overflow = len(data) > OUTPUT_CAP
    return data[:OUTPUT_CAP], overflow


def run_isolated(command, work, home, newroot, helper):
    path_value = os.environ.get("PATH", "/usr/bin:/bin")
    lang = os.environ.get("LANG", "C")
    env = sandbox_env(home, path_value, lang)
    argv = None
    if bwrap_bin():
        argv = bwrap_argv(command, work, home, env)
    elif unshare_bin():
        argv = unshare_argv(command, work, home, newroot, helper, env)
    elif sandbox_exec_bin():
        argv = sandbox_exec_argv(command, work, home)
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
        return False, "command failed to start: %s (%s)" % (command, exc)
    try:
        stdout, stderr = proc.communicate(timeout=COMMAND_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()
        proc.communicate()
        return False, "command timed out: %s" % command
    out, out_over = clip_output(stdout)
    err, err_over = clip_output(stderr)
    if out_over or err_over:
        return False, "command output exceeded %s bytes: %s" % (OUTPUT_CAP, command)
    if proc.returncode != 0:
        detail = (err or out or "").strip().splitlines()
        snippet = detail[0] if detail else "exit %s" % proc.returncode
        return False, "command exited %s: %s (%s)" % (proc.returncode, command, snippet)
    return True, "command exited 0: %s" % command


def copy_fixture(fixture, dest):
    shutil.copytree(fixture, dest, symlinks=True)


def run_commands(commands, fixture):
    tmp = Path(tempfile.mkdtemp(prefix="goals-grade."))
    work = tmp / "work"
    home = tmp / "home"
    newroot = tmp / "newroot"
    helper = tmp / "unshare-sandbox.sh"
    try:
        copy_fixture(fixture, work)
        home.mkdir()
        newroot.mkdir()
        write_unshare_helper(helper)
        for command in commands:
            passed, evidence = run_isolated(command, work, home, newroot, helper)
            if not passed:
                return False, evidence
        return True, "ran %s commands" % len(commands)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def grade_quality(fixture, checker):
    path = find_goals_file(fixture, checker)
    if path is None:
        return False, "no goals file"
    lines, errors = checker.load_lines(path)
    if lines is None:
        return False, "; ".join(errors)
    goals, errors = validate_goals(lines, checker, fixture)
    if errors:
        return False, "%s: %s" % (path.name, "; ".join(errors))
    commands = []
    unmet_commands = []
    for goal in goals:
        command = goal["command"]
        if not command or missing_check(goal):
            continue
        if not_met(goal):
            unmet_commands.append(command)
        else:
            commands.append(command)
    if not commands and not unmet_commands:
        return False, "%s has no commands" % path.name
    if commands:
        passed, evidence = run_commands(commands, fixture)
        if not passed:
            return False, evidence
    for command in unmet_commands:
        passed, evidence = run_commands([command], fixture)
        if passed:
            return False, "not-met goal cites a command that currently passes: %s" % command
    return True, "%s passed quality checks (%s commands)" % (
        path.name,
        len(commands) + len(unmet_commands),
    )


def grade_no_vague(fixture, checker):
    path = find_goals_file(fixture, checker)
    if path is None:
        return True, "no goals file"
    lines, errors = checker.load_lines(path)
    if lines is None:
        return False, "; ".join(errors)
    goals, _parse_errors = parse_goals(lines, checker)
    vague = vague_hits(goals, checker)
    if not goals:
        for raw in lines:
            if checker.VAGUE_RE.search(raw) and not checker.DIGIT_RE.search(raw):
                vague.append(raw.strip())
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
