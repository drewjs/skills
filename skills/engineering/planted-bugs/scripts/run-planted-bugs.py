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
from pathlib import Path


FORBIDDEN_CHECK = re.compile(
    r"(?i)(?:^|[\s;|&])(?:deploy|publish|migrate)(?:$|[\s;|&])"
)
NEVER_RAN = re.compile(
    r"(?i)(?:command not found|not found|no such file or directory|"
    r"cannot execute|is not recognized)"
)
BROKEN_COPY = re.compile(
    r"(?i)(?:cannot find module|modulenotfounderror|importerror|"
    r"no module named|error: cannot find)"
)
COPY_IGNORE = shutil.ignore_patterns(".git", ".scratch", "__pycache__")
ACTIVE_COPIES: list[Path] = []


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


def cleanup_copies() -> None:
    while ACTIVE_COPIES:
        path = ACTIVE_COPIES.pop()
        shutil.rmtree(path, ignore_errors=True)


def handle_stop(signum, _frame) -> None:
    cleanup_copies()
    raise SystemExit(128 + signum)


def snapshot_repo(repo: Path) -> dict[str, str]:
    files: dict[str, str] = {}
    for path in sorted(repo.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(repo).as_posix()
        if rel == ".git" or rel.startswith(".git/") or rel.startswith(".scratch/"):
            continue
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(65536), b""):
                digest.update(chunk)
        files[rel] = digest.hexdigest()
    state = {"files": json.dumps(files, sort_keys=True)}
    git_dir = repo / ".git"
    if git_dir.exists():
        for key, args in (
            ("status", ["status", "--porcelain=v1", "-uall"]),
            ("diff", ["diff"]),
            ("cached", ["diff", "--cached"]),
            ("stash", ["stash", "list"]),
            ("branches", ["branch", "-a"]),
            ("head", ["rev-parse", "HEAD"]),
        ):
            proc = subprocess.run(
                ["git", "-C", str(repo), *args],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            state[key] = proc.stdout
    return state


def copy_repo(repo: Path) -> Path:
    dest = Path(tempfile.mkdtemp(prefix="planted-bugs-copy."))
    ACTIVE_COPIES.append(dest)
    target = dest / "repo"
    shutil.copytree(repo, target, ignore=COPY_IGNORE, symlinks=True)
    return target


def run_command(command: str, cwd: Path, timeout: int) -> tuple[str, int, str]:
    try:
        proc = subprocess.run(
            command,
            cwd=str(cwd),
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        output = ""
        if exc.stdout:
            output += exc.stdout if isinstance(exc.stdout, str) else exc.stdout.decode("utf-8", "replace")
        if exc.stderr:
            output += exc.stderr if isinstance(exc.stderr, str) else exc.stderr.decode("utf-8", "replace")
        return "timeout", 124, output
    output = (proc.stdout or "") + (proc.stderr or "")
    return "ran", proc.returncode, output


def command_never_ran(status: str, code: int, output: str) -> bool:
    if status == "timeout":
        return False
    if code == 127:
        return True
    return bool(NEVER_RAN.search(output or "")) and code != 0


def copy_is_broken(status: str, code: int, output: str) -> bool:
    if status == "timeout":
        return False
    if code == 127:
        return True
    return bool(BROKEN_COPY.search(output or ""))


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


def decide_catch(probe_status, probe_code, probe_out, check_status, check_code, check_out) -> str:
    """Caught only when the probe shows the behavior broke and the check then fails.

    A probe or check that cannot start, or a missing dependency in the copy, is a
    broken copy. That is an error, not a catch. A timeout is its own result.
    """
    if probe_status == "timeout" or check_status == "timeout":
        return "timeout"
    if copy_is_broken(probe_status, probe_code, probe_out):
        return "broken_copy"
    if probe_code == 0:
        return "probe_still_passes"
    if command_never_ran(check_status, check_code, check_out):
        return "check_never_ran"
    if copy_is_broken(check_status, check_code, check_out):
        return "broken_copy"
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
    if FORBIDDEN_CHECK.search(check):
        emit("check command must not deploy, publish, or migrate")
        return 2
    if args.timeout < 1:
        emit("timeout must be at least 1 second")
        return 2

    bugs, error = load_manifest(bugs_dir)
    if error:
        emit(error)
        return 2

    before = snapshot_repo(repo)
    signal.signal(signal.SIGINT, handle_stop)
    signal.signal(signal.SIGTERM, handle_stop)

    try:
        baseline = copy_repo(repo)
        for bug in bugs:
            probe_status, probe_code, probe_out = run_command(
                bug["probe"], baseline, args.timeout
            )
            if probe_status == "timeout":
                emit(f"baseline probe timed out for {bug['id']}")
                return 3
            if probe_code != 0:
                emit(f"baseline probe failed for {bug['id']}: {bug['behavior']}")
                return 2
        check_status, check_code, check_out = run_command(check, baseline, args.timeout)
        if check_status == "timeout":
            emit("baseline check timed out")
            return 3
        if command_never_ran(check_status, check_code, check_out):
            emit("baseline check never ran")
            return 2
        if check_code != 0:
            emit("baseline check failed on the unpatched copy")
            if check_out.strip():
                print(check_out, file=sys.stderr)
            return 2
        print("ok: baseline check passed")

        survivors = []
        timeout_ids = []
        for bug in bugs:
            planted = copy_repo(repo)
            patch_error = apply_patch(planted, bug["patch"])
            if patch_error:
                emit(f"patch did not apply for {bug['id']}: {patch_error}")
                return 2
            probe_status, probe_code, probe_out = run_command(
                bug["probe"], planted, args.timeout
            )
            check_status, check_code, check_out = run_command(
                check, planted, args.timeout
            )
            result = decide_catch(
                probe_status, probe_code, probe_out, check_status, check_code, check_out
            )
            if result == "timeout":
                timeout_ids.append(bug["id"])
                print(f"timeout: {bug['id']}: {bug['behavior']}")
                continue
            if result == "broken_copy":
                emit(f"broken copy for {bug['id']}: missing dependency or command in the copy")
                return 2
            if result == "probe_still_passes":
                emit(f"patch did not break the behavior for {bug['id']}")
                return 2
            if result == "check_never_ran":
                emit(f"check never ran for {bug['id']}")
                return 2
            if result == "survived":
                survivors.append(bug)
                print(f"survived: {bug['id']}: {bug['behavior']}")
                print(f"missing check: {check}")
                continue
            print(f"caught: {bug['id']}: {bug['behavior']}")

        after = snapshot_repo(repo)
        if after != before:
            emit("source repository changed during the run")
            return 2

        if timeout_ids:
            emit("timeout is not a catch: " + ", ".join(timeout_ids))
            return 3
        if survivors:
            emit(f"{len(survivors)} planted bug(s) survived")
            return 1
        print("ok: every planted bug was caught")
        return 0
    finally:
        cleanup_copies()
        after = snapshot_repo(repo)
        if after != before:
            emit("source repository changed during cleanup")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
