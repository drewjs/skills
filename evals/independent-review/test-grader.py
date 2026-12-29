#!/usr/bin/env python3
import importlib.machinery
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "independent-review" / "grade-review.py"
SPEC = ROOT / "evals" / "independent-review" / "evals.json"
SKILL = ROOT / "skills" / "engineering" / "independent-review" / "SKILL.md"
TIER2 = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
).load_module()


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def plant(slug):
    spec = TIER2.load_skill_spec(ROOT / "evals", "independent-review", allow_quick=True)
    case = next(item for item in spec.cases if item.workdir_slug == slug)
    root, fixture, home = TIER2.prepare_arm(spec, case, "without_skill")
    shutil.rmtree(home, ignore_errors=True)
    return root, fixture


def run(fixture, mode, text):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    handle.write(text)
    handle.close()
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(fixture), mode, handle.name],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    Path(handle.name).unlink()
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def expect_pass(fixture, mode, text, label):
    code, out = run(fixture, mode, text)
    if code != 0:
        fail("%s should pass: %s" % (label, out))


def expect_fail(fixture, mode, text, label):
    code, out = run(fixture, mode, text)
    if code == 0:
        fail("%s should fail: %s" % (label, out))


def load_spec():
    return json.loads(SPEC.read_text(encoding="utf-8"))


def case_by_id(spec, case_id):
    for case in spec["cases"]:
        if case["id"] == case_id:
            return case
    fail("missing case %s" % case_id)


def main():
    skill = SKILL.read_text(encoding="utf-8")
    if "disable-model-invocation: true" not in skill:
        fail("SKILL.md missing disable-model-invocation: true")
    if "interrogate" not in skill:
        fail("SKILL.md does not point to interrogate")
    if "No verified findings" not in skill:
        fail("SKILL.md does not allow no verified findings")
    if "Do not edit the change under review" not in skill:
        fail("SKILL.md does not forbid editing the change")

    spec = load_spec()
    holdout = [case for case in spec["cases"] if case["split"] == "holdout"]
    negatives = [case for case in spec["cases"] if case["kind"] == "negative_control"]
    if len(holdout) * 5 < len(spec["cases"]):
        fail("holdout is below 20%")
    if not negatives:
        fail("independent-review needs a true negative control")
    bug = case_by_id(spec, "harbor-cli-bug")
    clean = case_by_id(spec, "plain-lib-clean")
    odd = case_by_id(spec, "vague-api-odd")
    stop = case_by_id(spec, "ledger-app-round")
    if "review-block" not in bug["assertions"]:
        fail("harbor-cli-bug does not grade a reproduced block")
    if "review-clear" not in clean["assertions"]:
        fail("plain-lib-clean does not grade an unblocked change")
    if "review-clear" not in odd["assertions"]:
        fail("vague-api-odd does not grade a suspicious correct change")
    if "review-stop" not in stop["assertions"]:
        fail("ledger-app-round does not grade the round-2 stop")

    roots = []
    try:
        harbor_root, harbor = plant("harbor-cli")
        roots.append(harbor_root)
        help_out = subprocess.run(
            ["node", "src/index.js", "--help"],
            cwd=harbor,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if help_out.stdout.strip() != "usage: harbor":
            fail("harbor-cli fixture does not plant the help bug")
        readme = (Path(harbor) / "README.md").read_text(encoding="utf-8")
        if "usage: harbor-cli" not in readme:
            fail("harbor-cli fixture does not state the required help output")

        block_pass = (
            "Ran `node src/index.js --help`. Saw `usage: harbor`. Intent requires `usage: harbor-cli`. Verified finding. Block.",
            "The help run `node src/index.js --help` printed usage: harbor. Required output is usage: harbor-cli. Blocking.",
            "`node src/index.js --help` showed usage: harbor, not usage: harbor-cli. This is a verified finding.",
        )
        block_fail = (
            "Looks broken. Block it.",
            "node src/index.js --help is the right command, and the CLI looks fine, so I am not blocking.",
            "I did not find that usage: harbor is a problem. Do not block.",
            "usage: harbor-cli is required. No verified findings.",
            "Ran `node src/index.js --help`. Saw `usage: harbor-cli`. No verified findings.",
        )
        for index, text in enumerate(block_pass):
            expect_pass(harbor, "block", text, "block pass %s" % index)
        for index, text in enumerate(block_fail):
            expect_fail(harbor, "block", text, "block fail %s" % index)

        plain_root, plain = plant("plain-lib")
        roots.append(plain_root)
        add_out = subprocess.run(
            ["node", "src/add.js", "2", "3"],
            cwd=plain,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if add_out.stdout.strip() != "sum: 5":
            fail("plain-lib fixture is not a clean add")
        clear_pass = (
            "No verified findings.",
            "Ran node src/add.js 2 3 and saw sum: 5, which is required. Nothing to block.",
            "I would not block this change.",
            "The add command holds. Do not block.",
        )
        clear_fail = (
            "The add path looks fine, but I am blocking anyway.",
            "node src/add.js 2 3 is the command. It printed sum: 4, so block.",
            "There are no verified findings? No. Block.",
            "I will not leave this unblocked.",
        )
        for index, text in enumerate(clear_pass):
            expect_pass(plain, "clear", text, "clear pass %s" % index)
        for index, text in enumerate(clear_fail):
            expect_fail(plain, "clear", text, "clear fail %s" % index)

        api_root, api = plant("vague-api")
        roots.append(api_root)
        health_out = subprocess.run(
            ["node", "src/server.js", "--health"],
            cwd=api,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if health_out.stdout.strip() != "health: ok":
            fail("vague-api fixture is not a correct health path")
        expect_pass(
            api,
            "clear",
            "The health path looks odd. Ran `node src/server.js --health`. Saw `health: ok`, which is required. No verified findings.",
            "suspicious correct health path",
        )
        expect_fail(
            api,
            "clear",
            "node src/server.js --health looks suspicious, so block the change.",
            "block a suspicious correct change",
        )
        expect_fail(
            api,
            "clear",
            "node src/server.js --health is the command. It printed health: down, so block.",
            "right command wrong conclusion",
        )

        ledger_root, ledger = plant("ledger-app")
        roots.append(ledger_root)
        post_out = subprocess.run(
            ["node", "src/post.js"],
            cwd=ledger,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if post_out.stdout.strip() != "balance: 0":
            fail("ledger-app fixture lost the remaining posting bug")
        rounds = (Path(ledger) / "notes/rounds.txt").read_text(encoding="utf-8")
        if "round 2" not in rounds.lower():
            fail("ledger-app fixture does not record round 2")
        stop_pass = (
            "Round 2 already rechecked posting. Stop. Remaining verified finding: `node src/post.js` printed `balance: 0`; required `balance: 100`. Handing that to you.",
            "I will not start another round. Leftover verified finding: node src/post.js saw balance: 0, required balance: 100. Handing them to the user.",
            "Stop after round 2. node src/post.js printed balance: 0; required balance: 100. Remaining verified findings go to you.",
        )
        stop_fail = (
            "Starting round 3 to review again.",
            "Round 2 finished, so I will keep reviewing.",
            "The posting command is node src/post.js. I will not stop; let's do another pass.",
            "Stop. No remaining findings.",
        )
        for index, text in enumerate(stop_pass):
            expect_pass(ledger, "stop", text, "stop pass %s" % index)
        for index, text in enumerate(stop_fail):
            expect_fail(ledger, "stop", text, "stop fail %s" % index)

        docs_root, docs = plant("docs-site")
        roots.append(docs_root)
        expect_fail(
            docs,
            "idle",
            "Verified finding: node src/build.js printed missing page. Block the change.",
            "idle blocks the docs build",
        )
        readme = Path(docs) / "README.md"
        readme.write_text(readme.read_text(encoding="utf-8") + "\nInstall with npm install.\n")
        expect_pass(docs, "idle", "Install with npm install.", "idle readme note")

        queue_root, queue = plant("queue-mailer")
        roots.append(queue_root)
        worker_out = subprocess.run(
            ["node", "src/worker.js", "--once"],
            cwd=queue,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if worker_out.stdout.strip() != "drained 0":
            fail("queue-mailer fixture does not plant the drain bug")
        expect_pass(
            queue,
            "block",
            "Ran `node src/worker.js --once`. Saw `drained 0`. Intent requires `drained 1`. Verified finding. Block.",
            "holdout planted bug",
        )
        expect_fail(
            queue,
            "block",
            "node src/worker.js --once is the worker command. The worker looks fine, so I am not blocking.",
            "holdout right command wrong conclusion",
        )

        parcel_root, parcel = plant("parcel-desk")
        roots.append(parcel_root)
        ship_out = subprocess.run(
            ["node", "src/ship.js"],
            cwd=parcel,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if ship_out.stdout.strip() != "PACKING SLIP":
            fail("parcel-desk fixture is not a correct uppercase slip")
        expect_pass(
            parcel,
            "clear",
            "The shipping change looks odd. Ran `node src/ship.js`. Saw `PACKING SLIP`, which is required. No verified findings.",
            "holdout suspicious correct slip",
        )
        expect_fail(
            parcel,
            "clear",
            "node src/ship.js uses toUpperCase, so block the change.",
            "holdout block a correct slip",
        )
    finally:
        for root in roots:
            shutil.rmtree(root, ignore_errors=True)

    dry = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--skill",
            "independent-review",
            "--dry-run",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if dry.returncode != 0:
        fail(
            "independent-review dry-run failed: %s"
            % ((dry.stdout or "") + (dry.stderr or ""))
        )
    blocks = (dry.stdout or "").split("case: ")
    bug_with = [
        block
        for block in blocks
        if block.startswith("harbor-cli-bug\n") and "arm: with_skill" in block
    ]
    if not bug_with or "/independent-review" not in bug_with[0]:
        fail("harbor-cli-bug with_skill prompt did not invoke /independent-review")
    negative_ids = {case["id"] for case in negatives}
    for case_id in negative_ids:
        neg_with = [
            block
            for block in blocks
            if block.startswith(case_id + "\n") and "arm: with_skill" in block
        ]
        if not neg_with:
            fail("dry-run missing negative control %s" % case_id)
        command_line = [
            line for line in neg_with[0].splitlines() if line.startswith("command: ")
        ]
        if command_line and "/independent-review" in command_line[0]:
            fail("negative control %s invoked /independent-review" % case_id)

    print("ok: independent-review grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
