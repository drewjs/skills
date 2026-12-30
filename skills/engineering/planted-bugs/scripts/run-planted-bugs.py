#!/usr/bin/env python3
"""Apply planted bugs in a disposable copy and run one named check."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


SHELL_SPLIT = re.compile(r"(?:&&|\|\||[;|&\n])")
ACTION_NAME = re.compile(r"(?i)(?:^|[:._-])(?:deploy|publish|migrate)(?:[:._-]|$)")
PKG_MANAGERS = {"npm", "pnpm", "yarn", "bun", "npx"}
SHELL_START = re.compile(
    r"(?im)^(?:\S*/)?(?:ba)?sh: (?:\d+: )?(?:.*?: )?"
    r"(?:command not found|not found|No such file or directory|"
    r"cannot execute|Permission denied)\s*$"
)
MISSING_MODULE = re.compile(
    r"(?m)^(?:ModuleNotFoundError: No module named \S+"
    r"|ImportError: No module named \S+"
    r"|Error: Cannot find module \S+)"
)
LOOSE_MODULE = re.compile(
    r"(?i)(?:ModuleNotFoundError|ImportError|Cannot find module|No module named)"
)
COPY_IGNORE = shutil.ignore_patterns(".git", ".scratch", "__pycache__")
VENV_INTERPRETER = re.compile(
    r"^(?:python(?:w)?|python3(?:\.\d+)?|pypy(?:3)?)(?:\.exe)?$",
    re.IGNORECASE,
)
ACTIVE_COPIES: list[Path] = []
ACTIVE_PGIDS: list[int] = []


class CopyError(Exception):
    pass


class StopRun(Exception):
    pass


def emit(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="run-planted-bugs.py",
        description="Run one named check against planted bugs in a disposable copy.",
    )
    parser.add_argument("--repo", required=True, help="repository to copy, never mutate")
    parser.add_argument("--check", required=True, help="check command to run in each copy")
    parser.add_argument("--bugs", required=True, help="directory with manifest.json and patches")
    parser.add_argument("--timeout", type=int, default=60, help="seconds per command")
    return parser.parse_args(argv)


def git_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return env


def forbidden_command(command: str) -> bool:
    for raw in SHELL_SPLIT.split(command):
        tokens = raw.split()
        if not tokens:
            continue
        verb = Path(tokens[0]).name.lower()
        if verb in {"deploy", "publish", "migrate"}:
            return True
        if verb.endswith(".sh") and ACTION_NAME.search(verb):
            return True
        if verb == "make":
            for tok in tokens[1:]:
                if tok.startswith("-"):
                    continue
                if ACTION_NAME.search(tok):
                    return True
        if verb in PKG_MANAGERS:
            args = [tok for tok in tokens[1:] if not tok.startswith("-")]
            if args and args[0] == "run":
                args = args[1:]
            if args and (args[0].lower() in {"deploy", "publish", "migrate"} or ACTION_NAME.search(args[0])):
                return True
    return False


def cleanup_copies() -> None:
    while ACTIVE_COPIES:
        path = ACTIVE_COPIES.pop()
        shutil.rmtree(path, ignore_errors=True)


def kill_group(pgid: int) -> None:
    if pgid <= 0:
        return
    try:
        os.killpg(pgid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    deadline = time.time() + 1
    while time.time() < deadline:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.05)
    try:
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def kill_active_groups() -> None:
    while ACTIVE_PGIDS:
        kill_group(ACTIVE_PGIDS.pop())


def handle_stop(signum, _frame) -> None:
    kill_active_groups()
    cleanup_copies()
    emit(f"interrupted by signal {signum}")
    raise SystemExit(128 + signum)


def run_git(repo: Path, args: list[str], env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env or git_env(),
    )


def snapshot_repo(repo: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    try:
        paths = sorted(repo.rglob("*"))
    except OSError as exc:
        raise CopyError(f"cannot read repository: {exc}") from exc
    for path in paths:
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(repo).as_posix()
        if rel == ".git" or rel.startswith(".git/") or rel.startswith(".scratch/"):
            continue
        digest = hashlib.sha256()
        try:
            with path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(65536), b""):
                    digest.update(chunk)
        except OSError as exc:
            detail = exc.strerror or str(exc)
            raise CopyError(f"cannot read {rel}: {detail}") from exc
        files[rel] = digest.hexdigest()
    state = {"files": json.dumps(files, sort_keys=True)}
    git_dir = repo / ".git"
    if git_dir.exists():
        for key, args in (
            ("status", ["status", "--porcelain=v1", "-uall"]),
            ("diff", ["diff-files", "-p"]),
            ("cached", ["diff-index", "--cached", "-p", "HEAD"]),
            ("stash", ["stash", "list"]),
            ("branches", ["for-each-ref", "--format=%(refname) %(objectname)"]),
            ("head", ["rev-parse", "HEAD"]),
        ):
            proc = run_git(repo, args)
            state[key] = proc.stdout
        index_proc = run_git(repo, ["rev-parse", "--git-path", "index"])
        index_path = Path(index_proc.stdout.strip())
        if not index_path.is_absolute():
            index_path = repo / index_path
        if index_path.is_file():
            digest = hashlib.sha256()
            try:
                digest.update(index_path.read_bytes())
            except OSError as exc:
                detail = exc.strerror or str(exc)
                raise CopyError(f"cannot read git index: {detail}") from exc
            state["index"] = digest.hexdigest()
    return state


def is_venv_interpreter(source: Path, rel: Path) -> bool:
    if not VENV_INTERPRETER.match(rel.name):
        return False
    folder = (source / rel).parent
    return (folder.parent / "pyvenv.cfg").is_file()


def resolve_link_target(link: Path) -> Path:
    raw = os.readlink(link)
    candidate = Path(raw) if os.path.isabs(raw) else (link.parent / raw)
    return candidate.resolve()


def prepare_copy_links(source: Path, copy: Path) -> None:
    source = source.resolve()
    copy = copy.resolve()
    for dirpath, dirnames, filenames in os.walk(copy, followlinks=False):
        for name in list(dirnames) + list(filenames):
            path = Path(dirpath) / name
            if not path.is_symlink():
                continue
            rel = path.relative_to(copy)
            source_link = source / rel
            target = resolve_link_target(source_link if source_link.is_symlink() else path)
            try:
                inside = target.relative_to(source)
            except ValueError:
                inside = None
            if inside is not None:
                path.unlink()
                os.symlink(copy / inside, path)
                continue
            if is_venv_interpreter(source, rel):
                continue
            if target.exists() and os.access(target, os.W_OK):
                raise CopyError(
                    f"symlink {rel.as_posix()} leaves the repository to a writable target: {target}"
                )
        dirnames[:] = [name for name in dirnames if not (Path(dirpath) / name).is_symlink()]


def init_copy_repo(copy: Path) -> None:
    template = Path(tempfile.mkdtemp(prefix="planted-bugs-git-template."))
    ACTIVE_COPIES.append(template)
    env = os.environ.copy()
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_TEMPLATE_DIR"] = str(template)
    env["GIT_OPTIONAL_LOCKS"] = "0"

    def git(*args: str) -> None:
        proc = run_git(copy, list(args), env=env)
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "git failed").strip()
            raise CopyError(f"copy git {args[0]} failed: {detail}")

    git("init", "--template", str(template))
    git("config", "user.email", "planted-bugs@invalid")
    git("config", "user.name", "planted-bugs")
    git("config", "commit.gpgsign", "false")
    git("add", "-A")
    git("commit", "--allow-empty", "--no-verify", "-m", "planted-bugs copy")


def copy_repo(repo: Path) -> Path:
    dest = Path(tempfile.mkdtemp(prefix="planted-bugs-copy."))
    ACTIVE_COPIES.append(dest)
    target = dest / "repo"
    shutil.copytree(repo, target, ignore=COPY_IGNORE, symlinks=True)
    prepare_copy_links(repo, target)
    init_copy_repo(target)
    return target


def run_command(command: str, cwd: Path, timeout: int) -> tuple[str, int, str]:
    proc = subprocess.Popen(
        command,
        cwd=str(cwd),
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=True,
    )
    pgid = proc.pid
    ACTIVE_PGIDS.append(pgid)
    timed_out = False
    stdout = ""
    stderr = ""
    try:
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            kill_group(pgid)
            try:
                stdout, stderr = proc.communicate(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate(timeout=2)
        output = (stdout or "") + (stderr or "")
        if timed_out:
            return "timeout", 124, output
        return "ran", proc.returncode if proc.returncode is not None else 1, output
    finally:
        kill_group(pgid)
        if pgid in ACTIVE_PGIDS:
            ACTIVE_PGIDS.remove(pgid)


def command_never_ran(status: str, code: int, output: str) -> bool:
    if status == "timeout" or code == 0:
        return False
    if code in (126, 127):
        return True
    return bool(SHELL_START.search(output or ""))


def copy_is_broken(status: str, code: int, output: str) -> bool:
    if status == "timeout" or code == 0:
        return False
    if code in (126, 127):
        return True
    return bool(MISSING_MODULE.search(output or ""))


def is_ambiguous(status: str, code: int, output: str, baseline_output: str) -> bool:
    if status == "timeout" or code == 0:
        return False
    if command_never_ran(status, code, output) or copy_is_broken(status, code, output):
        return False
    if not LOOSE_MODULE.search(output or ""):
        return False
    return LOOSE_MODULE.search(baseline_output or "") is None


def apply_patch(copy: Path, patch: Path) -> str | None:
    proc = subprocess.run(
        ["patch", "-p1", "--forward", "--batch", "-i", str(patch)],
        cwd=str(copy),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        detail = (proc.stdout or proc.stderr or "patch failed").strip()
        return detail
    return None


def load_manifest(bugs_dir: Path) -> tuple[list[dict], str | None]:
    manifest = bugs_dir / "manifest.json"
    if not manifest.is_file():
        return [], f"missing {manifest}"
    try:
        raw = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [], f"manifest is not valid JSON: {exc}"
    bugs = raw.get("bugs") if isinstance(raw, dict) else None
    if not isinstance(bugs, list) or not bugs:
        return [], "zero planted bugs"
    loaded = []
    for index, item in enumerate(bugs):
        if not isinstance(item, dict):
            return [], f"bugs[{index}] must be an object"
        bug_id = item.get("id")
        behavior = item.get("behavior")
        patch = item.get("patch")
        probe = item.get("probe")
        if not all(isinstance(value, str) and value.strip() for value in (bug_id, behavior, patch, probe)):
            return [], f"bugs[{index}] needs id, behavior, patch, and probe"
        patch_path = (bugs_dir / patch).resolve()
        if not patch_path.is_file():
            return [], f"missing patch {patch}"
        loaded.append(
            {
                "id": bug_id.strip(),
                "behavior": behavior.strip(),
                "patch": patch_path,
                "probe": probe.strip(),
            }
        )
    return loaded, None


def decide_catch(
    probe_status,
    probe_code,
    probe_out,
    check_status,
    check_code,
    check_out,
    baseline_probe_out,
    baseline_check_out,
) -> str:
    """Caught only when the probe shows the behavior broke and the check then fails.

    Exit 126/127 and anchored shell-start or missing-module lines are a broken
    copy, not a catch. A timeout is its own result. An ambiguous failure is
    inconclusive, not a catch.
    """
    if probe_status == "timeout" or check_status == "timeout":
        return "timeout"
    if copy_is_broken(probe_status, probe_code, probe_out):
        return "broken_copy"
    if is_ambiguous(probe_status, probe_code, probe_out, baseline_probe_out):
        return "inconclusive"
    if probe_code == 0:
        return "probe_still_passes"
    if command_never_ran(check_status, check_code, check_out):
        return "check_never_ran"
    if copy_is_broken(check_status, check_code, check_out):
        return "broken_copy"
    if is_ambiguous(check_status, check_code, check_out, baseline_check_out):
        return "inconclusive"
    if check_code == 0:
        return "survived"
    return "caught"


def main(argv: list[str]) -> int:
    args = parse_args(argv)
    repo = Path(args.repo).resolve()
    bugs_dir = Path(args.bugs).resolve()
    check = args.check.strip()
    if not repo.is_dir():
        emit(f"missing repo {repo}")
        return 2
    if not check:
        emit("check command is empty")
        return 2
    if forbidden_command(check):
        emit("guard: check looks like deploy, publish, or migrate")
        return 2
    if args.timeout < 1:
        emit("timeout must be at least 1 second")
        return 2

    bugs, error = load_manifest(bugs_dir)
    if error:
        emit(error)
        return 2
    for bug in bugs:
        if forbidden_command(bug["probe"]):
            emit(f"guard: probe for {bug['id']} looks like deploy, publish, or migrate")
            return 2

    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGHUP, handle_stop)
    exit_code = 2
    interrupted = None
    before = None

    try:
        before = snapshot_repo(repo)
        baseline_probe_outs = {}
        baseline_probe = copy_repo(repo)
        for bug in bugs:
            probe_status, probe_code, probe_out = run_command(
                bug["probe"], baseline_probe, args.timeout
            )
            baseline_probe_outs[bug["id"]] = probe_out
            if probe_status == "timeout":
                emit(f"baseline probe timed out for {bug['id']}")
                exit_code = 3
                raise StopRun
            if probe_code != 0:
                emit(f"baseline probe failed for {bug['id']}: {bug['behavior']}")
                raise StopRun
        baseline = copy_repo(repo)
        check_status, check_code, check_out = run_command(check, baseline, args.timeout)
        if check_status == "timeout":
            emit("baseline check timed out")
            exit_code = 3
            raise StopRun
        if command_never_ran(check_status, check_code, check_out):
            emit("baseline check never ran")
            raise StopRun
        if check_code != 0:
            emit("baseline check failed on the unpatched copy")
            if check_out.strip():
                print(check_out, file=sys.stderr)
            raise StopRun
        print("ok: baseline check passed")

        survivors = []
        timeout_ids = []
        for bug in bugs:
            probe_copy = copy_repo(repo)
            patch_error = apply_patch(probe_copy, bug["patch"])
            if patch_error:
                emit(f"patch did not apply for {bug['id']}: {patch_error}")
                raise StopRun
            probe_status, probe_code, probe_out = run_command(
                bug["probe"], probe_copy, args.timeout
            )
            check_copy = copy_repo(repo)
            patch_error = apply_patch(check_copy, bug["patch"])
            if patch_error:
                emit(f"patch did not apply for {bug['id']}: {patch_error}")
                raise StopRun
            check_status, check_code, planted_out = run_command(
                check, check_copy, args.timeout
            )
            result = decide_catch(
                probe_status,
                probe_code,
                probe_out,
                check_status,
                check_code,
                planted_out,
                baseline_probe_outs[bug["id"]],
                check_out,
            )
            if result == "timeout":
                timeout_ids.append(bug["id"])
                print(f"timeout: {bug['id']}: {bug['behavior']}")
                continue
            if result == "broken_copy":
                emit(f"broken copy for {bug['id']}: missing dependency or command in the copy")
                raise StopRun
            if result == "inconclusive":
                emit(f"inconclusive for {bug['id']}: failure is not clearly a catch")
                raise StopRun
            if result == "probe_still_passes":
                emit(f"patch did not break the behavior for {bug['id']}")
                raise StopRun
            if result == "check_never_ran":
                emit(f"check never ran for {bug['id']}")
                raise StopRun
            if result == "survived":
                survivors.append(bug)
                print(f"survived: {bug['id']}: {bug['behavior']}")
                print(f"missing check: {check}")
                continue
            print(f"caught: {bug['id']}: {bug['behavior']}")

        after = snapshot_repo(repo)
        if after != before:
            emit("source repository changed during the run")
            raise StopRun

        if timeout_ids:
            emit("timeout is not a catch: " + ", ".join(timeout_ids))
            exit_code = 3
            raise StopRun
        if survivors:
            emit(f"{len(survivors)} planted bug(s) survived")
            exit_code = 1
            raise StopRun
        print("ok: every planted bug was caught")
        exit_code = 0
    except StopRun:
        pass
    except CopyError as exc:
        emit(str(exc))
        exit_code = 2
    except SystemExit as exc:
        interrupted = exc
    except Exception as exc:
        emit(f"unexpected error: {exc}")
        exit_code = 2
    finally:
        kill_active_groups()
        cleanup_copies()
        if before is not None:
            try:
                after = snapshot_repo(repo)
            except CopyError as exc:
                emit(str(exc))
                if interrupted is None:
                    exit_code = 2
            else:
                if after != before:
                    emit("source repository changed during cleanup")
                    if interrupted is None and exit_code == 0:
                        exit_code = 2
    if interrupted is not None:
        raise interrupted
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
