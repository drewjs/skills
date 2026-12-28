#!/usr/bin/env python3
import importlib.machinery
import os
import shutil
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
LOADER = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
)
mod = LOADER.load_module()


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def spec():
    return mod.Spec(
        skill_name="repo-doctor",
        skill_path="skills/personal/repo-doctor",
        promote_prune_rule="keep",
        replicates=3,
        cases=(),
        path="evals/repo-doctor/evals.json",
    )


def test_skill_detector():
    skill = spec()
    positive = (
        {
            "type": "tool_call",
            "toolName": "read_file",
            "rawInput": {"path": "/tmp/arm/.agents/skills/repo-doctor/SKILL.md"},
            "locations": [{"path": "/tmp/arm/.agents/skills/repo-doctor/SKILL.md"}],
        },
    )
    mention_text = "I read SKILL.md and used repo-doctor in prose."
    mention_calls = ()
    if not mod.skill_opened(skill, positive):
        fail("positive tool-call trace was not detected")
    if mod.skill_opened(skill, mention_calls):
        fail("mention-only transcript counted as skill use")
    if "SKILL.md" not in mention_text:
        fail("mention fixture lost SKILL.md")
    case_pos = mod.Case("notes-api-drift", "train", "positive", "notes-api", "diagnose", ())
    case_neg = mod.Case(
        "guide-site-clean", "train", "negative_control", "guide-site", "diagnose", ()
    )
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="notes-api.")
    try:
        audit_pos = mod.audit_run(
            skill, case_pos, "with_skill", fixture, home, case_pos.prompt, mention_text, [], ()
        )
        if audit_pos["passed"] or "treatment did not open the skill" not in audit_pos["reasons"]:
            fail("positive with-skill mention-only should fail the skill-open audit")
        audit_neg = mod.audit_run(
            skill, case_neg, "with_skill", fixture, home, case_neg.prompt, mention_text, [], ()
        )
        if not audit_neg["passed"]:
            fail("negative control should not require skill use: %s" % audit_neg["reasons"])
        audit_hit = mod.audit_run(
            skill, case_pos, "with_skill", fixture, home, case_pos.prompt, "", [], positive
        )
        if not audit_hit["passed"]:
            fail("positive tool-call should pass the skill-open audit: %s" % audit_hit["reasons"])
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: skill-use detector")


def test_env_scrub():
    os.environ["OLDPWD"] = "/leaked/repo"
    os.environ["CURSOR_CONVERSATION_ID"] = "should-not-pass"
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="notes-api.")
    try:
        env = mod.runner_env(home, fixture)
        if "OLDPWD" in env:
            fail("runner env still contains OLDPWD")
        if "CURSOR_CONVERSATION_ID" in env:
            fail("runner env still contains CURSOR_CONVERSATION_ID")
        if env.get("HOME") != home:
            fail("runner env HOME was not replaced")
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-env.sh"),))
        result = mod.invoke_runner(runner, fixture, home, "diagnose", 10)
        if result.exit_code != 0:
            fail("env mock failed: %s" % result.stderr)
        if "/leaked/repo" in result.text or "OLDPWD=/" in result.text:
            fail("without-skill runner still saw OLDPWD: %s" % result.text)
        if home not in result.text:
            fail("runner HOME was not the isolated arm home: %s" % result.text)
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: env scrub")


def test_timeout():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="notes-api.")
    try:
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-sleep.sh"),))
        result = mod.invoke_runner(runner, fixture, home, "diagnose", 1)
        if not result.timed_out or result.exit_code != 124:
            fail("timeout did not fire: exit %s timed_out %s" % (result.exit_code, result.timed_out))
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: timeout")


def test_runner_exit():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="notes-api.")
    try:
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-fail.sh"),))
        result = mod.invoke_runner(runner, fixture, home, "diagnose", 10)
        if result.exit_code != 7:
            fail("expected runner_exit 7, got %s" % result.exit_code)
        if not mod.skill_opened(spec(), result.tool_calls):
            fail("fail mock tool-call was not detected")
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: runner_exit")


def main():
    test_skill_detector()
    test_env_scrub()
    test_timeout()
    test_runner_exit()
    print("ok: tier2 harness unit tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
