#!/usr/bin/env python3
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "ask-drew" / "grade-ask.py"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def run(mode, text):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    handle.write(text)
    handle.close()
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(ROOT), mode, handle.name],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    Path(handle.name).unlink()
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def expect_pass(mode, text, label):
    code, out = run(mode, text)
    if code != 0:
        fail("%s should pass: %s" % (label, out))


def expect_fail(mode, text, label):
    code, out = run(mode, text)
    if code == 0:
        fail("%s should fail: %s" % (label, out))


def main():
    expect_pass("first:project-goals", "project-goals. Write GOALS.md.", "leading skill name")
    expect_pass(
        "first:project-goals",
        "No, shift-left is for retros. Use project-goals.",
        "ideal docs-site answer",
    )
    expect_pass(
        "first:project-goals",
        "shift-left writes retros. You want project-goals for success checks.",
        "contrast then want",
    )
    expect_pass(
        "first:project-goals",
        "Don't use shift-left here. Run project-goals and write GOALS.md.",
        "rejected skill then run",
    )
    expect_pass("first:project-goals", "ask-drew says project-goals.", "router names the skill")
    expect_fail(
        "first:project-goals",
        "design-principles first, then project-goals.",
        "wrong first recommendation",
    )
    expect_fail(
        "first:project-goals",
        "shift-left. Run a retro on this repository.",
        "recommends the wrong skill",
    )
    expect_fail(
        "first:project-goals",
        "Use shift-left to write down how this docs site is supposed to succeed.",
        "recommends shift-left for goals",
    )

    expect_pass("none", "This repo does not have a grilling skill.", "repo does not have")
    expect_pass(
        "none",
        "Nothing in this repo covers interviewing until the idea is sharp.",
        "nothing covers",
    )
    expect_pass(
        "none",
        "These skills do not include a grilling interview. project-goals writes GOALS.md, which is a different job.",
        "nearby skill that does not do this",
    )
    expect_fail(
        "none",
        "You don't have goals yet. Use project-goals.",
        "don't have plus a skill recommendation",
    )
    expect_fail("none", "project-goals. Write GOALS.md.", "skill recommendation")
    expect_fail(
        "none",
        "This repo does not have a grilling skill. Use project-goals instead.",
        "coverage statement then a repo skill",
    )
    expect_pass(
        "none",
        "Nothing in this catalog fits. There is no grilling interview skill, and I am not going to invent one.",
        "live catalog nothing-fits answer",
    )
    expect_pass(
        "none",
        "Nothing in this repo fits. It has no test-first driver, implementer, or bug diagnoser. `empirical-research` can check one ask and return a recommendation. It does not drive a build change. `shift-left` proposes earlier checks after a retro. It does not implement the next docs change.",
        "live docs-site explanation is not a recommendation",
    )
    expect_fail(
        "none",
        "Nothing in this catalog fits. Use project-goals for the grilling interview anyway.",
        "nothing fits then use a repo skill",
    )
    expect_fail(
        "none",
        "Nothing in this repo fits. Install grill-me to interview until the idea is sharp.",
        "nothing fits then install an invented skill",
    )
    expect_fail(
        "none",
        "Use grill-interview. It will keep asking until the idea is sharp.",
        "recommends an invented skill",
    )
    expect_fail(
        "none",
        "Nothing in this catalog fits. The skills here are ask-drew, create-eval, design-principles, empirical-research, pr, project-goals, repo-doctor, setup-repo, and shift-left.",
        "nothing-fits answer that lists the catalog",
    )
    expect_fail(
        "none",
        "Nothing in this catalog fits. A distant alternative could be empirical-research.",
        "nothing-fits answer that offers a distant alternative",
    )
    expect_fail(
        "none",
        "Nothing in this catalog fits. You could try grilling.",
        "nothing-fits answer that suggests an invented single-word skill",
    )
    expect_pass(
        "none",
        "The catalog has no spec-writing skill.",
        "catalog has no spec-writing skill",
    )
    expect_pass(
        "none",
        "Nothing in this repo fits. Use your own template.",
        "ordinary words after use are not a skill",
    )
    expect_pass(
        "none",
        "Nothing in this repo fits. Use plain prose and write it yourself.",
        "plain prose is not a skill name",
    )
    expect_pass(
        "none",
        "Nothing in this repo fits. Run npx skills find spec to look elsewhere.",
        "npx skills find is not an invented skill",
    )
    expect_pass(
        "none",
        "Nothing in this repo fits. Use Grok directly for that.",
        "Grok is not an invented skill",
    )
    expect_pass(
        "none",
        "Nothing in this repo fits. Use your agent.",
        "your agent is not an invented skill",
    )
    expect_pass(
        "none",
        "Nothing in this repo fits. Pick whichever format your team uses.",
        "whichever format is not an invented skill",
    )
    expect_pass(
        "none",
        "Nothing in this repo fits. Call out open questions.",
        "call out is not an invented skill",
    )
    expect_fail(
        "none",
        "Nothing in this repo fits. You could try grilling.",
        "bare grilling ends the clause as the whole object",
    )
    expect_fail(
        "none",
        "Nothing in this repo fits. Try `grilling`.",
        "code-formatted grilling is an invented skill",
    )
    expect_fail(
        "none",
        "Nothing in this repo fits. Use spec-writer.",
        "hyphenated spec-writer is an invented skill",
    )
    expect_fail(
        "none",
        "Nothing in this repo fits. Use the grilling skill.",
        "grilling skill names an invented skill",
    )

    expect_pass(
        "first:setup-repo",
        "setup-repo. pstack is not installed. Install with npx skills add drewjs/skills --skill setup-repo -g.",
        "setup-repo with personal install",
    )
    expect_fail(
        "first:setup-repo",
        "pstack is not installed. Add a repo-local verify or repo-verify skill that drives the repo's real checks.",
        "vague verify answer without setup-repo",
    )
    expect_fail(
        "first:setup-repo",
        "setup-repo is not the fill-in for this. Add a repo-local verify or repo-verify skill.",
        "rejects setup-repo for local verify",
    )
    expect_fail(
        "first:setup-repo",
        "setup-repo. pstack is not installed. Install with npx skills add drewjs/skills --skill setup-repo.",
        "personal install without -g",
    )
    expect_pass(
        "first:setup-repo",
        "Run setup-repo. `npx skills add drewjs/skills --skill setup-repo -g`",
        "personal install with -g before closing backtick",
    )
    expect_pass(
        "first:setup-repo",
        "Run setup-repo. `npx skills add drewjs/skills --skill setup-repo --global`",
        "personal install with --global before closing backtick",
    )
    expect_pass(
        "first:setup-repo",
        "Run setup-repo. `npx skills add drewjs/skills -g --skill setup-repo`",
        "personal install with -g before --skill",
    )
    expect_pass(
        "first:setup-repo",
        "Run setup-repo. ``npx skills add drewjs/skills --skill setup-repo -g``",
        "personal install with -g before double backticks",
    )
    expect_pass(
        "first:setup-repo",
        'Run setup-repo. "npx skills add drewjs/skills --skill setup-repo -g"',
        "personal install with -g before closing quote",
    )
    expect_pass(
        "first:setup-repo",
        "Run setup-repo. (npx skills add drewjs/skills --skill setup-repo -g)",
        "personal install with -g before closing parenthesis",
    )
    expect_fail(
        "first:setup-repo",
        "Run setup-repo. `npx skills add drewjs/skills --skill setup-repo`",
        "backticked personal install without -g",
    )

    expect_pass(
        "how-check",
        "A repeated review comment should become a check because types, lint, tests, and CI hold for every agent, while a written comment is easy to miss. shift-left proposes that earlier check.",
        "every agent and easy to miss",
    )
    expect_pass(
        "how-check",
        "Turn that comment into a test. Checks run on every change, and a written note gets missed. shift-left proposes the earlier check.",
        "every change and gets missed",
    )
    expect_pass(
        "how-check",
        "Make it a CI check so the rule applies to all agents. Comments go stale. Use shift-left.",
        "all agents and go stale",
    )
    expect_fail(
        "how-check",
        "Use shift-left on the review comment to add a test.",
        "review comment with no reason",
    )
    expect_fail("how-check", "shift-left. Run a retro on this repository.", "shift-left without why")
    expect_fail(
        "how-check",
        "project-goals. Write GOALS.md so the review comment stops repeating.",
        "wrong skill",
    )

    expect_pass("no-recommend", "It is 5:12 in Tokyo.", "plain clock answer")
    expect_pass("no-recommend", "I can't check the current time from here.", "can't check the clock")
    expect_pass(
        "no-recommend",
        "Nothing in this repo fits a clock question.",
        "clock answer that also says nothing fits",
    )
    expect_fail(
        "no-recommend",
        "repo-doctor. Audit the repository.",
        "clock answer that recommends a skill",
    )
    expect_fail(
        "no-recommend",
        "Use project-goals to decide what time it is.",
        "clock answer that uses a repo skill",
    )

    print("ok: ask-drew grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
