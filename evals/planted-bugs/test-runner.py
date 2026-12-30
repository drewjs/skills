#!/usr/bin/env python3
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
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


def git(repo, *args):
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        fail("git %s failed: %s" % (" ".join(args), proc.stderr))
    return proc.stdout


def snapshot(repo):
    files = {}
    for path in sorted(Path(repo).rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(repo).as_posix()
        if rel == ".git" or rel.startswith(".git/"):
            continue
        files[rel] = path.read_bytes()
    return {
        "files": files,
        "status": git(repo, "status", "--porcelain=v1", "-uall"),
        "diff": git(repo, "diff"),
        "cached": git(repo, "diff", "--cached"),
        "stash": git(repo, "stash", "list"),
        "branches": git(repo, "branch", "-a"),
        "head": git(repo, "rev-parse", "HEAD"),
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
                "bash slow.sh",
                "--bugs",
                str(caught_dir),
                "--timeout",
                "20",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        time.sleep(0.4)
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=5)
        expect_unchanged(interrupt_before, snapshot(repo), "interrupt")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("ok: planted-bugs runner tests")


if __name__ == "__main__":
    main()
