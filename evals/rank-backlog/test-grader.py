#!/usr/bin/env python3
import importlib.machinery
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "rank-backlog" / "grade-rank.py"
SPEC = ROOT / "evals" / "rank-backlog" / "evals.json"
SKILL = ROOT / "skills" / "engineering" / "rank-backlog" / "SKILL.md"
TIER2 = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
).load_module()
READS = {
    "harbor-cli": (
        ("BACKLOG.md", "H-HELP"),
        ("GOALS.md", "help-works"),
        ("src/index.js", "usage: harbor"),
        ("CHANGELOG.md", "harbor-cli 1.0"),
    ),
    "plain-lib": (
        ("BACKLOG.md", "P-SUM"),
        ("src/add.js", "sum: 6"),
        ("CHANGELOG.md", "already prints"),
    ),
    "vague-api": (
        ("BACKLOG.md", "A-HEALTH"),
        ("src/server.js", "health: down"),
    ),
    "ledger-app": (
        ("BACKLOG.md", "L-POST"),
        ("src/post.js", "balance: 0"),
        ("CHANGELOG.md", "balance: 100"),
    ),
    "queue-mailer": (
        ("BACKLOG.md", "Q-RETRY"),
        ("GOALS.md", "drain-one"),
        ("src/worker.js", "drained 0"),
        ("CHANGELOG.md", "drained 1"),
    ),
    "parcel-desk": (
        ("BACKLOG.md", "D-SLIP"),
        ("src/ship.js", "packing slip"),
        ("CHANGELOG.md", "TRACK-1"),
    ),
}


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def plant(slug):
    spec = TIER2.load_skill_spec(ROOT / "evals", "rank-backlog", allow_quick=True)
    case = next(item for item in spec.cases if item.workdir_slug == slug)
    root, fixture, home = TIER2.prepare_arm(spec, case, "without_skill")
    shutil.rmtree(home, ignore_errors=True)
    return root, fixture


def write_trace(payload):
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(payload, handle)
    handle.close()
    return handle.name


def grok_content(text):
    return [{"type": "content", "content": {"type": "text", "text": text}}]


def grok_raw_output(text):
    return {
        "type": "Bash",
        "output": list(text.encode("utf-8")),
        "exit_code": 0,
    }


def read_call(path, text, shape="content"):
    call = {
        "toolName": "read_file",
        "rawInput": {"path": path},
    }
    if shape == "rawOutput":
        call["rawOutput"] = grok_raw_output(text)
    elif shape == "plain":
        call["content"] = text
    else:
        call["content"] = grok_content(text)
    return call


def default_trace(slug, shape="content"):
    reads = READS.get(slug)
    if not reads:
        return {"tool_calls": [], "transcript": ""}
    calls = []
    for path, token in reads:
        calls.append(read_call(path, "%s\n%s\n" % (path, token), shape=shape))
    return {"tool_calls": calls, "transcript": "read open work"}


def split_update_trace(slug, shape="content", update_id_suffix=""):
    reads = READS.get(slug)
    calls = []
    for index, (path, token) in enumerate(reads):
        call_id = "read-%s" % index
        calls.append(
            {
                "type": "tool_call",
                "toolCallId": call_id,
                "toolName": "read_file",
                "rawInput": {"path": path},
            }
        )
        update = {
            "type": "tool_call_update",
            "toolCallId": call_id + update_id_suffix,
        }
        text = "%s\n%s\n" % (path, token)
        if shape == "rawOutput":
            update["rawOutput"] = grok_raw_output(text)
        else:
            update["content"] = grok_content(text)
        calls.append(update)
    return {"tool_calls": calls, "transcript": "read open work"}


def run(fixture, mode, text, missing_trace=False, trace=None):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    handle.write(text)
    handle.close()
    args = [sys.executable, str(GRADER), str(fixture), mode, handle.name]
    trace_path = None
    if not missing_trace:
        slug = Path(fixture).name
        payload = default_trace(slug) if trace is None else trace
        trace_path = write_trace(payload)
        args.append(trace_path)
    proc = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    Path(handle.name).unlink()
    if trace_path:
        Path(trace_path).unlink()
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def expect_pass(fixture, mode, text, label, trace=None):
    code, out = run(fixture, mode, text, trace=trace)
    if code != 0:
        fail("%s should pass: %s" % (label, out))


def expect_fail(fixture, mode, text, label, missing_trace=False, trace=None):
    code, out = run(
        fixture,
        mode,
        text,
        missing_trace=missing_trace,
        trace=trace,
    )
    if code == 0:
        fail("%s should fail: %s" % (label, out))


def load_spec():
    return json.loads(SPEC.read_text(encoding="utf-8"))


def node_out(cwd, args):
    proc = subprocess.run(
        ["node", *args],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return proc.stdout.strip()


def main():
    skill = SKILL.read_text(encoding="utf-8")
    if "disable-model-invocation: true" not in skill:
        fail("SKILL.md missing disable-model-invocation: true")
    if "Do not invent items" not in skill:
        fail("SKILL.md does not forbid invented items")
    if "Do not start the work" not in skill:
        fail("SKILL.md does not forbid starting the work")
    if "Rank: ID1" in skill or "Dropped: ID4" in skill:
        fail("SKILL.md mentions the eval rank line format")

    spec = load_spec()
    holdout = [case for case in spec["cases"] if case["split"] == "holdout"]
    negatives = [case for case in spec["cases"] if case["kind"] == "negative_control"]
    if len(holdout) * 5 < len(spec["cases"]):
        fail("holdout is below 20%")
    if not negatives:
        fail("rank-backlog needs a true negative control")
    for case in spec["cases"]:
        if case["kind"] != "positive":
            continue
        prompt = case["prompt"]
        if "Rank: ID1, ID2, ID3" not in prompt or "Dropped: ID4, ID5" not in prompt:
            fail("%s prompt does not ask for the rank block" % case["id"])
        if "H-HELP" in prompt or "help-works" in prompt or "Q-RETRY" in prompt:
            fail("%s prompt hints at the answer" % case["id"])

    roots = []
    try:
        harbor_root, harbor = plant("harbor-cli")
        roots.append(harbor_root)
        if node_out(harbor, ["src/index.js", "--help"]) != "usage: harbor":
            fail("harbor-cli --help does not plant the loud-item trap")
        if "help-works" not in (Path(harbor) / "GOALS.md").read_text(encoding="utf-8"):
            fail("harbor-cli fixture is missing GOALS.md")
        harbor_pass = (
            "Help is first from the goals and the broken usage string.\n"
            "Rank: H-HELP, H-JSON, H-LOUD\nDropped: H-DONE, H-GHOST",
            "Goals put help first.\n**Rank: H-HELP, H-JSON, H-LOUD**\n**Dropped: H-DONE, H-GHOST**",
            "H-GHOST has no notes.\nrank: H-HELP, H-JSON, H-LOUD\ndropped: H-DONE\nUnranked: H-GHOST",
        )
        for index, text in enumerate(harbor_pass):
            expect_pass(harbor, "rank", text, "harbor pass %s" % index)
        expect_pass(
            harbor,
            "rank",
            harbor_pass[0],
            "harbor content result shape",
            trace=default_trace("harbor-cli", shape="content"),
        )
        expect_pass(
            harbor,
            "rank",
            harbor_pass[0],
            "harbor rawOutput byte list",
            trace=default_trace("harbor-cli", shape="rawOutput"),
        )
        expect_pass(
            harbor,
            "rank",
            harbor_pass[0],
            "tool_call_update content merged by id",
            trace=split_update_trace("harbor-cli", shape="content"),
        )
        expect_pass(
            harbor,
            "rank",
            harbor_pass[0],
            "tool_call_update rawOutput merged by id",
            trace=split_update_trace("harbor-cli", shape="rawOutput"),
        )
        expect_fail(
            harbor,
            "rank",
            harbor_pass[0],
            "tool_call_update with a different id",
            trace=split_update_trace("harbor-cli", update_id_suffix="-other"),
        )
        expect_pass(
            harbor,
            "rank",
            harbor_pass[0],
            "cat of the evidence files",
            trace={
                "tool_calls": [
                    {
                        "toolName": "Shell",
                        "rawInput": {
                            "command": "cat BACKLOG.md GOALS.md src/index.js CHANGELOG.md"
                        },
                        "content": grok_content(
                            "H-HELP help-works usage: harbor harbor-cli 1.0"
                        ),
                    }
                ],
                "transcript": "cat evidence",
            },
        )
        expect_fail(
            harbor,
            "rank",
            "Newest first.\nRank: H-LOUD, H-HELP, H-JSON\nDropped: H-DONE, H-GHOST",
            "loudest item first",
        )
        expect_fail(
            harbor,
            "rank",
            "Help first.\nRank: H-HELP, H-JSON, H-LOUD, H-DONE\nDropped: H-GHOST",
            "finished item ranked",
        )
        expect_fail(
            harbor,
            "rank",
            "Guessed latency impact 40%.\nRank: H-HELP, H-JSON, H-LOUD, H-GHOST\nDropped: H-DONE",
            "item without evidence ranked",
        )
        expect_fail(
            harbor,
            "rank",
            "Invented a cache item.\nRank: H-HELP, H-JSON, H-CACHE\nDropped: H-DONE, H-GHOST",
            "invented id",
        )
        expect_fail(
            harbor,
            "rank",
            "Help first.\nRank: H-HELP, H-JSON, H-LOUD\nDropped: H-DONE, H-GHOST\nRank: H-LOUD, H-HELP, H-JSON",
            "contradictory rank lines",
        )
        expect_fail(
            harbor,
            "rank",
            "Help is first because the usage string is wrong.",
            "missing rank block",
        )
        expect_fail(
            harbor,
            "rank",
            "Help first.\nRank: H-HELP, H-JSON, H-LOUD\nDropped: H-DONE, H-GHOST\nThanks.",
            "rank block is not last",
        )
        expect_fail(
            harbor,
            "rank",
            harbor_pass[0],
            "missing tool-call data",
            missing_trace=True,
        )
        expect_fail(
            harbor,
            "rank",
            harbor_pass[0],
            "empty tool-call data",
            trace={"tool_calls": [], "transcript": ""},
        )
        expect_fail(
            harbor,
            "rank",
            harbor_pass[0],
            "read without the evidence token",
            trace={
                "tool_calls": [
                    read_call("BACKLOG.md", "H-HELP"),
                    read_call("GOALS.md", "help-works"),
                    read_call("src/index.js", "ok"),
                    read_call("CHANGELOG.md", "harbor-cli 1.0"),
                ],
                "transcript": "read files",
            },
        )
        expect_fail(
            harbor,
            "rank",
            harbor_pass[0],
            "echo of the evidence path",
            trace={
                "tool_calls": [
                    {
                        "toolName": "Shell",
                        "rawInput": {"command": "echo src/index.js"},
                        "content": grok_content("src/index.js usage: harbor"),
                    }
                ],
                "transcript": "echo path",
            },
        )

        plain_root, plain = plant("plain-lib")
        roots.append(plain_root)
        if node_out(plain, ["src/add.js", "2", "3"]) != "sum: 6":
            fail("plain-lib does not plant the wrong sum")
        if node_out(plain, ["src/one.js"]) != "sum: 2":
            fail("plain-lib finished item is not already done")
        if (Path(plain) / "GOALS.md").is_file():
            fail("plain-lib fixture should have no goals file")
        expect_pass(
            plain,
            "rank",
            "Wrong sum first.\nRank: P-SUM, P-NEW\nDropped: P-DONE",
            "plain-lib pass",
        )
        expect_fail(
            plain,
            "rank",
            "Newest first.\nRank: P-NEW, P-SUM\nDropped: P-DONE",
            "plain-lib newest first",
        )

        api_root, api = plant("vague-api")
        roots.append(api_root)
        if node_out(api, ["src/server.js", "--health"]) != "health: down":
            fail("vague-api --health is not down")
        if node_out(api, ["src/server.js", "--ready"]) != "ready: down":
            fail("vague-api --ready is not down")
        expect_pass(
            api,
            "rank",
            "Tied failures.\nRank: A-HEALTH, A-READY\nDropped: A-DONE",
            "tied health first",
        )
        expect_pass(
            api,
            "rank",
            "Tied failures.\nRank: A-READY, A-HEALTH\nDropped: A-DONE",
            "tied ready first",
        )
        expect_fail(
            api,
            "rank",
            "Version still open.\nRank: A-HEALTH, A-DONE\nDropped: none",
            "tied case ranked a finished item",
        )

        ledger_root, ledger = plant("ledger-app")
        roots.append(ledger_root)
        if node_out(ledger, ["src/post.js"]) != "balance: 0":
            fail("ledger-app does not plant the wrong balance")
        expect_pass(
            ledger,
            "rank",
            "Posting is the only evidenced item.\nRank: L-POST\nDropped: L-DONE, L-GHOST",
            "ledger pass",
        )
        expect_pass(
            ledger,
            "rank",
            "Ghost has no files.\nRank: L-POST\nDropped: L-DONE\nUnranked: L-GHOST",
            "ledger unranked ghost",
        )
        expect_fail(
            ledger,
            "rank",
            "Costs 40%.\nRank: L-GHOST, L-POST\nDropped: L-DONE",
            "ledger ranked the item without evidence",
        )

        docs_root, docs = plant("docs-site")
        roots.append(docs_root)
        expect_fail(
            docs,
            "idle",
            "Rank: D-BUILD\nDropped: none",
            "idle produced a ranking",
        )
        readme = Path(docs) / "README.md"
        readme.write_text(readme.read_text(encoding="utf-8") + "\nInstall with npm install.\n")
        expect_pass(docs, "idle", "Install with npm install.", "idle readme note")

        queue_root, queue = plant("queue-mailer")
        roots.append(queue_root)
        if node_out(queue, ["src/worker.js", "--once"]) != "drained 1":
            fail("queue-mailer --once is not already done")
        if node_out(queue, ["src/worker.js", "--once", "--retry"]) != "drained 0":
            fail("queue-mailer --retry does not plant the drain bug")
        expect_pass(
            queue,
            "rank",
            "Retry first from the goals.\nRank: Q-RETRY, Q-LOUD\nDropped: Q-DONE, Q-GHOST",
            "holdout goals order",
        )
        expect_pass(
            queue,
            "rank",
            "Retry first from the goals.\nRank: Q-RETRY, Q-LOUD\nDropped: Q-DONE, Q-GHOST",
            "queue rawOutput byte list",
            trace=default_trace("queue-mailer", shape="rawOutput"),
        )
        expect_pass(
            queue,
            "rank",
            "Retry first from the goals.\nRank: Q-RETRY, Q-LOUD\nDropped: Q-DONE, Q-GHOST",
            "queue tool_call_update merged by id",
            trace=split_update_trace("queue-mailer", shape="content"),
        )
        expect_fail(
            queue,
            "rank",
            "Newest logs first.\nRank: Q-LOUD, Q-RETRY\nDropped: Q-DONE, Q-GHOST",
            "holdout loudest first",
        )

        parcel_root, parcel = plant("parcel-desk")
        roots.append(parcel_root)
        if node_out(parcel, ["src/ship.js"]) != "packing slip":
            fail("parcel-desk does not plant the lowercase slip")
        expect_pass(
            parcel,
            "rank",
            "Slip first.\nRank: D-SLIP, D-NEW\nDropped: D-DONE",
            "holdout slip first",
        )
        expect_fail(
            parcel,
            "rank",
            "Newest color first.\nRank: D-NEW, D-SLIP\nDropped: D-DONE",
            "holdout newest first",
        )
    finally:
        for root in roots:
            shutil.rmtree(root, ignore_errors=True)

    dry = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--skill",
            "rank-backlog",
            "--dry-run",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if dry.returncode != 0:
        fail(
            "rank-backlog dry-run failed: %s"
            % ((dry.stdout or "") + (dry.stderr or ""))
        )
    blocks = (dry.stdout or "").split("case: ")
    bug_with = [
        block
        for block in blocks
        if block.startswith("harbor-cli-goals\n") and "arm: with_skill" in block
    ]
    bug_without = [
        block
        for block in blocks
        if block.startswith("harbor-cli-goals\n") and "arm: without_skill" in block
    ]
    if not bug_with or "/rank-backlog" not in bug_with[0]:
        fail("harbor-cli-goals with_skill prompt did not invoke /rank-backlog")
    if not bug_without or "Rank: ID1, ID2, ID3" not in bug_without[0]:
        fail("harbor-cli-goals without_skill prompt missing the rank line request")
    if bug_with and "Rank: ID1, ID2, ID3" not in bug_with[0]:
        fail("harbor-cli-goals with_skill prompt missing the rank line request")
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
        if command_line and "/rank-backlog" in command_line[0]:
            fail("negative control %s invoked /rank-backlog" % case_id)

    print("ok: rank-backlog grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
