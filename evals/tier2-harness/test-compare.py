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


SOURCE = Path(__file__).resolve().parents[2]
ROOT = SOURCE
CLI = ROOT / "scripts" / "run-tier2.py"
MOCK = ROOT / "evals" / "tier2-harness" / "mock-compare.sh"
JUDGE = ROOT / "evals" / "tier2-harness" / "mock-judge-log.sh"
AB_MOCK = ROOT / "evals" / "tier2-harness" / "mock-ab.sh"
SKILL = ROOT / "skills" / "personal" / "setup-repo" / "SKILL.md"
CLONE_TMP = None
GIT_ENV = {
    "GIT_AUTHOR_NAME": "eval",
    "GIT_AUTHOR_EMAIL": "eval@invalid",
    "GIT_COMMITTER_NAME": "eval",
    "GIT_COMMITTER_EMAIL": "eval@invalid",
}


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def sha256_file(path):
    digest = hashlib.sha256()
    digest.update(Path(path).read_bytes())
    return digest.hexdigest()


def overlay_tree(src, dest):
    for dirpath, dirnames, filenames in os.walk(src):
        rel = Path(dirpath).relative_to(src)
        dirnames[:] = [name for name in dirnames if name not in {".git", ".scratch"}]
        target = dest / rel
        target.mkdir(parents=True, exist_ok=True)
        for name in filenames:
            shutil.copy2(Path(dirpath) / name, target / name)


def bind_clone():
    global ROOT, CLI, MOCK, JUDGE, AB_MOCK, SKILL, CLONE_TMP
    CLONE_TMP = Path(tempfile.mkdtemp(prefix="tier2-compare-clone."))
    clone = CLONE_TMP / "repo"
    subprocess.check_call(
        ["git", "clone", "--local", "--no-hardlinks", str(SOURCE), str(clone)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    overlay_tree(SOURCE, clone)
    ROOT = clone
    CLI = ROOT / "scripts" / "run-tier2.py"
    MOCK = ROOT / "evals" / "tier2-harness" / "mock-compare.sh"
    JUDGE = ROOT / "evals" / "tier2-harness" / "mock-judge-log.sh"
    AB_MOCK = ROOT / "evals" / "tier2-harness" / "mock-ab.sh"
    SKILL = ROOT / "skills" / "personal" / "setup-repo" / "SKILL.md"


def run_cli(args, env=None):
    merged = os.environ.copy()
    merged.update(GIT_ENV)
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


def skill_dir_from(stdout):
    path = Path(results_dir(stdout))
    if (path / "setup-repo").is_dir():
        return path / "setup-repo"
    return path


def write_skill(text):
    SKILL.write_text(text, encoding="utf-8")


def base_skill():
    return subprocess.check_output(
        ["git", "-C", str(ROOT), "show", "HEAD:skills/personal/setup-repo/SKILL.md"],
        text=True,
    )


def empty_skill_commit():
    env = os.environ.copy()
    env.update(GIT_ENV)
    tree = subprocess.check_output(
        ["git", "-C", str(ROOT), "mktree"], input="", text=True, env=env
    ).strip()
    return subprocess.check_output(
        ["git", "-C", str(ROOT), "commit-tree", tree, "-m", "missing skill fixture"],
        text=True,
        env=env,
    ).strip()


def expect_error(args, needle):
    status, out, _stdout = run_cli(args)
    if status == 0:
        fail("expected error for %s\n%s" % (args, out))
    if needle not in out:
        fail("missing %r in error for %s\n%s" % (needle, args, out))


def test_errors():
    expect_error(
        ["--skill", "setup-repo", "--baseline-ref", "no-such-ref", "--change", "rewrite"],
        "git ref does not exist",
    )
    expect_error(
        [
            "--skill",
            "setup-repo",
            "--baseline-ref",
            empty_skill_commit(),
            "--change",
            "rewrite",
        ],
        "does not exist at",
    )
    expect_error(
        ["--skill", "setup-repo", "--baseline-ref", "HEAD"],
        "requires --change",
    )
    expect_error(
        ["--skill", "setup-repo", "--case", "no-such-case", "--dry-run"],
        "unknown case id",
    )
    expect_error(
        [
            "--skill",
            "setup-repo",
            "--ablate",
            "no-such-heading",
            "--change",
            "removal",
        ],
        "ablate match is missing",
    )
    write_skill(base_skill() + "\n## Scratch notes\n\none\n\n## Scratch notes\n\ntwo\n")
    expect_error(
        [
            "--skill",
            "setup-repo",
            "--ablate",
            "Scratch notes",
            "--change",
            "removal",
        ],
        "ablate match is ambiguous",
    )
    write_skill(base_skill())
    expect_error(
        [
            "--skill",
            "setup-repo",
            "--ablate",
            "Set up",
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


def test_fenced_headings():
    scripts = ROOT / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import tier2_compare

    skill_dir = Path(tempfile.mkdtemp(prefix="ablate-fence."))
    try:
        skill = skill_dir / "SKILL.md"
        skill.write_text(
            "# Skill\n\n## Scratch notes\n\nreal section\n\n## After\n\nlater\n\n```\n## Scratch notes\n# shell comment\n```\n",
            encoding="utf-8",
        )
        try:
            tier2_compare.ablate_skill(skill_dir, "Scratch notes")
        except Exception as exc:
            fail("fenced duplicate heading should not make the real heading ambiguous: %s" % exc)
        text = skill.read_text(encoding="utf-8")
        if "real section" in text:
            fail("ablate left the real heading section\n%s" % text)
        if "```\n## Scratch notes\n# shell comment\n```" not in text:
            fail("ablate treated a fenced heading as a section\n%s" % text)
        skill.write_text(
            "# Skill\n\n## Scratch notes\n\nkeep going\n\n```\n## After\n```\n\nstill in section\n\n## After\n\nlater\n",
            encoding="utf-8",
        )
        tier2_compare.ablate_skill(skill_dir, "Scratch notes")
        text = skill.read_text(encoding="utf-8")
        if "keep going" in text or "still in section" in text:
            fail("ablate ended early on a fenced heading\n%s" % text)
        if "## After" not in text or "later" not in text:
            fail("ablate dropped the next real section\n%s" % text)
        print("ok: fenced headings")
    finally:
        shutil.rmtree(skill_dir, ignore_errors=True)


def test_dry_run_and_checkout():
    before = sha256_file(SKILL)
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--dry-run",
        ]
    )
    if status != 0:
        fail("compare dry-run failed\n%s" % out)
    if "planned runs: 32" not in stdout:
        fail("compare dry-run missing planned runs\n%s" % stdout)
    if "projected token budget:" not in stdout:
        fail("compare dry-run missing projected token budget\n%s" % stdout)
    if "arm: arm_a" not in stdout or "arm: arm_b" not in stdout:
        fail("compare dry-run missing blinded arms\n%s" % stdout)
    if sha256_file(SKILL) != before:
        fail("compare dry-run changed the clone skill")
    print("ok: compare dry-run and checkout")


def test_rewrites():
    write_skill(base_skill() + "\nIMPROVED_MARK\n")
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    if status != 0 or 'rewrite vs HEAD: keep' not in stdout:
        fail("improved rewrite should be kept\n%s" % out)
    if "smoke check: k=1 is not proof" in stdout:
        fail("k=2 compare should not be labeled a smoke check\n%s" % stdout)
    kept_out = stdout

    write_skill(base_skill() + "\nBROKEN_MARK\n")
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    if status == 0 or "rewrite vs HEAD: revert" not in stdout:
        fail("planted worse rewrite should be rejected\n%s" % out)
    rejected_out = stdout
    write_skill(base_skill())
    return kept_out, rejected_out


def test_removals():
    write_skill(base_skill() + "\n## Quiet docs rule\n\nIMPROVED_MARK\n")
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--ablate",
            "Quiet docs rule",
            "--change",
            "removal",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    if status == 0 or 'removal of "Quiet docs rule": revert' not in stdout:
        fail("harmful removal should be rejected\n%s" % out)
    harmful_out = stdout

    write_skill(base_skill() + "\n## Scratch notes\n\nharmless extra notes\n")
    before = sha256_file(SKILL)
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--ablate",
            "Scratch notes",
            "--change",
            "removal",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    if status != 0 or 'removal of "Scratch notes": safe to remove' not in stdout:
        fail("safe removal should pass\n%s" % out)
    if sha256_file(SKILL) != before:
        fail("ablate edited the source skill")
    safe_out = stdout

    write_skill(base_skill() + "\n## Broken rule\n\nBROKEN_MARK\n")
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--ablate",
            "Broken rule",
            "--change",
            "removal",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    if status != 0 or 'removal of "Broken rule": safe to remove' not in stdout:
        fail("helpful removal should pass\n%s" % out)

    write_skill(
        base_skill() + "\nIMPROVED_MARK\n\n## Scratch notes\n\nharmless extra notes\n"
    )
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--ablate",
            "Scratch notes",
            "--change",
            "removal",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    if status != 0:
        fail("full-mark removal should pass\n%s" % out)
    if "verdict: no measurable difference" not in stdout:
        fail("full marks both sides should be no measurable difference\n%s" % out)
    if "these cases can't detect a difference" not in stdout:
        fail("full-mark removal missing undetectable-difference note\n%s" % out)
    if "promote_prune_passed: true" not in stdout:
        fail("full-mark removal should pass\n%s" % out)
    nodiff_out = stdout
    write_skill(base_skill())
    return harmful_out, safe_out, nodiff_out


def test_rewrite_no_difference():
    write_skill(base_skill() + "\nIMPROVED_MARK\n")
    env = os.environ.copy()
    env.update(GIT_ENV)
    subprocess.check_call(
        ["git", "-C", str(ROOT), "add", "skills/personal/setup-repo/SKILL.md"],
        env=env,
    )
    subprocess.check_call(
        ["git", "-C", str(ROOT), "commit", "-m", "improved skill fixture"],
        env=env,
        stdout=subprocess.DEVNULL,
    )
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--runner-cmd",
            str(MOCK),
        ]
    )
    if "verdict: no measurable difference" not in stdout:
        fail("full-mark rewrite should be no measurable difference\n%s" % out)
    if status == 0 or "promote_prune_passed: true" in stdout:
        fail("full-mark rewrite should not pass\n%s" % out)
    subprocess.check_call(
        ["git", "-C", str(ROOT), "reset", "--soft", "HEAD~1"],
        env=env,
        stdout=subprocess.DEVNULL,
    )
    subprocess.check_call(
        ["git", "-C", str(ROOT), "restore", "--staged", "--worktree", "skills/personal/setup-repo/SKILL.md"],
        env=env,
    )
    write_skill(base_skill())
    print("ok: rewrite no difference does not pass")


def test_partial_and_max_runs():
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--case",
            "blank-app-plan",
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
            "setup-repo",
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
    skill_dir = skill_dir_from(stdout)
    before_grading = (skill_dir / "grading.json").read_text(encoding="utf-8")
    before_benchmark = (skill_dir / "benchmark.json").read_text(encoding="utf-8")
    status, out, stdout = run_cli(["--regrade", str(skill_dir)])
    if status == 0:
        fail("regrade of a max-runs stop should not pass\n%s" % out)
    if "stopped: true" not in stdout:
        fail("regrade lost the max-runs stop\n%s" % out)
    if (skill_dir / "grading.json").read_text(encoding="utf-8") != before_grading:
        fail("regrade overwrote original grading.json")
    if (skill_dir / "benchmark.json").read_text(encoding="utf-8") != before_benchmark:
        fail("regrade overwrote original benchmark.json")
    print("ok: partial and max-runs")


def test_judge_blinding():
    log = tempfile.mktemp(prefix="judge-log.")
    try:
        status, out, stdout = run_cli(
            [
                "--skill",
                "setup-repo",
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
        if re.search(r"\b(?:old|new)\b", blob, re.IGNORECASE):
            fail("judge payload labeled a side as old or new\n%s" % blob)
        print("ok: judge blinding")
    finally:
        try:
            os.unlink(log)
        except OSError:
            pass


def test_regrade():
    write_skill(base_skill() + "\nIMPROVED_MARK\n")
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--baseline-ref",
            "HEAD",
            "--change",
            "rewrite",
            "--runner-cmd",
            str(MOCK),
            "--judge-cmd",
            str(JUDGE),
        ]
    )
    skill_dir = skill_dir_from(stdout)
    if not skill_dir.is_dir():
        fail("compare run missing results path\n%s" % out)
    grading = json.loads((skill_dir / "grading.json").read_text(encoding="utf-8"))
    transcript = grading["cases"][0]["transcript"]
    if Path(transcript).is_absolute():
        fail("transcript path should be relative: %s" % transcript)
    before_grading = (skill_dir / "grading.json").read_text(encoding="utf-8")
    before_benchmark = (skill_dir / "benchmark.json").read_text(encoding="utf-8")
    status, out, stdout = run_cli(["--regrade", str(skill_dir)])
    if "regrade: true" not in stdout:
        fail("regrade did not run offline\n%s" % out)
    if (skill_dir / "grading.json").read_text(encoding="utf-8") != before_grading:
        fail("regrade overwrote original grading.json")
    if (skill_dir / "benchmark.json").read_text(encoding="utf-8") != before_benchmark:
        fail("regrade overwrote original benchmark.json")
    original_benchmark = json.loads(before_benchmark)
    if not original_benchmark.get("judge"):
        fail("original compare run lost judge results")
    regrade_root = skill_dir / "regrades"
    if not regrade_root.is_dir() or not any(regrade_root.iterdir()):
        fail("regrade did not write a new directory\n%s" % out)

    status, out, stdout = run_cli(
        ["--regrade", str(skill_dir), "--case", "blank-app-plan"]
    )
    if "partial: true" not in stdout:
        fail("filtered regrade was not marked partial\n%s" % out)
    if status == 0 or "promote_prune_passed: true" in stdout:
        fail("filtered regrade passed\n%s" % out)
    if (skill_dir / "grading.json").read_text(encoding="utf-8") != before_grading:
        fail("filtered regrade overwrote original grading.json")

    moved = Path(tempfile.mkdtemp(prefix="regrade-moved.")) / "skill"
    shutil.copytree(skill_dir, moved)
    status, out, stdout = run_cli(["--regrade", str(moved)])
    if "regrade: true" not in stdout:
        fail("regrade failed after moving the results directory\n%s" % out)
    shutil.rmtree(moved.parent, ignore_errors=True)

    artifacts = skill_dir / "artifacts"
    victim = next(artifacts.iterdir())
    shutil.rmtree(victim)
    status, out, _stdout = run_cli(["--regrade", str(skill_dir)])
    if status == 0:
        fail("regrade succeeded with missing fixture state\n%s" % out)
    if "saved fixture" not in out:
        fail("regrade missing clear error for missing fixture\n%s" % out)
    write_skill(base_skill())
    print("ok: regrade")


def write_exec(path, body):
    Path(path).write_text(body, encoding="utf-8")
    os.chmod(path, 0o755)


def crash_runner(dest, crash_when_marked):
    marked = "CRASH_MARK" in crash_when_marked
    write_exec(
        dest,
        """#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%%s\\n' 'Setting token details for client token ring {"usedTokens":1,"maxTokens":256000,"inputTokens":1,"outputTokens":0,"cacheReadTokens":0,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"
skill_md=""
for candidate in \\
  "${HOME}/.agents/skills/setup-repo/SKILL.md" \\
  .agents/skills/setup-repo/SKILL.md; do
  [ -f "$candidate" ] || continue
  skill_md="$candidate"
  break
done
skill_text=""
if [ -n "$skill_md" ]; then
  skill_text="$(cat "$skill_md")"
fi
marked=0
if printf '%%s\\n' "$skill_text" | grep -q 'CRASH_MARK'; then
  marked=1
fi
if [ -n "$skill_md" ] && [ "$marked" -eq %s ]; then
  exit 7
fi
exec %s "$@"
"""
        % (1 if marked else 0, MOCK),
    )


def timeout_runner(dest):
    write_exec(
        dest,
        """#!/usr/bin/env bash
set -euo pipefail
skill_md=""
for candidate in \\
  "${HOME}/.agents/skills/setup-repo/SKILL.md" \\
  .agents/skills/setup-repo/SKILL.md; do
  [ -f "$candidate" ] || continue
  skill_md="$candidate"
  break
done
skill_text=""
if [ -n "$skill_md" ]; then
  skill_text="$(cat "$skill_md")"
fi
if [ -n "$skill_md" ] && ! printf '%%s\\n' "$skill_text" | grep -q 'CRASH_MARK'; then
  if pwd | grep -q 'empty-lib'; then
    sleep 30
  fi
fi
exec %s "$@"
"""
        % MOCK,
    )


def without_skill_crash_runner(dest):
    write_exec(
        dest,
        """#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%%s\\n' 'Setting token details for client token ring {"usedTokens":1,"maxTokens":256000,"inputTokens":1,"outputTokens":0,"cacheReadTokens":0,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"
skill_root=""
for candidate in .agents/skills/* "${HOME}/.agents/skills/"*; do
  [ -f "$candidate/SKILL.md" ] || continue
  skill_root="$candidate"
done
if [ -z "$skill_root" ]; then
  exit 7
fi
exec %s "$@"
"""
        % AB_MOCK,
    )


def assert_inconclusive(status, out, stdout, skill_dir, label):
    if status == 0:
        fail("%s should exit nonzero\n%s" % (label, out))
    if "verdict: inconclusive" not in stdout:
        fail("%s missing inconclusive verdict\n%s" % (label, out))
    if "rerun " not in stdout:
        fail("%s action line did not name runs to rerun\n%s" % (label, out))
    if "promote_prune_passed: true" in stdout:
        fail("%s printed a passing promote verdict\n%s" % (label, out))
    if "promote_prune_passed: false" not in stdout:
        fail("%s missing promote_prune_passed false\n%s" % (label, out))
    benchmark = json.loads((skill_dir / "benchmark.json").read_text(encoding="utf-8"))
    if benchmark.get("verdict") != "inconclusive":
        fail("%s benchmark verdict is %s\n%s" % (label, benchmark.get("verdict"), out))
    if benchmark.get("promote_prune_passed"):
        fail("%s benchmark still marked promote_prune_passed\n%s" % (label, out))


def regrade_inconclusive(skill_dir, label):
    before_grading = (skill_dir / "grading.json").read_text(encoding="utf-8")
    before_benchmark = (skill_dir / "benchmark.json").read_text(encoding="utf-8")
    status, out, stdout = run_cli(["--regrade", str(skill_dir)])
    if status == 0:
        fail("%s regrade should exit nonzero\n%s" % (label, out))
    if "verdict: inconclusive" not in stdout:
        fail("%s regrade missing inconclusive verdict\n%s" % (label, out))
    if "rerun " not in stdout:
        fail("%s regrade action line did not name runs to rerun\n%s" % (label, out))
    if "promote_prune_passed: true" in stdout or "ok: version comparison kept" in stdout:
        fail("%s regrade passed\n%s" % (label, out))
    if (skill_dir / "grading.json").read_text(encoding="utf-8") != before_grading:
        fail("%s regrade overwrote original grading.json" % label)
    if (skill_dir / "benchmark.json").read_text(encoding="utf-8") != before_benchmark:
        fail("%s regrade overwrote original benchmark.json" % label)
    regrade_root = skill_dir / "regrades"
    newest = max(regrade_root.iterdir(), key=lambda path: path.name)
    benchmark = json.loads((newest / "benchmark.json").read_text(encoding="utf-8"))
    if benchmark.get("verdict") != "inconclusive" or benchmark.get("promote_prune_passed"):
        fail("%s regrade benchmark was not inconclusive\n%s" % (label, out))


def test_incomplete_runs():
    runners = Path(tempfile.mkdtemp(prefix="compare-crash."))
    try:
        write_skill(base_skill() + "\nCRASH_MARK\n")
        baseline = runners / "crash-baseline.sh"
        crash_runner(baseline, "baseline")
        status, out, stdout = run_cli(
            [
                "--skill",
                "setup-repo",
                "--baseline-ref",
                "HEAD",
                "--change",
                "rewrite",
                "--quick",
                "--runner-cmd",
                str(baseline),
            ]
        )
        skill_dir = skill_dir_from(stdout)
        assert_inconclusive(status, out, stdout, skill_dir, "baseline crash")
        if "baseline" not in stdout or "runner_exit 7" not in stdout:
            fail("baseline crash action line did not name the failed baseline runs\n%s" % out)
        regrade_inconclusive(skill_dir, "baseline crash")

        candidate = runners / "crash-candidate.sh"
        crash_runner(candidate, "CRASH_MARK")
        status, out, stdout = run_cli(
            [
                "--skill",
                "setup-repo",
                "--baseline-ref",
                "HEAD",
                "--change",
                "rewrite",
                "--quick",
                "--runner-cmd",
                str(candidate),
            ]
        )
        skill_dir = skill_dir_from(stdout)
        assert_inconclusive(status, out, stdout, skill_dir, "candidate crash")
        if "working-tree" not in stdout or "runner_exit 7" not in stdout:
            fail("candidate crash action line did not name the failed candidate runs\n%s" % out)
        regrade_inconclusive(skill_dir, "candidate crash")

        timeout = runners / "timeout-baseline.sh"
        timeout_runner(timeout)
        status, out, stdout = run_cli(
            [
                "--skill",
                "setup-repo",
                "--baseline-ref",
                "HEAD",
                "--change",
                "rewrite",
                "--quick",
                "--timeout",
                "1",
                "--runner-cmd",
                str(timeout),
            ]
        )
        skill_dir = skill_dir_from(stdout)
        assert_inconclusive(status, out, stdout, skill_dir, "timeout")
        if "timeout" not in stdout:
            fail("timeout action line did not name the timed out run\n%s" % out)
        regrade_inconclusive(skill_dir, "timeout")

        write_skill(base_skill() + "\nBROKEN_MARK\n")
        status, out, stdout = run_cli(
            [
                "--skill",
                "setup-repo",
                "--baseline-ref",
                "HEAD",
                "--change",
                "rewrite",
                "--runner-cmd",
                str(MOCK),
            ]
        )
        if "verdict: inconclusive" in stdout:
            fail("a finished wrong answer should stay a loss, not inconclusive\n%s" % out)
        if status == 0 or "rewrite vs HEAD: revert" not in stdout:
            fail("finished wrong answer should still reject\n%s" % out)

        default_crash = runners / "crash-without.sh"
        without_skill_crash_runner(default_crash)
        status, out, stdout = run_cli(
            [
                "--skill",
                "setup-repo",
                "--quick",
                "--runner-cmd",
                str(default_crash),
            ]
        )
        skill_dir = skill_dir_from(stdout)
        if status == 0:
            fail("default without-skill crash should exit nonzero\n%s" % out)
        if "verdict: INCONCLUSIVE" not in stdout:
            fail("default without-skill crash missing inconclusive verdict\n%s" % out)
        if "promote_prune_passed: true" in stdout:
            fail("default without-skill crash printed a passing promote verdict\n%s" % out)
        benchmark = json.loads((skill_dir / "benchmark.json").read_text(encoding="utf-8"))
        if benchmark.get("promote_prune_passed") or benchmark.get("verdict") != "INCONCLUSIVE":
            fail("default without-skill crash benchmark was not inconclusive\n%s" % out)
        status, out, stdout = run_cli(["--regrade", str(skill_dir)])
        if status == 0 or "ok: tier 2 evals passed" in stdout:
            fail("default without-skill crash regrade passed\n%s" % out)
        if "verdict: INCONCLUSIVE" not in stdout or "promote_prune_passed: true" in stdout:
            fail("default without-skill crash regrade was not inconclusive\n%s" % out)
        print("ok: incomplete runs are inconclusive")
    finally:
        write_skill(base_skill())
        shutil.rmtree(runners, ignore_errors=True)


def test_single_arm():
    expect_error(
        ["--skill", "setup-repo", "--arm", "with_skill", "--baseline-ref", "HEAD", "--change", "rewrite", "--dry-run"],
        "--arm",
    )
    expect_error(
        ["--skill", "setup-repo", "--arm", "both", "--dry-run"],
        "--arm",
    )
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--arm",
            "with_skill",
            "--dry-run",
        ]
    )
    if status != 0:
        fail("single-arm dry-run failed\n%s" % out)
    if "arm: with_skill" not in stdout:
        fail("single-arm dry-run missing with_skill\n%s" % out)
    if "arm: without_skill" in stdout:
        fail("single-arm dry-run still planned without_skill\n%s" % out)

    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--arm",
            "with_skill",
            "--runner-cmd",
            str(AB_MOCK),
        ]
    )
    if "partial: true" not in stdout:
        fail("single-arm live run was not labeled partial\n%s" % out)
    if "promote_prune_passed: true" in stdout:
        fail("single-arm live run produced a passing promote verdict\n%s" % out)
    if "ok: tier 2 evals passed" in stdout:
        fail("single-arm live run printed the success line\n%s" % out)
    if status == 0:
        fail("single-arm live run should not exit 0\n%s" % out)
    skill_dir = skill_dir_from(stdout)
    grading = json.loads((skill_dir / "grading.json").read_text(encoding="utf-8"))
    arms = {row["arm"] for row in grading["cases"]}
    if arms != {"with_skill"}:
        fail("single-arm live run wrote extra arms: %s\n%s" % (sorted(arms), out))
    benchmark = json.loads((skill_dir / "benchmark.json").read_text(encoding="utf-8"))
    if not benchmark.get("partial"):
        fail("single-arm live benchmark was not partial\n%s" % out)
    if benchmark.get("promote_prune_passed"):
        fail("single-arm live benchmark marked promote_prune_passed\n%s" % out)
    if "delta: n/a" not in stdout or "holdout_delta: n/a" not in stdout:
        fail("single-arm live run printed a numeric delta\n%s" % out)
    if benchmark.get("delta") is not None:
        fail("single-arm live benchmark saved a numeric delta\n%s" % out)
    holdout = (benchmark.get("splits") or {}).get("holdout") or {}
    if holdout.get("delta") is not None:
        fail("single-arm live benchmark saved a numeric holdout delta\n%s" % out)
    before_grading = (skill_dir / "grading.json").read_text(encoding="utf-8")
    before_benchmark = (skill_dir / "benchmark.json").read_text(encoding="utf-8")
    status, out, stdout = run_cli(["--regrade", str(skill_dir)])
    if "partial: true" not in stdout:
        fail("single-arm regrade was not marked partial\n%s" % out)
    if "promote_prune_passed: true" in stdout:
        fail("single-arm regrade produced a passing promote verdict\n%s" % out)
    if "ok: tier 2 evals passed" in stdout:
        fail("single-arm regrade printed the success line\n%s" % out)
    if status == 0:
        fail("single-arm regrade should not exit 0\n%s" % out)
    if (skill_dir / "grading.json").read_text(encoding="utf-8") != before_grading:
        fail("single-arm regrade overwrote original grading.json")
    if (skill_dir / "benchmark.json").read_text(encoding="utf-8") != before_benchmark:
        fail("single-arm regrade overwrote original benchmark.json")
    if "delta: n/a" not in stdout or "holdout_delta: n/a" not in stdout:
        fail("single-arm regrade printed a numeric delta\n%s" % out)
    regrade_dirs = sorted((skill_dir / "regrades").glob("*"))
    if not regrade_dirs:
        fail("single-arm regrade wrote no results\n%s" % out)
    regrade_benchmark = json.loads(
        (regrade_dirs[-1] / "benchmark.json").read_text(encoding="utf-8")
    )
    if regrade_benchmark.get("delta") is not None:
        fail("single-arm regrade saved a numeric delta\n%s" % out)
    regrade_holdout = (regrade_benchmark.get("splits") or {}).get("holdout") or {}
    if regrade_holdout.get("delta") is not None:
        fail("single-arm regrade saved a numeric holdout delta\n%s" % out)

    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--runner-cmd",
            str(AB_MOCK),
        ]
    )
    skill_dir = skill_dir_from(stdout)
    status, out, stdout = run_cli(["--regrade", str(skill_dir), "--arm", "without_skill"])
    if "partial: true" not in stdout:
        fail("filtered single-arm regrade was not marked partial\n%s" % out)
    if "promote_prune_passed: true" in stdout:
        fail("filtered single-arm regrade produced a passing promote verdict\n%s" % out)
    if status == 0:
        fail("filtered single-arm regrade should not exit 0\n%s" % out)
    if "delta: n/a" not in stdout or "holdout_delta: n/a" not in stdout:
        fail("filtered single-arm regrade printed a numeric delta\n%s" % out)
    print("ok: single-arm run stays partial")


def test_default_regrade():
    status, out, stdout = run_cli(
        [
            "--skill",
            "setup-repo",
            "--runner-cmd",
            str(AB_MOCK),
        ]
    )
    skill_dir = skill_dir_from(stdout)
    if not (skill_dir / "grading.json").is_file():
        fail("default run missing grading.json\n%s" % out)
    before = (skill_dir / "grading.json").read_text(encoding="utf-8")
    status, out, stdout = run_cli(["--regrade", str(skill_dir)])
    if "regrade: true" not in stdout:
        fail("default regrade did not run\n%s" % out)
    if (skill_dir / "grading.json").read_text(encoding="utf-8") != before:
        fail("default regrade overwrote original grading.json")
    print("ok: default regrade")


def main():
    source_skill = SOURCE / "skills" / "personal" / "setup-repo" / "SKILL.md"
    source_hash = sha256_file(source_skill)
    source_status = subprocess.check_output(
        ["git", "-C", str(SOURCE), "status", "--porcelain"], text=True
    )
    bind_clone()
    try:
        if not MOCK.is_file() or not os.access(MOCK, os.X_OK):
            fail("missing executable mock-compare.sh")
        write_skill(base_skill())
        test_errors()
        test_fenced_headings()
        test_dry_run_and_checkout()
        kept, rejected = test_rewrites()
        print("ok: kept rewrite")
        print("ok: rejected rewrite")
        harmful, safe, nodiff = test_removals()
        print("ok: harmful removal")
        print("ok: safe removal")
        print("ok: helpful removal")
        print("ok: no-difference comparison")
        test_rewrite_no_difference()
        test_partial_and_max_runs()
        test_judge_blinding()
        test_regrade()
        test_incomplete_runs()
        test_default_regrade()
        test_single_arm()
        examples = SOURCE / ".scratch" / "compare-examples"
        examples.mkdir(parents=True, exist_ok=True)
        (examples / "kept-rewrite.txt").write_text(kept, encoding="utf-8")
        (examples / "rejected-rewrite.txt").write_text(rejected, encoding="utf-8")
        (examples / "harmful-removal.txt").write_text(harmful, encoding="utf-8")
        (examples / "safe-removal.txt").write_text(safe, encoding="utf-8")
        (examples / "no-difference.txt").write_text(nodiff, encoding="utf-8")
        print("ok: version comparison tests")
    finally:
        if CLONE_TMP is not None:
            shutil.rmtree(CLONE_TMP, ignore_errors=True)
    if sha256_file(source_skill) != source_hash:
        fail("tests changed the real checkout skill")
    after_status = subprocess.check_output(
        ["git", "-C", str(SOURCE), "status", "--porcelain"], text=True
    )
    if after_status != source_status:
        fail("tests changed the real checkout\n%s" % after_status)
    return 0


if __name__ == "__main__":
    sys.exit(main())
