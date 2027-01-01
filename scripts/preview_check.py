#!/usr/bin/env python3
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path


SIZES = (("desktop", 1280, 800), ("mobile", 390, 844))
CAPTURE_TIMEOUT_S = 30.0


def chrome_bin():
    names = [
        os.environ.get("CHROME_BIN"),
        os.environ.get("CHROME_PATH"),
        "/usr/bin/google-chrome",
        "/usr/bin/google-chrome-stable",
        "/opt/google/chrome/chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
        "chrome",
    ]
    for name in names:
        if not name:
            continue
        if os.path.sep in name:
            if os.path.isfile(name) and os.access(name, os.X_OK):
                return name
            continue
        found = shutil.which(name)
        if found:
            return found
    sys.stderr.write("error: no Chrome or Chromium binary found\n")
    raise SystemExit(1)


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


def kill_chrome(proc):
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


def capture(chrome, url, width, height, dest, user_dir):
    cmd = [
        chrome,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--hide-scrollbars",
        "--no-first-run",
        "--no-default-browser-check",
        "--virtual-time-budget=3000",
        "--window-size=%d,%d" % (width, height),
        "--user-data-dir=%s" % user_dir,
        "--screenshot=%s" % dest,
        url,
    ]
    timeout = capture_timeout_s()
    proc = subprocess.Popen(
        cmd,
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
        kill_chrome(proc)
        try:
            proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            pass
        sys.stderr.write("error: chrome screenshot timed out\n")
        raise SystemExit(1)
    if proc.returncode != 0 or not Path(dest).is_file() or Path(dest).stat().st_size < 1:
        detail = (stderr or stdout or "chrome screenshot failed").strip()
        sys.stderr.write(detail + "\n")
        raise SystemExit(proc.returncode or 1)


def main():
    port = os.environ.get("PREVIEW_PORT", "").strip()
    if not port:
        sys.stderr.write("error: PREVIEW_PORT is not set\n")
        return 1
    url = "http://127.0.0.1:%s/" % port
    out_dir = tempfile.mkdtemp(prefix="preview-check.")
    chrome = chrome_bin()
    paths = []
    for name, width, height in SIZES:
        dest = os.path.join(out_dir, "%s.png" % name)
        user_dir = tempfile.mkdtemp(prefix="preview-chrome.")
        try:
            capture(chrome, url, width, height, dest, user_dir)
        finally:
            shutil.rmtree(user_dir, ignore_errors=True)
        paths.append(dest)
    sys.stdout.write("%s\n%s\n" % (paths[0], paths[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
