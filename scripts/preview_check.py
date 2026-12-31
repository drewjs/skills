#!/usr/bin/env python3
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


SIZES = (("desktop", 1280, 800), ("mobile", 390, 844))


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
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0 or not Path(dest).is_file() or Path(dest).stat().st_size < 1:
        detail = (proc.stderr or proc.stdout or "chrome screenshot failed").strip()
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
