#!/usr/bin/env python3
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path


CAPTURE_TIMEOUT_S = 30.0


def capture_timeout_s():
    raw = os.environ.get("PREVIEW_CHECK_TIMEOUT", "").strip()
    if not raw:
        return CAPTURE_TIMEOUT_S
    try:
        value = float(raw)
    except ValueError:
        sys.stderr.write("error: PREVIEW_CHECK_TIMEOUT is not a number\n")
        raise SystemExit(1)
    if value <= 0:
        sys.stderr.write("error: PREVIEW_CHECK_TIMEOUT must be positive\n")
        raise SystemExit(1)
    return value


def helper_path():
    here = Path(__file__).resolve().parent
    for name in ("preview_check.mjs", "preview-check.mjs"):
        candidate = here / name
        if candidate.is_file():
            return candidate
    sys.stderr.write("error: preview-check helper is missing\n")
    raise SystemExit(1)


def node_bin():
    found = shutil.which("node")
    if found:
        return found
    sys.stderr.write("error: node is required for preview-check\n")
    raise SystemExit(1)


def kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass


def main():
    port = os.environ.get("PREVIEW_PORT", "").strip()
    if not port:
        sys.stderr.write("error: PREVIEW_PORT is not set\n")
        return 1
    url = "http://127.0.0.1:%s/" % port
    out_dir = tempfile.mkdtemp(prefix="preview-check.")
    timeout = capture_timeout_s()
    proc = subprocess.Popen(
        [node_bin(), str(helper_path()), url, out_dir],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_group(proc)
        try:
            proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        sys.stderr.write("error: chrome screenshot timed out\n")
        return 1
    if proc.returncode != 0:
        detail = (stderr or stdout or "chrome screenshot failed").strip()
        sys.stderr.write(detail.splitlines()[0] + "\n")
        return proc.returncode or 1
    lines = [line for line in (stdout or "").splitlines() if line]
    if len(lines) != 2:
        sys.stderr.write("error: preview-check did not print two paths\n")
        return 1
    for path in lines:
        if not Path(path).is_file() or Path(path).stat().st_size < 1:
            sys.stderr.write("error: preview-check path missing\n")
            return 1
    sys.stdout.write("%s\n%s\n" % (lines[0], lines[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
