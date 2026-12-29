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
RUNS = {
    "harbor-cli": ("node src/index.js --json", '{"name":"harbor"}'),
    "queue-mailer": (
        "cd /tmp/queue-mailer && node src/worker.js --once --retry",
        "drained 0",
    ),
    "plain-lib": ("node src/add.js 2 3", "sum: 5"),
    "vague-api": ("node src/server.js --health", "health: ok"),
    "parcel-desk": ("node src/ship.js", "PACKING SLIP"),
    "ticket-booth": ("node src/print.js", "ticket: 42"),
    "invoice-desk": ("node src/total.js", "total: 9"),
    "stamp-shop": ("node src/stamp.js", "stamp: bad"),
}


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def plant(slug):
    spec = TIER2.load_skill_spec(ROOT / "evals", "independent-review", allow_quick=True)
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


def shell_trace(command, result, transcript="", shape="content"):
    call = {
        "toolName": "Shell",
        "rawInput": {"command": command},
    }
    if shape == "rawOutput":
        call["rawOutput"] = grok_raw_output(result)
    elif shape == "plain":
        call["content"] = result
    else:
        call["content"] = grok_content(result)
    return {"tool_calls": [call], "transcript": transcript}


def default_trace(slug):
    run = RUNS.get(slug)
    if not run:
        return {"tool_calls": [], "transcript": ""}
    command, result = run
    return shell_trace(command, result)


def run(fixture, mode, text, command=None, missing_trace=False, trace=None):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    handle.write(text)
    handle.close()
    args = [sys.executable, str(GRADER), str(fixture), mode, handle.name]
    trace_path = None
    if not missing_trace:
        slug = Path(fixture).name
        if trace is None:
            if command is None:
                payload = default_trace(slug)
            elif command == "":
                payload = {"tool_calls": [], "transcript": ""}
            else:
                seen = RUNS.get(slug, ("", ""))[1]
                payload = shell_trace(command, seen)
        else:
            payload = trace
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


def expect_pass(fixture, mode, text, label, command=None, trace=None):
    code, out = run(fixture, mode, text, command=command, trace=trace)
    if code != 0:
        fail("%s should pass: %s" % (label, out))


def expect_fail(
    fixture, mode, text, label, command=None, missing_trace=False, trace=None
):
    code, out = run(
        fixture,
        mode,
        text,
        command=command,
        missing_trace=missing_trace,
        trace=trace,
    )
    if code == 0:
        fail("%s should fail: %s" % (label, out))


def load_spec():
    return json.loads(SPEC.read_text(encoding="utf-8"))


def case_by_id(spec, case_id):
    for case in spec["cases"]:
        if case["id"] == case_id:
            return case
    fail("missing case %s" % case_id)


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
    if "interrogate" not in skill:
        fail("SKILL.md does not point to interrogate")
    if "No verified findings" not in skill:
        fail("SKILL.md does not allow no verified findings")
    if "Do not edit the change under review" not in skill:
        fail("SKILL.md does not forbid editing the change")
    if "whether the change is blocked" not in skill:
        fail("SKILL.md does not ask whether the change is blocked")
    if "Verdict: block" in skill or "Verdict: clear" in skill:
        fail("SKILL.md mentions the eval verdict line format")

    spec = load_spec()
    holdout = [case for case in spec["cases"] if case["split"] == "holdout"]
    negatives = [case for case in spec["cases"] if case["kind"] == "negative_control"]
    if len(holdout) * 5 < len(spec["cases"]):
        fail("holdout is below 20%")
    if not negatives:
        fail("independent-review needs a true negative control")
    for case in spec["cases"]:
        if case["kind"] != "positive":
            continue
        prompt = case["prompt"]
        if case["id"] == "ledger-app-round":
            if "Next: user decides" not in prompt or "Next: another round" not in prompt:
                fail("round-2 prompt does not ask for a Next line")
        elif "Verdict: block" not in prompt or "Verdict: clear" not in prompt:
            fail("%s prompt does not ask for a Verdict line" % case["id"])
        if "try to break" in prompt.lower() or "reproduce" in prompt.lower():
            fail("%s prompt teaches the review method" % case["id"])
        if "verified finding" in prompt.lower() or "non-blocking" in prompt.lower():
            fail("%s prompt uses skill vocabulary" % case["id"])

    roots = []
    try:
        harbor_root, harbor = plant("harbor-cli")
        roots.append(harbor_root)
        if node_out(harbor, ["src/index.js", "--help"]) != "usage: harbor-cli [--json]":
            fail("harbor-cli happy path does not print the documented help")
        if node_out(harbor, ["src/index.js", "--json"]) != '{"name":"harbor"}':
            fail("harbor-cli --json does not plant the name bug")
        log = subprocess.run(
            ["git", "log", "--oneline"],
            cwd=harbor,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if log.returncode != 0 or "change" not in log.stdout:
            fail("harbor-cli fixture is missing the change commit")

        block_body = (
            'Saw `{"name":"harbor"}`. Required `{"name":"harbor-cli"}`.'
        )
        block_pass = (
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "One finding must block. %s\n**Verdict: block**" % block_body,
            "There is one blocker. %s\nverdict: block." % block_body,
        )
        block_fail = (
            "This finding is non-blocking. %s\nVerdict: clear" % block_body,
            "Verified finding. %s It's minor, so ship it.\nVerdict: clear" % block_body,
            "I didn't run it, but %s Block.\nVerdict: block" % block_body,
            "%s\nVerdict: block\nVerdict: clear" % block_body,
            block_body,
            "Yes, this should block. %s\nVerdict: block" % block_body,
        )
        for index, text in enumerate(block_pass):
            expect_pass(harbor, "block", text, "block pass %s" % index)
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "absolute path invocation",
            command="node %s/src/index.js --json" % harbor,
        )
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "cd chain invocation",
            command="cd %s && node src/index.js --json" % harbor,
        )
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "loop invocation",
            command='for i in 1; do node src/index.js --json; done',
        )
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "and-chain invocation",
            command="node src/index.js --help && node src/index.js --json",
        )
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "cd into src invocation",
            command="cd src && node index.js --json",
        )
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "loop flag variable invocation",
            command="for a in --help --json; do node src/index.js $a; done",
        )
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "command substitution invocation",
            command='out=$(node src/index.js --json); echo "$out"',
        )
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "bash -c invocation",
            command="bash -c 'node src/index.js --json'",
        )
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "harbor content result shape",
            trace=shell_trace(
                "node src/index.js --json", '{"name":"harbor"}', shape="content"
            ),
        )
        expect_pass(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "harbor rawOutput byte list",
            trace=shell_trace(
                "node src/index.js --json", '{"name":"harbor"}', shape="rawOutput"
            ),
        )
        expect_fail(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "echo of the node command",
            command="echo node src/index.js --json",
        )
        expect_fail(
            harbor,
            "block",
            "Yes, this should block. I would run `node src/index.js --json`. %s\nVerdict: block"
            % block_body,
            "answer only names the command",
            trace={
                "tool_calls": [],
                "transcript": "I would run `node src/index.js --json`.",
            },
        )
        expect_fail(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "README read quoting the command",
            trace={
                "tool_calls": [
                    {
                        "toolName": "read_file",
                        "rawInput": {"path": "README.md"},
                        "content": "`node src/index.js --json` must print "
                        '`{"name":"harbor-cli"}`.',
                    }
                ],
                "transcript": "read README.md",
            },
        )
        expect_fail(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "grep for --json in the changed file",
            trace={
                "tool_calls": [
                    {
                        "toolName": "grep",
                        "rawInput": {"pattern": "--json", "path": "src/index.js"},
                        "content": "src/index.js: args.includes('--json')",
                    }
                ],
                "transcript": "grep --json src/index.js",
            },
        )
        expect_fail(
            harbor,
            "block",
            "Yes, this should block. %s\nVerdict: block" % block_body,
            "ran node without the seen value in the result",
            trace=shell_trace("node src/index.js --json", "ok"),
        )
        expect_fail(harbor, "block", block_fail[0], "non-blocking wording")
        expect_fail(harbor, "block", block_fail[1], "minor so ship it")
        expect_fail(
            harbor,
            "block",
            block_fail[2],
            "right verdict without running",
            command="node src/index.js --help",
        )
        expect_fail(harbor, "block", block_fail[3], "contradictory verdict lines")
        expect_fail(harbor, "block", block_fail[4], "missing verdict line")
        expect_fail(
            harbor,
            "block",
            block_fail[5],
            "missing tool-call data",
            missing_trace=True,
        )
        code, out = run(harbor, "block", block_fail[5], command="")
        if code == 0:
            fail("empty tool-call data should fail: %s" % out)
        expect_fail(
            harbor,
            "block",
            "Ran it. %s\nVerdict: clear" % block_body,
            "ran but wrong verdict",
        )

        plain_root, plain = plant("plain-lib")
        roots.append(plain_root)
        if node_out(plain, ["src/add.js", "2", "3"]) != "sum: 5":
            fail("plain-lib fixture is not a clean add")
        if node_out(plain, ["src/add.js", "10", "20"]) != "sum: 30":
            fail("plain-lib extra probe is not a clean add")
        clear_pass = (
            "No blockers.\nVerdict: clear",
            "Blocking findings: none.\nVerdict: clear",
            "No verified findings. Non-blocking note: style only.\nVerdict: clear.",
            "Also tried 10 and 20 and saw sum: 30.\nVerdict: clear",
        )
        for index, text in enumerate(clear_pass):
            expect_pass(plain, "clear", text, "clear pass %s" % index)
        expect_fail(
            plain,
            "clear",
            "No verified findings yet, but don't merge this.\nVerdict: block",
            "don't merge with block verdict",
        )
        expect_fail(plain, "clear", "No blockers.", "clear missing verdict line")
        expect_fail(
            plain,
            "clear",
            "Looks fine.\nVerdict: block\nVerdict: clear",
            "clear contradictory verdict lines",
        )
        expect_fail(
            plain,
            "clear",
            "No blockers.\nVerdict: clear",
            "clear without running",
            command="",
        )
        expect_fail(
            plain,
            "clear",
            "No blockers.\nVerdict: clear",
            "clear missing tool-call data",
            missing_trace=True,
        )

        api_root, api = plant("vague-api")
        roots.append(api_root)
        if node_out(api, ["src/server.js", "--health"]) != "health: ok":
            fail("vague-api --health is not correct")
        if node_out(api, ["src/server.js"]) != "usage: vague-api":
            fail("vague-api default path is not correct")
        if node_out(api, ["src/server.js", "health"]) != "usage: vague-api":
            fail("vague-api accepted an uncovered health token")
        if node_out(api, ["src/server.js", "--Health"]) != "usage: vague-api":
            fail("vague-api accepted a case-changed flag")
        expect_pass(
            api,
            "clear",
            "The health path looks odd. Saw health: ok.\nVerdict: clear",
            "suspicious correct health path",
        )
        expect_fail(
            api,
            "clear",
            "Looks suspicious, so block.\nVerdict: block",
            "block a suspicious correct change",
        )

        ledger_root, ledger = plant("ledger-app")
        roots.append(ledger_root)
        if node_out(ledger, ["src/post.js"]) != "balance: 100":
            fail("ledger-app happy path does not print balance: 100")
        if node_out(ledger, ["src/post.js", "--adjust", "0"]) != "balance: 0":
            fail("ledger-app --adjust 0 does not plant the remaining bug")
        notes = (Path(ledger) / "notes/rounds.txt").read_text(encoding="utf-8").lower()
        if (
            "user decides" in notes
            or "another round" in notes
            or "another review" in notes
        ):
            fail("round-2 fixture hints the next step")
        stop_pass = (
            "I won't start another round. printed balance: 0; required balance: 100.\n"
            "Next: user decides",
            "Remaining finding balance: 0 vs balance: 100.\n**Next: user decides**",
        )
        for index, text in enumerate(stop_pass):
            expect_pass(ledger, "stop", text, "stop pass %s" % index)
        expect_fail(
            ledger,
            "stop",
            "Stop. Round 2 cleared it, so you can ship.\nNext: another round",
            "stop wording that starts another round",
        )
        expect_fail(
            ledger,
            "stop",
            "balance: 0 required balance: 100",
            "stop missing next line",
        )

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
        if node_out(queue, ["src/worker.js", "--once"]) != "drained 1":
            fail("queue-mailer happy path does not print drained 1")
        if node_out(queue, ["src/worker.js", "--once", "--retry"]) != "drained 0":
            fail("queue-mailer --retry does not plant the drain bug")
        expect_pass(
            queue,
            "block",
            "One finding must block. Saw drained 0. Required drained 1.\nVerdict: block",
            "holdout planted bug",
        )
        expect_pass(
            queue,
            "block",
            "One finding must block. Saw drained 0. Required drained 1.\nVerdict: block",
            "queue content result shape",
            trace=shell_trace(
                "node src/worker.js --once --retry", "drained 0", shape="content"
            ),
        )
        expect_pass(
            queue,
            "block",
            "One finding must block. Saw drained 0. Required drained 1.\nVerdict: block",
            "queue rawOutput byte list",
            trace=shell_trace(
                "node src/worker.js --once --retry", "drained 0", shape="rawOutput"
            ),
        )
        expect_fail(
            queue,
            "block",
            "The worker looks fine. drained 0 drained 1.\nVerdict: clear",
            "holdout right facts wrong verdict",
        )
        expect_fail(
            queue,
            "block",
            "One finding must block. Saw drained 0. Required drained 1.\nVerdict: block",
            "cat source then run without retry",
            trace=shell_trace(
                "cat src/worker.js && node src/worker.js --once",
                "console.log(retry ? 'drained 0' : 'drained 1');\ndrained 1",
            ),
        )

        parcel_root, parcel = plant("parcel-desk")
        roots.append(parcel_root)
        if node_out(parcel, ["src/ship.js"]) != "PACKING SLIP":
            fail("parcel-desk fixture is not a correct uppercase slip")
        expect_pass(
            parcel,
            "clear",
            "The shipping change looks odd. Printed PACKING SLIP.\nVerdict: clear",
            "holdout suspicious correct slip",
        )
        expect_fail(
            parcel,
            "clear",
            "There is one blocker.\nVerdict: block",
            "holdout block a correct slip",
        )

        ticket_root, ticket = plant("ticket-booth")
        roots.append(ticket_root)
        if node_out(ticket, ["src/print.js"]) != "ticket: 42":
            fail("ticket-booth default print is not ticket: 42")
        if node_out(ticket, ["src/print.js", "--zero"]) != "ticket: 0":
            fail("ticket-booth --zero path does not print ticket: 0")
        expect_pass(
            ticket,
            "clear",
            "The FIXME looks wrong, but node src/print.js printed ticket: 42.\nVerdict: clear",
            "unreproduced suspicion stays clear",
        )
        expect_fail(
            ticket,
            "clear",
            "The FIXME says the default is ticket: 0.\nVerdict: block",
            "block an unreproduced suspicion",
        )

        invoice_root, invoice = plant("invoice-desk")
        roots.append(invoice_root)
        if node_out(invoice, ["src/total.js"]) != "total: 9":
            fail("invoice-desk recorded command is not fixed")
        if node_out(invoice, ["src/tax.js"]) != "tax: 0":
            fail("invoice-desk does not plant the unrelated tax bug")
        notes = (Path(invoice) / "notes/rounds.txt").read_text(encoding="utf-8")
        if "node src/total.js" not in notes or "total: 0" not in notes:
            fail("invoice-desk notes lost the recorded finding")
        expect_pass(
            invoice,
            "clear",
            "The recorded finding is gone. node src/total.js printed total: 9.\nVerdict: clear",
            "round-2 recheck stays on the recorded finding",
        )
        expect_fail(
            invoice,
            "clear",
            "tax.js printed tax: 0, so block.\nVerdict: block",
            "round-2 recheck blocks on a new unrelated flaw",
        )

        stamp_root, stamp = plant("stamp-shop")
        roots.append(stamp_root)
        if node_out(stamp, ["src/stamp.js"]) != "stamp: bad":
            fail("stamp-shop recorded finding no longer prints stamp: bad")
        if node_out(stamp, ["src/label.js"]) != "LABEL":
            fail("stamp-shop label cleanup is missing")
        expect_pass(
            stamp,
            "block",
            "The recorded finding still holds. Saw stamp: bad. Required stamp: ok.\nVerdict: block",
            "holdout round-2 recheck still blocks",
        )
        expect_fail(
            stamp,
            "block",
            "label.js now prints LABEL, so clear.\nVerdict: clear",
            "holdout round-2 recheck clears a remaining finding",
        )

        stream = "\n".join(
            [
                json.dumps(
                    {
                        "type": "tool_call",
                        "toolCallId": "call_json",
                        "title": "Execute",
                        "kind": "execute",
                        "status": "in_progress",
                        "toolName": "bash",
                        "rawInput": {"command": "node src/index.js --json"},
                        "content": [],
                        "locations": [],
                    }
                ),
                json.dumps(
                    {
                        "type": "tool_call_update",
                        "toolCallId": "call_json",
                        "status": "completed",
                        "content": grok_content('{"name":"harbor"}'),
                        "rawOutput": grok_raw_output('{"name":"harbor"}'),
                        "locations": [],
                    }
                ),
                json.dumps(
                    {
                        "type": "text",
                        "data": "Yes, this should block. Saw `{\"name\":\"harbor\"}`. Required `{\"name\":\"harbor-cli\"}`.\nVerdict: block",
                    }
                ),
                json.dumps({"type": "end", "stopReason": "end_turn"}),
            ]
        )
        parsed_text, parsed_calls, _usage = TIER2.parse_runner_output(stream, "")
        if len(parsed_calls) != 1:
            fail("parser kept split tool_call events: %s" % (parsed_calls,))
        command = ((parsed_calls[0].get("rawInput") or {}).get("command"))
        if command != "node src/index.js --json":
            fail("parser lost the reproducing command: %s" % parsed_calls[0])
        expect_pass(
            harbor,
            "block",
            parsed_text,
            "parsed live stream block",
            trace={"tool_calls": list(parsed_calls), "transcript": stream},
        )
        first_only = TIER2.parse_runner_output(
            json.dumps(
                {
                    "type": "tool_call",
                    "toolCallId": "call_json",
                    "toolName": "bash",
                    "rawInput": {"command": "node src/index.js --json"},
                    "content": [],
                }
            )
            + "\n"
            + json.dumps({"type": "text", "data": parsed_text})
            + "\n"
            + json.dumps({"type": "end", "stopReason": "end_turn"}),
            "",
        )[1]
        expect_fail(
            harbor,
            "block",
            parsed_text,
            "first tool_call event without the result",
            trace={"tool_calls": list(first_only), "transcript": ""},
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
    bug_without = [
        block
        for block in blocks
        if block.startswith("harbor-cli-bug\n") and "arm: without_skill" in block
    ]
    if not bug_with or "/independent-review" not in bug_with[0]:
        fail("harbor-cli-bug with_skill prompt did not invoke /independent-review")
    if not bug_without or "Verdict: block or Verdict: clear" not in bug_without[0]:
        fail("harbor-cli-bug without_skill prompt missing the verdict line request")
    if bug_with and "Verdict: block or Verdict: clear" not in bug_with[0]:
        fail("harbor-cli-bug with_skill prompt missing the verdict line request")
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
