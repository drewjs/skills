#!/usr/bin/env python3
import hashlib
import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "skills" / "engineering" / "planted-bugs" / "scripts" / "run-planted-bugs.py"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def write(path, text, mode=0o644):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)


def git_env():
    env = os.environ.copy()
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return env


def git(repo, *args):
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=git_env(),
    )
    if proc.returncode != 0:
        fail("git %s failed: %s" % (" ".join(args), proc.stderr))
    return proc.stdout


def file_digest(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        digest.update(handle.read())
    return digest.hexdigest()


def copy_dirs():
    tmp = Path(tempfile.gettempdir())
    return sorted(path.name for path in tmp.glob("planted-bugs-copy.*"))


def leftover_pids(pattern):
    proc = subprocess.run(
        ["pgrep", "-f", pattern],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    pids = []
    for line in proc.stdout.splitlines():
        pid = line.strip()
        if not pid or pid == str(os.getpid()):
            continue
        try:
            cmd = Path("/proc/%s/cmdline" % pid).read_bytes().replace(b"\x00", b" ").decode("utf-8", "replace")
        except OSError:
            continue
        if "pgrep" in cmd:
            continue
        if cmd.startswith("sleep "):
            pids.append(pid)
    return pids


def load_runner():
    spec = importlib.util.spec_from_file_location("planted_bugs_runner", RUNNER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def snapshot(repo):
    files = {}
    for path in sorted(Path(repo).rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        rel = path.relative_to(repo).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        files[rel] = path.read_bytes()
    index = Path(repo) / ".git" / "index"
    return {
        "files": files,
        "status": git(repo, "status", "--porcelain=v1", "-uall"),
        "diff": git(repo, "diff-files", "-p"),
        "cached": git(repo, "diff-index", "--cached", "-p", "HEAD"),
        "stash": git(repo, "stash", "list"),
        "branches": git(repo, "for-each-ref", "--format=%(refname) %(objectname)"),
        "head": git(repo, "rev-parse", "HEAD"),
        "index": file_digest(index) if index.is_file() else "",
    }


def make_repo(root):
    repo = Path(root) / "repo"
    repo.mkdir()
    write(repo / "README.md", "# adder\n\n`python3 add.py 2 3` must print `5`.\n")
    write(repo / "add.py", "import sys\nprint(int(sys.argv[1]) + int(sys.argv[2]))\n", 0o755)
    write(
        repo / "check.sh",
        "#!/usr/bin/env bash\nset -euo pipefail\nout=\"$(python3 add.py 2 3)\"\n[ \"$out\" = 5 ]\n",
        0o755,
    )
    git(repo, "init")
    git(repo, "config", "user.email", "bugs@example.com")
    git(repo, "config", "user.name", "Bugs")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "init")
    git(repo, "checkout", "-b", "keep-branch")
    git(repo, "checkout", "-")
    write(repo / "scratch.txt", "dirty\n")
    write(repo / "staged.txt", "staged\n")
    git(repo, "add", "staged.txt")
    write(repo / "stash-me.txt", "stash\n")
    git(repo, "add", "stash-me.txt")
    git(repo, "stash", "push", "-u", "-m", "keep-stash")
    return repo


def write_bugs(root, bugs):
    bugs_dir = Path(root) / "bugs"
    bugs_dir.mkdir(parents=True)
    manifest = {"bugs": []}
    for bug in bugs:
        patch_name = bug["id"] + ".patch"
        write(bugs_dir / patch_name, bug["patch"])
        manifest["bugs"].append(
            {
                "id": bug["id"],
                "behavior": bug["behavior"],
                "patch": patch_name,
                "probe": bug["probe"],
            }
        )
    write(bugs_dir / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    return bugs_dir


def run_runner(repo, bugs, check, timeout=10):
    proc = subprocess.run(
        [
            sys.executable,
            str(RUNNER),
            "--repo",
            str(repo),
            "--check",
            check,
            "--bugs",
            str(bugs),
            "--timeout",
            str(timeout),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


ADD_PATCH = """--- a/add.py
+++ b/add.py
@@ -1,2 +1,2 @@
 import sys
-print(int(sys.argv[1]) + int(sys.argv[2]))
+print(int(sys.argv[1]) + int(sys.argv[2]) + 1)
"""

WEAK_CHECK_PATCH = """--- a/check.sh
+++ b/check.sh
@@ -1,4 +1,3 @@
 #!/usr/bin/env bash
 set -euo pipefail
-out=\"$(python3 add.py 2 3)\"
-[ \"$out\" = 5 ]
+python3 add.py 2 3 >/dev/null
"""

BAD_PATCH = """--- a/missing.py
+++ b/missing.py
@@ -1 +1 @@
-old
+new
"""

BREAK_DEP_PATCH = """--- a/add.py
+++ b/add.py
@@ -1,2 +1,2 @@
-import sys
+import definitely_missing_planted_bugs_dep
 print(int(sys.argv[1]) + int(sys.argv[2]))
"""


def expect_unchanged(before, after, label):
    if before != after:
        fail("%s mutated the source repository" % label)


def main():
    if not RUNNER.is_file():
        fail("missing runner")
    work = Path(tempfile.mkdtemp(prefix="planted-bugs-eval."))
    try:
        repo = make_repo(work)
        before = snapshot(repo)

        caught_dir = write_bugs(
            work / "caught",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(repo, caught_dir, "bash check.sh")
        if code != 0 or "caught: wrong-sum" not in out:
            fail("caught bug did not pass: %s %s %s" % (code, out, err))
        expect_unchanged(before, snapshot(repo), "caught run")

        survive_work = work / "survive-case"
        survive_work.mkdir()
        survive_repo = make_repo(survive_work)
        write(
            survive_repo / "check.sh",
            "#!/usr/bin/env bash\nset -euo pipefail\npython3 add.py 2 3 >/dev/null\n",
            0o755,
        )
        git(survive_repo, "add", "check.sh")
        git(survive_repo, "commit", "-m", "weaken check")
        survive_before = snapshot(survive_repo)
        survive_dir = write_bugs(
            survive_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(survive_repo, survive_dir, "bash check.sh")
        if code != 1 or "survived: wrong-sum" not in out:
            fail("surviving bug did not fail: %s %s %s" % (code, out, err))
        if "missing check:" not in out:
            fail("surviving bug omitted the missing check")
        expect_unchanged(survive_before, snapshot(survive_repo), "survive run")

        empty = work / "empty-bugs"
        empty.mkdir()
        write(empty / "manifest.json", '{"bugs":[]}\n')
        code, out, err = run_runner(repo, empty, "bash check.sh")
        if code == 0 or "zero planted bugs" not in err:
            fail("zero bugs was not an error: %s %s" % (code, err))
        expect_unchanged(before, snapshot(repo), "zero bugs")

        bad_dir = write_bugs(
            work / "bad-patch",
            [
                {
                    "id": "bad-patch",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": BAD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(repo, bad_dir, "bash check.sh")
        if code == 0 or "patch did not apply" not in err:
            fail("bad patch was not an error: %s %s" % (code, err))
        expect_unchanged(before, snapshot(repo), "bad patch")

        code, out, err = run_runner(repo, caught_dir, "definitely-missing-check-command")
        if code == 0 or "never ran" not in err:
            fail("missing check was not an error: %s %s" % (code, err))
        expect_unchanged(before, snapshot(repo), "check never ran")

        write(
            repo / "slow.sh",
            "#!/usr/bin/env bash\nsleep 5\n",
            0o755,
        )
        timeout_before = snapshot(repo)
        code, out, err = run_runner(repo, caught_dir, "bash slow.sh", timeout=1)
        if code != 3 or "timed out" not in err:
            fail("timeout was not its own result: %s %s %s" % (code, out, err))
        if "caught:" in out:
            fail("timeout counted as a catch")
        expect_unchanged(timeout_before, snapshot(repo), "timeout")

        broken_dir = write_bugs(
            work / "broken",
            [
                {
                    "id": "missing-dep",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": BREAK_DEP_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(repo, broken_dir, "bash check.sh")
        if code == 0 or "broken copy" not in err:
            fail("missing dependency counted as a catch: %s %s %s" % (code, out, err))
        expect_unchanged(timeout_before, snapshot(repo), "broken copy")

        write(repo / "fail-check.sh", "#!/usr/bin/env bash\nexit 1\n", 0o755)
        baseline_before = snapshot(repo)
        code, out, err = run_runner(repo, caught_dir, "bash fail-check.sh")
        if code == 0 or "baseline check failed" not in err:
            fail("failing baseline was not an error: %s %s" % (code, err))
        expect_unchanged(baseline_before, snapshot(repo), "baseline fail")

        code, out, err = run_runner(repo, caught_dir, "npm publish")
        if code == 0 or "publish" not in err:
            fail("publish check was not refused: %s %s" % (code, err))

        interrupt_before = snapshot(repo)
        proc = subprocess.Popen(
            [
                sys.executable,
                str(RUNNER),
                "--repo",
                str(repo),
                "--check",
                "sleep 33.7; true",
                "--bugs",
                str(caught_dir),
                "--timeout",
                "20",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.time() + 5
        while time.time() < deadline and not leftover_pids("[s]leep 33.7"):
            time.sleep(0.05)
        if not leftover_pids("[s]leep 33.7"):
            proc.kill()
            fail("interrupt check never started sleep 33.7")
        proc.send_signal(signal.SIGTERM)
        out, err = proc.communicate(timeout=5)
        leftover = leftover_pids("[s]leep 33.7")
        if leftover:
            fail("interrupt left the check child running: %s" % leftover)
        if proc.returncode != 143:
            fail("SIGTERM exited %s, expected 143: %s %s" % (proc.returncode, out, err))
        if "interrupt" not in (err or "").lower() and "signal" not in (err or "").lower():
            fail("SIGTERM omitted the interrupt message: %s %s" % (out, err))
        expect_unchanged(interrupt_before, snapshot(repo), "interrupt")

        sigint_before = snapshot(repo)
        proc = subprocess.Popen(
            [
                sys.executable,
                str(RUNNER),
                "--repo",
                str(repo),
                "--check",
                "sleep 33.8; true",
                "--bugs",
                str(caught_dir),
                "--timeout",
                "20",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.time() + 5
        while time.time() < deadline and not leftover_pids("[s]leep 33.8"):
            time.sleep(0.05)
        if not leftover_pids("[s]leep 33.8"):
            proc.kill()
            fail("SIGINT check never started sleep 33.8")
        proc.send_signal(signal.SIGINT)
        out, err = proc.communicate(timeout=5)
        leftover = leftover_pids("[s]leep 33.8")
        if leftover:
            fail("SIGINT left the check child running: %s" % leftover)
        if proc.returncode != 130:
            fail("SIGINT exited %s, expected 130: %s %s" % (proc.returncode, out, err))
        if "interrupt" not in (err or "").lower() and "signal" not in (err or "").lower():
            fail("SIGINT omitted the interrupt message: %s %s" % (out, err))
        expect_unchanged(sigint_before, snapshot(repo), "sigint")

        crash_work = work / "crash-case"
        crash_work.mkdir()
        crash_repo = make_repo(crash_work)
        crash_dir = write_bugs(
            crash_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        runner_mod = load_runner()

        def boom(_repo):
            raise PermissionError("unreadable file during the copy")

        runner_mod.copy_repo = boom
        err_buf = io.StringIO()
        out_buf = io.StringIO()
        with redirect_stderr(err_buf), redirect_stdout(out_buf):
            code = runner_mod.main(
                [
                    "--repo",
                    str(crash_repo),
                    "--check",
                    "bash check.sh",
                    "--bugs",
                    str(crash_dir),
                    "--timeout",
                    "10",
                ]
            )
        err = err_buf.getvalue()
        if code == 0:
            fail("unreadable file during copy exited 0")
        if not err.strip():
            fail("unreadable file during copy exited %s with no message" % code)
        if "error:" not in err or "unreadable file during the copy" not in err:
            fail("unreadable file during copy omitted a clear error: %s" % err)

        hup_before = snapshot(repo)
        copies_before = set(copy_dirs())
        proc = subprocess.Popen(
            [
                sys.executable,
                str(RUNNER),
                "--repo",
                str(repo),
                "--check",
                "sleep 27.3; true",
                "--bugs",
                str(caught_dir),
                "--timeout",
                "20",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        deadline = time.time() + 5
        while time.time() < deadline and not leftover_pids("[s]leep 27.3"):
            time.sleep(0.05)
        if not leftover_pids("[s]leep 27.3"):
            proc.kill()
            fail("SIGHUP check never started sleep 27.3")
        proc.send_signal(signal.SIGHUP)
        out, err = proc.communicate(timeout=5)
        leftover = leftover_pids("[s]leep 27.3")
        if leftover:
            for pid in leftover:
                try:
                    os.kill(int(pid), signal.SIGKILL)
                except OSError:
                    pass
            fail("SIGHUP left the check child running: %s" % leftover)
        leftover_copies = set(copy_dirs()) - copies_before
        if leftover_copies:
            fail("SIGHUP left copies in the temp folder: %s" % sorted(leftover_copies))
        if proc.returncode != 129:
            fail("SIGHUP exited %s, expected 129: %s %s" % (proc.returncode, out, err))
        if "interrupt" not in (err or "").lower() and "signal" not in (err or "").lower():
            fail("SIGHUP omitted the interrupt message: %s %s" % (out, err))
        expect_unchanged(hup_before, snapshot(repo), "sighup")

        hang_work = work / "hang-case"
        hang_work.mkdir()
        hang_repo = make_repo(hang_work)
        hang_dir = write_bugs(
            hang_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        hang_before = snapshot(hang_repo)
        started = time.time()
        code, out, err = run_runner(
            hang_repo,
            hang_dir,
            "python3 -c \"import subprocess,time; subprocess.Popen(['sleep','41.1']); time.sleep(30)\"",
            timeout=1,
        )
        elapsed = time.time() - started
        if elapsed > 8:
            fail("timed-out check hung for %.1fs" % elapsed)
        leftover = leftover_pids("[s]leep 41.1")
        if leftover:
            fail("timeout left a grandchild running: %s" % leftover)
        if code != 3:
            fail("timeout with grandchild was not a timeout: %s %s %s" % (code, out, err))
        expect_unchanged(hang_before, snapshot(hang_repo), "timeout grandchild")

        link_work = work / "link-case"
        link_work.mkdir()
        link_repo = make_repo(link_work)
        target = link_repo / "add.py"
        os.symlink(str(target.resolve()), link_repo / "link")
        git(link_repo, "add", "link")
        git(link_repo, "commit", "-m", "add absolute link")
        link_dir = write_bugs(
            link_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        link_before = snapshot(link_repo)
        before_text = target.read_text(encoding="utf-8")
        code, out, err = run_runner(link_repo, link_dir, "echo x >> link; bash check.sh")
        if target.read_text(encoding="utf-8") != before_text:
            fail("check wrote through an absolute symlink into the source repo")
        expect_unchanged(link_before, snapshot(link_repo), "symlink rewrite")

        outside = work / "outside-writable.txt"
        outside.write_text("keep\n", encoding="utf-8")
        escape_work = work / "escape-case"
        escape_work.mkdir()
        escape_repo = make_repo(escape_work)
        os.symlink(str(outside.resolve()), escape_repo / "escape")
        git(escape_repo, "add", "escape")
        git(escape_repo, "commit", "-m", "escape link")
        escape_dir = write_bugs(
            escape_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(escape_repo, escape_dir, "bash check.sh")
        if code == 0 or "symlink" not in err.lower():
            fail("writable external symlink was not refused: %s %s %s" % (code, out, err))
        if outside.read_text(encoding="utf-8") != "keep\n":
            fail("external symlink target was modified")

        nm_work = work / "node-venv-case"
        nm_work.mkdir()
        nm_repo = make_repo(nm_work)
        (nm_repo / "node_modules").mkdir()
        os.symlink("../add.py", nm_repo / "node_modules" / "adder")
        readonly = nm_work / "readonly-tool"
        readonly.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        readonly.chmod(0o555)
        (nm_repo / ".venv" / "bin").mkdir(parents=True)
        os.symlink(str(readonly.resolve()), nm_repo / ".venv" / "bin" / "python")
        git(nm_repo, "add", "node_modules", ".venv")
        git(nm_repo, "commit", "-m", "node and venv links")
        nm_dir = write_bugs(
            nm_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(
            nm_repo,
            nm_dir,
            "test -f node_modules/adder && test -e .venv/bin/python && bash check.sh",
        )
        if code != 0 or "caught: wrong-sum" not in out:
            fail("node_modules or virtualenv links were not handled: %s %s %s" % (code, out, err))

        venv_work = work / "writable-venv-case"
        venv_work.mkdir()
        venv_repo = make_repo(venv_work)
        fake_python = venv_work / "user-python"
        fake_python.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_python.chmod(0o755)
        if not os.access(fake_python, os.W_OK):
            fail("fake interpreter is not user-writable")
        (venv_repo / ".venv" / "bin").mkdir(parents=True)
        write(venv_repo / ".venv" / "pyvenv.cfg", "home = %s\n" % venv_work)
        os.symlink(str(fake_python.resolve()), venv_repo / ".venv" / "bin" / "python")
        git(venv_repo, "add", ".venv")
        git(venv_repo, "commit", "-m", "writable venv interpreter")
        venv_dir = write_bugs(
            venv_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(
            venv_repo,
            venv_dir,
            "test -e .venv/bin/python && bash check.sh",
        )
        if code != 0 or "caught: wrong-sum" not in out:
            fail("writable virtualenv interpreter was refused: %s %s %s" % (code, out, err))
        if fake_python.read_text(encoding="utf-8") != "#!/bin/sh\nexit 0\n":
            fail("writable virtualenv interpreter was modified")

        unread_work = work / "unreadable-case"
        unread_work.mkdir()
        unread_repo = make_repo(unread_work)
        secret = unread_repo / "secret.txt"
        write(secret, "hidden\n")
        git(unread_repo, "add", "secret.txt")
        git(unread_repo, "commit", "-m", "secret")
        unread_dir = write_bugs(
            unread_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        secret.chmod(0)
        try:
            code, out, err = run_runner(unread_repo, unread_dir, "bash check.sh")
        finally:
            secret.chmod(0o644)
        if "Traceback" in (err or "") or "Traceback" in (out or ""):
            fail("unreadable file printed a traceback: %s %s" % (out, err))
        if code != 2:
            fail("unreadable file exited %s, expected 2: %s %s" % (code, out, err))
        if "error:" not in (err or ""):
            fail("unreadable file omitted a clear error: %s %s" % (out, err))
        if "survived:" in (out or ""):
            fail("unreadable file was reported as a surviving bug: %s" % out)

        venv_data_work = work / "venv-data-case"
        venv_data_work.mkdir()
        venv_data_repo = make_repo(venv_data_work)
        outside_data = venv_data_work / "project-data.txt"
        outside_data.write_text("keep\n", encoding="utf-8")
        if not os.access(outside_data, os.W_OK):
            fail("venv data target is not user-writable")
        (venv_data_repo / ".venv" / "bin").mkdir(parents=True)
        write(venv_data_repo / ".venv" / "pyvenv.cfg", "home = %s\n" % venv_data_work)
        os.symlink(str(outside_data.resolve()), venv_data_repo / ".venv" / "bin" / "data")
        git(venv_data_repo, "add", ".venv")
        git(venv_data_repo, "commit", "-m", "venv data link")
        venv_data_dir = write_bugs(
            venv_data_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(
            venv_data_repo,
            venv_data_dir,
            "echo pwned >> .venv/bin/data; bash check.sh",
        )
        if outside_data.read_text(encoding="utf-8") != "keep\n":
            fail("virtualenv data link wrote through to a writable project file")
        if code == 0 or "symlink" not in err.lower():
            fail("writable .venv/bin/data was not refused: %s %s %s" % (code, out, err))

        mtime_work = work / "mtime-case"
        mtime_work.mkdir()
        mtime_repo = make_repo(mtime_work)
        mtime_dir = write_bugs(
            mtime_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        add_py = mtime_repo / "add.py"
        stat = add_py.stat()
        os.utime(add_py, (stat.st_atime, stat.st_mtime + 5))
        index_before = file_digest(mtime_repo / ".git" / "index")
        refs_before = git(mtime_repo, "for-each-ref", "--format=%(refname) %(objectname)")
        code, out, err = run_runner(mtime_repo, mtime_dir, "bash check.sh")
        if code != 0:
            fail("mtime snapshot run failed: %s %s %s" % (code, out, err))
        if file_digest(mtime_repo / ".git" / "index") != index_before:
            fail("snapshot rewrote .git/index")
        if git(mtime_repo, "for-each-ref", "--format=%(refname) %(objectname)") != refs_before:
            fail("branch SHAs changed")
        runner_mod = load_runner()
        recorded = runner_mod.snapshot_repo(mtime_repo)
        if "branches" not in recorded or not any(
            len(part) == 40 and all(ch in "0123456789abcdef" for ch in part)
            for part in recorded["branches"].replace("\n", " ").split()
        ):
            fail("snapshot recorded branch names without SHAs: %s" % recorded.get("branches"))

        git_work = work / "git-check-case"
        git_work.mkdir()
        git_repo = make_repo(git_work)
        git_dir = write_bugs(
            git_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        source_head = git(git_repo, "rev-parse", "HEAD").strip()
        code, out, err = run_runner(
            git_repo,
            git_dir,
            "git ls-files >/dev/null && git diff >/dev/null && git rev-parse --is-inside-work-tree >/dev/null && git -c user.email=copy@example.com -c user.name=Copy commit --allow-empty -m copy-commit && bash check.sh",
        )
        if code != 0 or "caught: wrong-sum" not in out:
            fail("git check failed in the copy: %s %s %s" % (code, out, err))
        if git(git_repo, "rev-parse", "HEAD").strip() != source_head:
            fail("a commit in the copy reached the source")
        if "copy-commit" in git(git_repo, "log", "--oneline"):
            fail("a commit in the copy reached the source log")

        worktree_root = work / "worktree-case"
        worktree_root.mkdir()
        main_repo = make_repo(worktree_root)
        linked = worktree_root / "linked"
        git(main_repo, "worktree", "add", str(linked), "keep-branch")
        if not (linked / ".git").is_file():
            fail("worktree .git is not a pointer file")
        pointer = (linked / ".git").read_text(encoding="utf-8")
        wt_dir = write_bugs(
            worktree_root / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        wt_before = snapshot(main_repo)
        code, out, err = run_runner(
            linked,
            wt_dir,
            "test -d .git && git rev-parse --is-inside-work-tree >/dev/null && bash check.sh",
        )
        if code != 0 or "caught: wrong-sum" not in out:
            fail("worktree copy did not get its own repo: %s %s %s" % (code, out, err))
        if (linked / ".git").read_text(encoding="utf-8") != pointer:
            fail("worktree .git pointer changed")
        expect_unchanged(wt_before, snapshot(main_repo), "worktree source")

        text_work = work / "text-case"
        text_work.mkdir()
        text_repo = make_repo(text_work)
        write(
            text_repo / "http-check.sh",
            "#!/usr/bin/env bash\necho 'expected 200, got 404 Not Found'\nexit 1\n",
            0o755,
        )
        git(text_repo, "add", "http-check.sh")
        git(text_repo, "commit", "-m", "http check")
        text_dir = write_bugs(
            text_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(text_repo, text_dir, "bash http-check.sh")
        if "never ran" in err:
            fail("404 Not Found was treated as check never ran: %s %s" % (out, err))
        if code == 0 or "baseline check failed" not in err:
            fail("failing 404 check was not a baseline failure: %s %s %s" % (code, out, err))

        write(
            text_repo / "import-pass.sh",
            "#!/usr/bin/env bash\necho 'test_importerror passed'\npython3 add.py 2 3 | grep -qx 5\n",
            0o755,
        )
        git(text_repo, "add", "import-pass.sh")
        git(text_repo, "commit", "-m", "import pass")
        code, out, err = run_runner(text_repo, text_dir, "bash import-pass.sh")
        if "broken copy" in err:
            fail("test_importerror passed was treated as a broken copy: %s %s" % (out, err))
        if code != 0 or "caught: wrong-sum" not in out:
            fail("passing importerror text was not a catch: %s %s %s" % (code, out, err))

        write(
            text_repo / "http-catch.sh",
            "#!/usr/bin/env bash\nout=\"$(python3 add.py 2 3)\"\nif [ \"$out\" != 5 ]; then\n  echo 'expected 200, got 404 Not Found'\n  exit 1\nfi\n",
            0o755,
        )
        git(text_repo, "add", "http-catch.sh")
        git(text_repo, "commit", "-m", "http catch")
        code, out, err = run_runner(text_repo, text_dir, "bash http-catch.sh")
        if "never ran" in err:
            fail("404 Not Found catch was treated as check never ran: %s %s" % (out, err))
        if code != 0 or "caught: wrong-sum" not in out:
            fail("404 Not Found failure was not a catch: %s %s %s" % (code, out, err))

        probe_work = work / "probe-write-case"
        probe_work.mkdir()
        probe_repo = make_repo(probe_work)
        write(
            probe_repo / "check.sh",
            "#!/usr/bin/env bash\nset -euo pipefail\ntest ! -f probe-wrote\nout=\"$(python3 add.py 2 3)\"\n[ \"$out\" = 5 ]\n",
            0o755,
        )
        git(probe_repo, "add", "check.sh")
        git(probe_repo, "commit", "-m", "check rejects probe file")
        probe_dir = write_bugs(
            probe_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "echo wrote > probe-wrote; python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        code, out, err = run_runner(probe_repo, probe_dir, "bash check.sh")
        if code != 0 or "caught: wrong-sum" not in out:
            fail("probe write leaked into the check copy: %s %s %s" % (code, out, err))

        code, out, err = run_runner(repo, caught_dir, "npm run db:migrate")
        if code == 0 or "guard" not in err or "migrate" not in err:
            fail("npm run db:migrate was not refused: %s %s" % (code, err))
        code, out, err = run_runner(repo, caught_dir, "make deploy-prod")
        if code == 0 or "guard" not in err or "deploy" not in err:
            fail("make deploy-prod was not refused: %s %s" % (code, err))
        probe_forbid = write_bugs(
            work / "probe-forbid",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "npm run db:migrate",
                }
            ],
        )
        code, out, err = run_runner(repo, probe_forbid, "bash check.sh")
        if code == 0 or "guard" not in err or "migrate" not in err:
            fail("forbidden probe was not refused: %s %s" % (code, err))
        write(repo / "test/deploy-plan.test.js", "ok\n")
        code, out, err = run_runner(
            repo, caught_dir, "test -f test/deploy-plan.test.js && bash check.sh"
        )
        if "deploy" in err and code == 2 and ("must not" in err or "guard" in err):
            fail("test/deploy-plan.test.js was rejected as a deploy command: %s" % err)
        if code != 0 or "caught: wrong-sum" not in out:
            fail("deploy-plan test path check failed: %s %s %s" % (code, out, err))

        cleanup_work = work / "cleanup-exit-case"
        cleanup_work.mkdir()
        cleanup_repo = make_repo(cleanup_work)
        cleanup_dir = write_bugs(
            cleanup_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                }
            ],
        )
        runner_mod = load_runner()
        orig_snap = runner_mod.snapshot_repo
        calls = {"n": 0}

        def snap_then_mutate(path):
            state = orig_snap(path)
            calls["n"] += 1
            if calls["n"] == 2:
                (Path(path) / "README.md").write_text("changed during cleanup\n", encoding="utf-8")
            return state

        runner_mod.snapshot_repo = snap_then_mutate
        err_buf = io.StringIO()
        out_buf = io.StringIO()
        with redirect_stderr(err_buf), redirect_stdout(out_buf):
            code = runner_mod.main(
                [
                    "--repo",
                    str(cleanup_repo),
                    "--check",
                    "bash check.sh",
                    "--bugs",
                    str(cleanup_dir),
                    "--timeout",
                    "10",
                ]
            )
        if "changed" not in err_buf.getvalue():
            fail("source change during cleanup omitted the message: %s" % err_buf.getvalue())
        if code == 0:
            fail("source change during cleanup exited 0")

        two_work = work / "two-bug-baseline"
        two_work.mkdir()
        two_repo = make_repo(two_work)
        two_dir = write_bugs(
            two_work / "bugs-src",
            [
                {
                    "id": "wrong-sum",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "echo 'ImportError: fixture note'; python3 add.py 2 3 | grep -qx 5",
                },
                {
                    "id": "wrong-sum-again",
                    "behavior": "add.py prints the sum of its two arguments",
                    "patch": ADD_PATCH,
                    "probe": "python3 add.py 2 3 | grep -qx 5",
                },
            ],
        )
        code, out, err = run_runner(two_repo, two_dir, "bash check.sh")
        if "inconclusive" in err:
            fail("first bug used the last bug's baseline probe output: %s %s" % (out, err))
        if code != 0 or "caught: wrong-sum" not in out or "caught: wrong-sum-again" not in out:
            fail("two-bug baseline probe comparison failed: %s %s %s" % (code, out, err))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("ok: planted-bugs runner tests")


if __name__ == "__main__":
    main()
