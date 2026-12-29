#!/usr/bin/env python3
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "scripts" / "run-tier2.py"
MOCK = ROOT / "evals" / "tier2-harness" / "mock-compare.sh"
JUDGE = ROOT / "evals" / "tier2-harness" / "mock-judge-log.sh"
SKILL = ROOT / "skills" / "personal" / "repo-doctor" / "SKILL.md"
def empty_skill_commit():
    tree = subprocess.check_output(["git", "-C", str(ROOT), "mktree"], input="", text=True).strip()
    return subprocess.check_output(
        ["git", "-C", str(ROOT), "commit-tree", tree, "-m", "missing skill fixture"],
        text=True,
    ).strip()


def re_search_label(blob):
    return re.search(r"\b(?:old|new)\b", blob, re.IGNORECASE) is not None


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def sha256_file(path):
    digest = hashlib.sha256()
    digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def run_cli(args, env=None):
    merged = os.environ.copy()
    if env:
        merged.update(env)
    proc = subprocess.run(
        [sys.executable, str(CLI)] + list(args),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=merged,
        cwd=str(ROOT),
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode, out, proc.stdout or ""


def results_dir(stdout):
    path = ""
    for line in stdout.splitlines():
        if line.startswith("results: "):
            path = line.split(" ", 1)[1]
    return path


def skill_backup():
    return SKILL.read_text(encoding="utf-8")


def restore_skill(text):
    SKILL.write_text(text, encoding="utf-8")


def append_skill(extra):
    SKILL.write_text(skill_backup() + extra, encoding="utf-8")


def expect_error(args, needle):
    status, out, _stdout = run_cli(args)
    if status == 0:
        fail("expected error for %s\n%s" % (args, out))
    if needle not in out:
        fail("missing %r in error for %s\n%s" % (needle, args, out))


def test_errors():
    expect_error(
        ["--skill", "repo-doctor", "--baseline-ref", "no-such-ref", "--change", "rewrite"],
        "git ref does not exist",
    )
    expect_error(
        [
            "--skill",
            "repo-doctor",
            "--baseline-ref",
            empty_skill_commit(),
            "--change",
            "rewrite",
        ],
        "does not exist at",
    )
    expect_error(
        ["--skill", "repo-doctor", "--baseline-ref", "HEAD"],
        "requires --change",
    )
    expect_error(
        ["--skill", "repo-doctor", "--case", "no-such-case", "--dry-run"],
        "unknown case id",
    )
    expect_error(
        [
            "--skill",
            "repo-doctor",
            "--ablate",
            "no-such-heading",
            "--change",
            "removal",
        ],
        "ablate match is missing",
    )
    original = skill_backup()
    try:
        SKILL.write_text(
            original + "\n## Scratch notes\n\none\n\n## Scratch notes\n\ntwo\n",
            encoding="utf-8",
        )
        expect_error(
            [
                "--skill",
                "repo-doctor",
                "--ablate",
                "Scratch notes",
                "--change",
                "removal",
            ],
            "ablate match is ambiguous",
        )
    finally:
        restore_skill(original)
    expect_error(
        [
            "--skill",
            "repo-doctor",
            "--ablate",
            "Diagnose",
            "--change",
            "addition",
        ],
        "--ablate requires --change removal",
    )
    expect_error(
        ["--all", "--baseline-ref", "HEAD", "--change", "rewrite"],
        "requires --skill",
    )
    print("ok: compare errors")


def test_dry_run_and_checkout():
    before = sha256_file(SKILL)
    status_before = subprocess.check_output(
        ["git", "-C", str(ROOT), "status", "--porcelain"], text=True
    )
    status, out, stdout = run_cli(
        [
            "--skill",
            "repo-doctor",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--dry-run",
        ]
    )
    if status != 0:
        fail("compare dry-run failed\n%s" % out)
    if "planned runs: 14" not in stdout:
        fail("compare dry-run missing planned runs\n%s" % stdout)
    if "arm: arm_a" not in stdout or "arm: arm_b" not in stdout:
        fail("compare dry-run missing blinded arms\n%s" % stdout)
    if "arm: with_skill" in stdout or "arm: without_skill" in stdout:
        fail("compare dry-run used with/without arms\n%s" % stdout)
    if "/repo-doctor" not in stdout:
        fail("compare dry-run did not invoke the skill on both arms\n%s" % stdout)
    if sha256_file(SKILL) != before:
        fail("compare dry-run changed the working-tree skill")
    status_after = subprocess.check_output(
        ["git", "-C", str(ROOT), "status", "--porcelain"], text=True
    )
    if status_after != status_before:
        fail("compare dry-run changed the checkout\n%s" % status_after)
    print("ok: compare dry-run and checkout")


def test_kept_rejected_and_no_difference():
    original = skill_backup()
    try:
        SKILL.write_text(original + "\nIMPROVED_MARK\n", encoding="utf-8")
        status, out, stdout = run_cli(
            [
                "--skill",
                "repo-doctor",
                "--baseline-ref",
                "HEAD",
                "--change",
                "addition",
                "--runner-cmd",
                str(MOCK),
            ]
        )
        if status != 0 or "verdict: keep" not in stdout:
            fail("improved skill should be kept\n%s" % out)
        if "smoke check: k=1 is not proof" not in stdout:
            fail("k=1 compare missing smoke check label\n%s" % stdout)
        if "case quiet-docs-drift:" not in stdout:
            fail("compare missing raw pass counts per case\n%s" % stdout)
        kept_out = stdout

        SKILL.write_text(original + "\nBROKEN_MARK\n", encoding="utf-8")
        status, out, stdout = run_cli(
            [
                "--skill",
                "repo-doctor",
                "--baseline-ref",
                "HEAD",
                "--change",
                "rewrite",
                "--runner-cmd",
                str(MOCK),
            ]
        )
        if status == 0 or "verdict: reject" not in stdout:
            fail("planted worse edit should be rejected\n%s" % out)
        if "ok: version comparison kept" in stdout:
            fail("rejected compare printed keep\n%s" % stdout)
        rejected_out = stdout

        SKILL.write_text(
            original + "\nIMPROVED_MARK\n\n## Scratch notes\n\nharmless extra notes\n",
            encoding="utf-8",
        )
        status, out, stdout = run_cli(
            [
                "--skill",
                "repo-doctor",
                "--ablate",
                "Scratch notes",
                "--change",
                "removal",
                "--runner-cmd",
                str(MOCK),
            ]
        )
        if "verdict: no measurable difference" not in stdout:
            fail("full marks both sides should be no measurable difference\n%s" % out)
        if "verdict: keep" in stdout:
            fail("full marks reported a win\n%s" % stdout)
        nodiff_out = stdout
        return kept_out, rejected_out, nodiff_out
    finally:
        restore_skill(original)


def test_harmless_removal():
    original = skill_backup()
    try:
        SKILL.write_text(
            original + "\n## Scratch notes\n\nharmless extra notes\n",
            encoding="utf-8",
        )
        before = sha256_file(SKILL)
        status, out, stdout = run_cli(
            [
                "--skill",
                "repo-doctor",
                "--ablate",
                "Scratch notes",
                "--change",
                "removal",
                "--runner-cmd",
                str(MOCK),
            ]
        )
        if status != 0 or "verdict: keep" not in stdout:
            fail("harmless removal should pass\n%s" % out)
        if sha256_file(SKILL) != before:
            fail("ablate edited the source skill")
        print("ok: harmless removal")
    finally:
        restore_skill(original)


def test_partial_and_max_runs():
    status, out, stdout = run_cli(
        [
            "--skill",
            "repo-doctor",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--case",
            "notes-api-drift",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    if "partial: true" not in stdout:
        fail("partial run was not labeled partial\n%s" % out)
    if "promote_prune_passed: true" in stdout:
        fail("partial run produced a passing promote verdict\n%s" % out)
    if status == 0:
        fail("partial run should not exit 0 as a keep\n%s" % out)

    status, out, stdout = run_cli(
        [
            "--skill",
            "repo-doctor",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--max-runs",
            "1",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    if status != 2:
        fail("compare max-runs should exit 2, got %s\n%s" % (status, out))
    if "stopped: max-runs 1" not in stdout:
        fail("compare max-runs did not stop\n%s" % out)
    print("ok: partial and max-runs")


def test_judge_blinding():
    log = tempfile.mktemp(prefix="judge-log.")
    try:
        status, out, stdout = run_cli(
            [
                "--skill",
                "repo-doctor",
                "--baseline-ref",
                "HEAD",
                "--change",
                "rewrite",
                "--runner-cmd",
                str(MOCK),
                "--judge-cmd",
                str(JUDGE),
            ],
            env={"EVAL_JUDGE_LOG": log},
        )
        if not Path(log).is_file():
            fail("judge was not invoked\n%s" % out)
        blob = Path(log).read_text(encoding="utf-8")
        lowered = blob.lower()
        for needle in ("baseline", "working-tree", "ablated", "arm_a", "arm_b"):
            if needle in lowered:
                fail("judge payload labeled a side as %s\n%s" % (needle, blob))
        if re_search_label(blob):
            fail("judge payload labeled a side as old or new\n%s" % blob)
        print("ok: judge blinding")
    finally:
        try:
            os.unlink(log)
        except OSError:
            pass


def test_regrade():
    status, out, stdout = run_cli(
        [
            "--skill",
            "repo-doctor",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    path = results_dir(stdout)
    if not path:
        fail("compare run missing results path\n%s" % out)
    skill_dir = Path(path)
    if (skill_dir / "repo-doctor").is_dir():
        skill_dir = skill_dir / "repo-doctor"
    status, out, stdout = run_cli(["--regrade", str(skill_dir)])
    if "regrade: true" not in stdout:
        fail("regrade did not run offline\n%s" % out)
    artifacts = skill_dir / "artifacts"
    victim = next(artifacts.iterdir())
    shutil.rmtree(victim)
    status, out, _stdout = run_cli(["--regrade", str(skill_dir)])
    if status == 0:
        fail("regrade succeeded with missing fixture state\n%s" % out)
    if "saved fixture" not in out:
        fail("regrade missing clear error for missing fixture\n%s" % out)
    print("ok: regrade")


def main():
    if not MOCK.is_file() or not os.access(MOCK, os.X_OK):
        fail("missing executable mock-compare.sh")
    test_errors()
    test_dry_run_and_checkout()
    kept, rejected, nodiff = test_kept_rejected_and_no_difference()
    print("ok: kept comparison")
    print("ok: rejected comparison")
    print("ok: no-difference comparison")
    test_harmless_removal()
    test_partial_and_max_runs()
    test_judge_blinding()
    test_regrade()
    examples = ROOT / ".scratch" / "compare-examples"
    examples.mkdir(parents=True, exist_ok=True)
    (examples / "kept.txt").write_text(kept, encoding="utf-8")
    (examples / "rejected.txt").write_text(rejected, encoding="utf-8")
    (examples / "no-difference.txt").write_text(nodiff, encoding="utf-8")
    print("ok: version comparison tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
