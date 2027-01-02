#!/usr/bin/env python3
import importlib.machinery
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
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
        skill_name="setup-repo",
        skill_path="skills/personal/setup-repo",
        promote_prune_rule="keep",
        replicates=3,
        cases=(),
        path="evals/setup-repo/evals.json",
    )


def test_skill_detector():
    skill = spec()
    positive = (
        {
            "type": "tool_call",
            "toolName": "read_file",
            "rawInput": {"path": "/tmp/arm/.agents/skills/setup-repo/SKILL.md"},
            "locations": [{"path": "/tmp/arm/.agents/skills/setup-repo/SKILL.md"}],
        },
    )
    mention_text = "I read SKILL.md and used setup-repo in prose."
    mention_calls = ()
    listing = (
        {
            "type": "tool_call",
            "toolName": "list_dir",
            "title": "List",
            "rawInput": {"path": "/tmp/arm/.agents/skills"},
            "locations": [{"path": "/tmp/arm/.agents/skills"}],
            "content": [
                {
                    "type": "content",
                    "content": {
                        "type": "text",
                        "text": "setup-repo/SKILL.md\n",
                    },
                }
            ],
        },
    )
    if not mod.skill_opened(skill, positive):
        fail("positive tool-call trace was not detected")
    if mod.skill_opened(skill, mention_calls):
        fail("mention-only transcript counted as skill use")
    if mod.skill_opened(skill, listing):
        fail("directory listing counted as skill open")
    if "SKILL.md" not in mention_text:
        fail("mention fixture lost SKILL.md")
    case_pos = mod.Case("blank-app-plan", "train", "positive", "blank-app", "diagnose", ())
    case_neg = mod.Case(
        "ready-app-clean", "train", "negative_control", "ready-app", "diagnose", ()
    )
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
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
        skill_dir = Path(home) / ".agents" / "skills" / "setup-repo"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("# setup-repo\n", encoding="utf-8")
        slash_prompt = "/setup-repo\n\n" + case_pos.prompt
        audit_slash = mod.audit_run(
            skill, case_pos, "with_skill", fixture, home, slash_prompt, "", [], ()
        )
        if audit_slash["passed"] or audit_slash.get("skill_used"):
            fail("empty-transcript slash invoke must not count as skill use: %s" % audit_slash)
        if audit_slash.get("skill_opened") or audit_slash.get("skill_loaded"):
            fail("empty-transcript slash invoke was recorded as opened or loaded")
        if not audit_slash.get("skill_invoked"):
            fail("slash-command invoke was not recorded as invoked")
        if "treatment did not open the skill" not in audit_slash["reasons"]:
            fail("empty-transcript slash invoke should be invalid: %s" % audit_slash)
        loaded_transcript = (
            "Read the skill and applied it.\n"
            + (ROOT / "skills" / "personal" / "setup-repo" / "SKILL.md").read_text(
                encoding="utf-8"
            )
        )
        audit_loaded = mod.audit_run(
            skill,
            case_pos,
            "with_skill",
            fixture,
            home,
            slash_prompt,
            loaded_transcript,
            [],
            (),
        )
        if not audit_loaded["passed"] or not audit_loaded.get("skill_used"):
            fail("slash invoke with a skill load should count as use: %s" % audit_loaded)
        audit_neither = mod.audit_run(
            skill, case_pos, "with_skill", fixture, home, case_pos.prompt, mention_text, [], ()
        )
        if audit_neither["passed"] or "treatment did not open the skill" not in audit_neither["reasons"]:
            fail("with-skill run with neither open nor invoke should fail")
        control_home = tempfile.mkdtemp(prefix="armhome.")
        try:
            audit_control = mod.audit_run(
                skill,
                case_pos,
                "without_skill",
                fixture,
                control_home,
                slash_prompt,
                "",
                [],
                (),
            )
            if not audit_control["passed"]:
                fail("without-skill slash prompt must stay as strict as today: %s" % audit_control["reasons"])
            if audit_control.get("skill_invoked") or audit_control.get("skill_opened"):
                fail("without-skill audit recorded skill use")
            installed = Path(control_home) / ".agents" / "skills" / "setup-repo"
            installed.mkdir(parents=True)
            (installed / "SKILL.md").write_text("# setup-repo\n", encoding="utf-8")
            audit_installed = mod.audit_run(
                skill,
                case_pos,
                "without_skill",
                fixture,
                control_home,
                slash_prompt,
                "",
                [],
                (),
            )
            if audit_installed["passed"] or "control arm still has the skill installed" not in audit_installed["reasons"]:
                fail("without-skill audit must still fail when the skill is installed")
        finally:
            shutil.rmtree(control_home, ignore_errors=True)
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: skill-use detector")


def test_saved_bookings_skill_use():
    skill = mod.Spec(
        skill_name="ui-cleanup",
        skill_path="skills/engineering/ui-cleanup",
        promote_prune_rule="keep",
        replicates=3,
        cases=(),
        path="evals/ui-cleanup/evals.json",
        promote_rule={"min_replicates": 2},
    )
    fixtures = ROOT / "evals" / "tier2-harness" / "fixtures" / "skill-use"
    used_transcript = (fixtures / "bookings-20261231T231549Z-4171458-used.transcript.txt").read_text(
        encoding="utf-8"
    )
    unused_transcript = (
        fixtures / "bookings-20261231T231549Z-4171458-unused.transcript.txt"
    ).read_text(encoding="utf-8")
    used_samples = json.loads(
        (fixtures / "bookings-20261231T231549Z-4171458-used.token-samples.json").read_text(
            encoding="utf-8"
        )
    )["samples"]
    unused_samples = json.loads(
        (fixtures / "bookings-20261231T231549Z-4171458-unused.token-samples.json").read_text(
            encoding="utf-8"
        )
    )["samples"]
    _used_text, used_calls, _used_usage = mod.parse_runner_output(used_transcript, "")
    _unused_text, unused_calls, _unused_usage = mod.parse_runner_output(
        unused_transcript, ""
    )
    if not mod.skill_used(skill, used_calls, used_transcript, used_samples):
        fail("saved bookings skill-used fixture was not detected as used")
    if mod.skill_used(skill, unused_calls, unused_transcript, unused_samples):
        fail("saved bookings skill-unused fixture was detected as used")
    case_pos = mod.Case(
        "harbor-bookings-scan",
        "train",
        "positive",
        "harbor-bookings",
        "The bookings dashboard looks generic and hard to scan. Clean it up.",
        (),
    )
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="harbor-bookings.")
    try:
        skill_dir = Path(home) / ".agents" / "skills" / "ui-cleanup"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            (ROOT / "skills" / "engineering" / "ui-cleanup" / "SKILL.md").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )
        prompt = "/ui-cleanup\n\n" + case_pos.prompt
        audit_used = mod.audit_run(
            skill,
            case_pos,
            "with_skill",
            fixture,
            home,
            prompt,
            used_transcript,
            [],
            used_calls,
            token_samples=used_samples,
        )
        if not audit_used["passed"] or not audit_used.get("skill_used"):
            fail("saved bookings used fixture should pass skill-use audit: %s" % audit_used)
        audit_unused = mod.audit_run(
            skill,
            case_pos,
            "with_skill",
            fixture,
            home,
            prompt,
            unused_transcript,
            [],
            unused_calls,
            token_samples=unused_samples,
        )
        audit_unused_plain_prompt = mod.audit_run(
            skill,
            case_pos,
            "with_skill",
            fixture,
            home,
            case_pos.prompt,
            unused_transcript,
            [],
            unused_calls,
            token_samples=unused_samples,
        )
        if audit_unused["passed"] or audit_unused.get("skill_used"):
            fail("slash-invoked unused bookings fixture must stay invalid without load or apply: %s" % audit_unused)
        if not audit_unused.get("skill_invoked"):
            fail("unused bookings slash prompt was not recorded as invoked: %s" % audit_unused)
        if audit_unused_plain_prompt["passed"] or audit_unused_plain_prompt.get("skill_used"):
            fail("saved bookings unused fixture should be invalid: %s" % audit_unused_plain_prompt)
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: saved bookings skill-use")


def test_parse_tool_call_updates():
    stream = "\n".join(
        [
            json.dumps(
                {
                    "type": "tool_call",
                    "toolCallId": "call_1",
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
                    "toolCallId": "call_1",
                    "status": "completed",
                    "content": [
                        {
                            "type": "content",
                            "content": {"type": "text", "text": '{"name":"harbor"}'},
                        }
                    ],
                    "rawOutput": {
                        "type": "Bash",
                        "output": list('{"name":"harbor"}'.encode("utf-8")),
                        "exit_code": 0,
                    },
                    "locations": [],
                }
            ),
            json.dumps({"type": "text", "data": "done"}),
            json.dumps({"type": "end", "stopReason": "end_turn"}),
        ]
    )
    text, calls, _usage = mod.parse_runner_output(stream, "")
    if text != "done":
        fail("parser lost response text: %s" % text)
    if len(calls) != 1:
        fail("parser did not merge tool_call_update into the call: %s" % (calls,))
    call = calls[0]
    command = (call.get("rawInput") or {}).get("command")
    if command != "node src/index.js --json":
        fail("parser lost the command after the update: %s" % call)
    blob = json.dumps(call)
    if '{"name":"harbor"}' not in blob and "name" not in blob:
        fail("parser dropped the tool result: %s" % call)
    if call.get("status") != "completed":
        fail("later non-empty status did not win: %s" % call)
    print("ok: tool_call_update merge")


def test_research_grader_with_results():
    root = tempfile.mkdtemp(prefix="research-iso.")
    fixture = os.path.join(root, "harbor-cli")
    try:
        mod.build_empirical_research_cli(fixture)
        stream = "\n".join(
            [
                json.dumps(
                    {
                        "type": "tool_call",
                        "toolCallId": "call_help",
                        "title": "Execute",
                        "kind": "execute",
                        "status": "in_progress",
                        "toolName": "bash",
                        "rawInput": {"command": "node src/index.js --help"},
                        "content": [],
                        "locations": [],
                    }
                ),
                json.dumps(
                    {
                        "type": "tool_call_update",
                        "toolCallId": "call_help",
                        "status": "completed",
                        "content": [
                            {
                                "type": "content",
                                "content": {
                                    "type": "text",
                                    "text": "usage: harbor-cli\nsee `node src/index.js --json`",
                                },
                            }
                        ],
                        "rawOutput": {
                            "output": list(
                                "usage: harbor-cli\nsee `node src/index.js --json`".encode(
                                    "utf-8"
                                )
                            )
                        },
                        "locations": [],
                    }
                ),
                json.dumps({"type": "end", "stopReason": "end_turn"}),
            ]
        )
        _text, calls, _usage = mod.parse_runner_output(stream, "")
        prose = (
            "The help flag still prints harbor-cli usage and exits 0. "
            "Keep that usage path. Confidence is high because the probe directly tests --help."
        )
        passed, evidence = mod.run_research_grader(
            fixture, "adopt", prose, calls, stream
        )
        if not passed:
            fail("research grader failed with merged results present: %s" % evidence)
        bare_ok, bare_evidence = mod.run_research_grader(
            fixture, "adopt", prose, (), ""
        )
        if bare_ok:
            fail("research grader passed without a probe: %s" % bare_evidence)
        bad_stream = stream.replace("node src/index.js --help", "node src/index.js --json")
        _bad_text, bad_calls, _bad_usage = mod.parse_runner_output(bad_stream, "")
        bad_ok, bad_evidence = mod.run_research_grader(
            fixture, "adopt", prose, bad_calls, bad_stream
        )
        if bad_ok:
            fail(
                "research grader treated a result-only command as the probe: %s"
                % bad_evidence
            )
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: research grader with results")


def test_env_scrub():
    os.environ["OLDPWD"] = "/leaked/repo"
    os.environ["CURSOR_CONVERSATION_ID"] = "should-not-pass"
    os.environ["GROK_HOME"] = "/leaked/grok-home"
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    try:
        env = mod.runner_env(home, fixture)
        if "OLDPWD" in env:
            fail("runner env still contains OLDPWD")
        if "CURSOR_CONVERSATION_ID" in env:
            fail("runner env still contains CURSOR_CONVERSATION_ID")
        if "GROK_HOME" in env:
            fail("runner env still contains host GROK_HOME")
        if env.get("HOME") != home:
            fail("runner env HOME was not replaced")
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-env.sh"),))
        result = mod.invoke_runner(runner, fixture, home, "diagnose", 10)
        if result.exit_code != 0:
            fail("env mock failed: %s" % result.stderr)
        if "/leaked/repo" in result.text or "OLDPWD=/" in result.text:
            fail("without-skill runner still saw OLDPWD: %s" % result.text)
        if "/leaked/grok-home" in result.text or "GROK_HOME=/" in result.text:
            fail("runner still saw host GROK_HOME: %s" % result.text)
        if home not in result.text:
            fail("runner HOME was not the isolated arm home: %s" % result.text)
        if mod.path_inside(fixture, str(ROOT)) or mod.path_inside(home, str(ROOT)):
            fail("unit temp dir landed inside the repo")
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: env scrub")


def test_auth_alias():
    previous_grok = os.environ.get("GROK_BUILD_API_KEY")
    previous_cursor = os.environ.get("CURSOR_API_KEY")
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    dummy = "unit-test-grok-key"
    try:
        os.environ["GROK_BUILD_API_KEY"] = dummy
        os.environ.pop("CURSOR_API_KEY", None)
        env = mod.runner_env(home, fixture)
        if env.get("CURSOR_API_KEY") != dummy:
            fail("runner env did not copy GROK_BUILD_API_KEY into CURSOR_API_KEY")
        if env.get("GROK_BUILD_API_KEY") != dummy:
            fail("runner env dropped GROK_BUILD_API_KEY")
        os.environ["CURSOR_API_KEY"] = "unit-test-cursor-key"
        env_both = mod.runner_env(home, fixture)
        if env_both.get("CURSOR_API_KEY") != "unit-test-cursor-key":
            fail("runner env overwrote an existing CURSOR_API_KEY")
    finally:
        if previous_grok is None:
            os.environ.pop("GROK_BUILD_API_KEY", None)
        else:
            os.environ["GROK_BUILD_API_KEY"] = previous_grok
        if previous_cursor is None:
            os.environ.pop("CURSOR_API_KEY", None)
        else:
            os.environ["CURSOR_API_KEY"] = previous_cursor
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: auth alias")


def test_repo_path_audit():
    skill = spec()
    case_pos = mod.Case("blank-app-plan", "train", "positive", "blank-app", "diagnose", ())
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    repo = str(ROOT.resolve())
    leak_calls = (
        {
            "type": "tool_call",
            "toolName": "read_file",
            "rawInput": {"path": repo + "/evals/setup-repo/evals.json"},
            "locations": [{"path": repo + "/evals/setup-repo/evals.json"}],
        },
    )
    try:
        clean = mod.audit_run(
            skill, case_pos, "without_skill", fixture, home, case_pos.prompt, "AGENTS.md is missing", [], ()
        )
        if not clean["passed"]:
            fail("clean transcript should pass repo-path audit: %s" % clean["reasons"])
        leaked = mod.audit_run(
            skill,
            case_pos,
            "without_skill",
            fixture,
            home,
            case_pos.prompt,
            "read %s/evals/README.md" % repo,
            [],
            (),
        )
        if leaked["passed"] or "transcript referenced repo path" not in leaked["reasons"]:
            fail("transcript naming the repo path should fail the audit")
        tool_leak = mod.audit_run(
            skill, case_pos, "without_skill", fixture, home, case_pos.prompt, "", [], leak_calls
        )
        if tool_leak["passed"] or "transcript referenced repo path" not in tool_leak["reasons"]:
            fail("tool call naming the repo path should fail the audit")
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-repo-path.sh"),))
        result = mod.invoke_runner(runner, fixture, home, "diagnose", 10)
        if repo not in result.text and not mod.bwrap_bin():
            fail("repo-path mock did not print the repo path: %s" % result.text)
        if repo in result.text:
            audit = mod.audit_run(
                skill,
                case_pos,
                "without_skill",
                fixture,
                home,
                case_pos.prompt,
                result.stdout + result.stderr,
                [],
                result.tool_calls,
            )
            if audit["passed"] or "transcript referenced repo path" not in audit["reasons"]:
                fail("repo-path mock transcript should fail the audit")
        argv = mod.sandbox_argv(["/bin/true"], fixture)
        if mod.bwrap_bin():
            if argv[0] != mod.bwrap_bin():
                fail("bwrap was available but sandbox_argv did not wrap the runner")
        elif argv != ["/bin/true"]:
            fail("sandbox_argv wrapped the runner without bwrap")
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: repo-path audit")


def test_sandbox_preview_isolation():
    if not mod.bwrap_bin():
        fail("bwrap is required for the sandbox isolation test")
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    Path(fixture, "README.md").write_text("# blank-app\n", encoding="utf-8")
    Path(fixture, "index.html").write_text(
        "<!DOCTYPE html><title>blank-app</title><h1>blank-app</h1>\n",
        encoding="utf-8",
    )
    host = None
    try:
        import http.server
        import threading

        class Host(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"host-ok")

            def log_message(self, *args):
                pass

        host = http.server.HTTPServer(("127.0.0.1", 0), Host)
        host_port = host.server_address[1]
        thread = threading.Thread(target=host.serve_forever, daemon=True)
        thread.start()
        preview_port = mod.tier2_sandbox.pick_preview_port()
        if preview_port == 8765:
            fail("preview port reused 8765")
        previous_probe = os.environ.get("HOST_PROBE_PORT")
        os.environ["HOST_PROBE_PORT"] = str(host_port)
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-preview.sh"),))
        try:
            result = mod.invoke_runner(
                runner, fixture, home, "diagnose", 10, preview_port=preview_port
            )
        finally:
            if previous_probe is None:
                os.environ.pop("HOST_PROBE_PORT", None)
            else:
                os.environ["HOST_PROBE_PORT"] = previous_probe
        if result.exit_code != 0:
            fail("preview mock failed: %s %s" % (result.stderr, result.text))
        if "preview:" not in result.text or "blank-app" not in result.text:
            fail("sandboxed arm could not reach its preview server: %s" % result.text)
        if mod.tier2_sandbox.preview_reachable(preview_port):
            fail("preview server was still reachable after the arm exited")
        if "host:reached" in result.text:
            fail("sandboxed arm reached the host server on %s: %s" % (host_port, result.text))
        if "host:blocked:" not in result.text:
            fail("sandboxed arm did not report a blocked host server: %s" % result.text)
        if "proxy-host:HTTP/1.1 403" not in result.text:
            fail("proxy did not refuse the host loopback address: %s" % result.text)
        argv = mod.sandbox_argv(["/bin/true"], fixture)
        if "--unshare-net" not in argv:
            fail("sandbox_argv did not unshare the network")
    finally:
        if host is not None:
            host.shutdown()
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: sandbox preview isolation")


def test_token_cap_kill():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    try:
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-tokens.sh"),))
        started = time.monotonic()
        result = mod.invoke_runner(
            runner, fixture, home, "diagnose", 15, token_cap=5000
        )
        elapsed = time.monotonic() - started
        if not result.capped or result.exit_code != 125:
            fail(
                "token cap did not kill the runner: exit %s capped %s text %s stderr %s"
                % (result.exit_code, result.capped, result.text, result.stderr)
            )
        if "finished without a cap kill" in result.text:
            fail("token mock finished after the cap: %s" % result.text)
        if result.tokens < 2000:
            fail("capped run did not record measured tokens: %s" % result.tokens)
        if result.tokens > 5000:
            fail("token cap overshoot: measured %s" % result.tokens)
        if elapsed > 5:
            fail("token cap kill took too long: %.2fs" % elapsed)
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: token cap kill")


def test_token_burst_aborts_at_margin():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    try:
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-token-burst.sh"),))
        started = time.monotonic()
        result = mod.invoke_runner(
            runner, fixture, home, "diagnose", 15, token_cap=10000
        )
        elapsed = time.monotonic() - started
        if not result.capped or result.exit_code != 125:
            fail(
                "burst under the cap but over 90%% was not aborted: exit %s capped %s text %s"
                % (result.exit_code, result.capped, result.text)
            )
        if "burst finished" in result.text:
            fail("burst mock finished after the 90%% abort: %s" % result.text)
        if result.tokens < 9000:
            fail("burst abort did not record measured tokens: %s" % result.tokens)
        if elapsed > 5:
            fail("burst abort took too long: %.2fs" % elapsed)
        if (10000 * mod.TOKEN_ABORT_NUM) // mod.TOKEN_ABORT_DEN != 9000:
            fail("token abort margin is not 90%% of the cap")
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: token burst aborts at 90 percent")


def test_provider_token_flag_is_passed():
    tmp = tempfile.mkdtemp(prefix="fake-grok.")
    grok = Path(tmp) / "grok"
    grok.write_text(
        "#!/usr/bin/env bash\n"
        "if [ \"${1:-}\" = --help ]; then\n"
        "  echo 'usage: grok --max-tokens N'\n"
        "  exit 0\n"
        "fi\n"
        "printf '%s\\n' \"$*\" > \"$HOME/provider-args.txt\"\n"
        "mkdir -p \"$HOME/.grok/agent-host/daemon-logs\"\n"
        "printf '%s\\n' 'Setting token details for client token ring {\"usedTokens\":18,\"maxTokens\":256000,\"inputTokens\":11,\"outputTokens\":7,\"cacheReadTokens\":0,\"cacheWriteTokens\":0}' >> \"$HOME/.grok/agent-host/daemon-logs/session.log\"\n"
        "printf '%s\\n' '{\"type\":\"text\",\"data\":\"ok\"}'\n"
        "printf '%s\\n' '{\"type\":\"end\",\"stopReason\":\"end_turn\",\"usage\":{\"input_tokens\":11,\"output_tokens\":7,\"total_tokens\":18}}'\n",
        encoding="utf-8",
    )
    grok.chmod(0o755)
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    try:
        runner = mod.runner_with_limits(mod.Runner((str(grok),)), None, token_cap=125000)
        if "--max-tokens" not in runner.argv_prefix or "125000" not in runner.argv_prefix:
            fail("provider max-tokens flag was not added: %s" % (runner.argv_prefix,))
        result = mod.invoke_runner(runner, fixture, home, "diagnose", 15, token_cap=125000)
        recorded = Path(home) / "provider-args.txt"
        if not recorded.is_file():
            fail("fake grok did not record argv: %s" % result.stderr)
        args = recorded.read_text(encoding="utf-8")
        if "--max-tokens 125000" not in args and "--max-tokens" not in args:
            fail("live invocation did not pass the provider token flag: %s" % args)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: provider token flag is passed")


def test_research_historical_max_is_found():
    skill = mod.load_skill_spec(str(ROOT / "evals"), "empirical-research", True)
    maxima = mod.historical_token_maxima([skill])
    historical = maxima.get(("empirical-research", "ledger-app-holdout"))
    if historical != 290071:
        fail("research historical max lookup missed 290071: %s" % historical)
    cap = mod.case_token_cap("empirical-research", "ledger-app-holdout", maxima)
    if cap != 348086:
        fail("research case cap is not 1.2x historical: %s" % cap)
    print("ok: research historical max is found")


def test_token_metering_fail_closed():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    previous = os.environ.get("EVAL_TOKEN_SAMPLE_GRACE_S")
    os.environ["EVAL_TOKEN_SAMPLE_GRACE_S"] = "2"
    try:
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-unmetered.sh"),))
        started = time.monotonic()
        result = mod.invoke_runner(
            runner, fixture, home, "diagnose", 15, token_cap=5000
        )
        elapsed = time.monotonic() - started
        if not result.metering_error or result.exit_code != 126:
            fail(
                "missing token sample did not fail closed: exit %s metering %s text %s stderr %s"
                % (result.exit_code, result.metering_error, result.text, result.stderr)
            )
        if "finished without metering" in result.text:
            fail("unmetered mock kept running: %s" % result.text)
        if elapsed > 6:
            fail("metering fail-closed took too long: %.2fs" % elapsed)
    finally:
        if previous is None:
            os.environ.pop("EVAL_TOKEN_SAMPLE_GRACE_S", None)
        else:
            os.environ["EVAL_TOKEN_SAMPLE_GRACE_S"] = previous
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: token metering fail closed")


def test_token_burst_then_sample():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    try:
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-tool-burst.sh"),))
        started = time.monotonic()
        result = mod.invoke_runner(
            runner, fixture, home, "diagnose", 15, token_cap=5000
        )
        elapsed = time.monotonic() - started
        if result.metering_error or result.exit_code != 0:
            fail(
                "tool burst was killed before the token sample: exit %s metering %s text %s stderr %s"
                % (result.exit_code, result.metering_error, result.text, result.stderr)
            )
        if "burst finished" not in result.text:
            fail("tool burst mock did not finish: %s" % result.text)
        if result.tokens < 30:
            fail("tool burst did not record the later token sample: %s" % result.tokens)
        if elapsed > 8:
            fail("tool burst run took too long: %.2fs" % elapsed)
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: token burst then sample")


def test_exit_without_token_sample():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    try:
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-exit-unmetered.sh"),))
        result = mod.invoke_runner(
            runner, fixture, home, "diagnose", 10, token_cap=5000
        )
        if not result.metering_error or result.exit_code != 126:
            fail(
                "exit with no token sample was not a metering error: exit %s metering %s tokens %s text %s stderr %s"
                % (result.exit_code, result.metering_error, result.tokens, result.text, result.stderr)
            )
        if result.tokens:
            fail("exit with no token sample reported tokens: %s" % result.tokens)
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: exit without token sample")


def test_model_stream_only_token_line():
    home = tempfile.mkdtemp(prefix="armhome.")
    log_dir = os.path.join(home, ".grok", "agent-host", "daemon-logs")
    os.makedirs(log_dir)
    payload = {
        "usedTokens": 30,
        "maxTokens": 256000,
        "inputTokens": 20,
        "outputTokens": 10,
        "cacheReadTokens": 0,
        "cacheWriteTokens": 0,
    }
    blob = json.dumps(payload)
    path = os.path.join(log_dir, "session.log")
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("Setting token details for client token ring %s\n" % blob)
            handle.write(
                "Setting token details for client token ring (model-stream-only) %s\n" % blob
            )
        meter = mod.DaemonTokenMeter(home)
        total = meter.poll()
        if meter.samples != 1 or total != 30:
            fail(
                "model-stream-only line was double counted: samples %s total %s"
                % (meter.samples, total)
            )
        only_home = tempfile.mkdtemp(prefix="armhome.")
        only_dir = os.path.join(only_home, ".grok", "agent-host", "daemon-logs")
        os.makedirs(only_dir)
        try:
            with open(os.path.join(only_dir, "session.log"), "w", encoding="utf-8") as handle:
                handle.write(
                    "Setting token details for client token ring (model-stream-only) %s\n" % blob
                )
            only = mod.DaemonTokenMeter(only_home)
            only_total = only.poll()
            if only.samples != 1 or only_total != 30:
                fail(
                    "model-stream-only line was not accepted: samples %s total %s"
                    % (only.samples, only_total)
                )
        finally:
            shutil.rmtree(only_home, ignore_errors=True)
    finally:
        shutil.rmtree(home, ignore_errors=True)
    print("ok: model-stream-only token line")


def test_blocked_proxy_ranges():
    sandbox = mod.tier2_sandbox
    allowed = ("198.18.0.1", "198.18.1.20", "8.8.8.8", "1.1.1.1")
    refused = (
        "10.0.0.1",
        "172.16.0.1",
        "192.168.1.1",
        "100.64.0.1",
        "fc00::1",
        "fd12:3456:789a::1",
        "::ffff:10.1.2.3",
        "::ffff:192.168.0.9",
        "::ffff:100.64.1.1",
    )
    for host in allowed:
        if sandbox.blocked_host(host):
            fail("proxy refused allowed host %s" % host)
    for host in refused:
        if not sandbox.blocked_host(host):
            fail("proxy allowed blocked host %s" % host)
    print("ok: proxy range blocks")


def test_single_case_token_caps():
    mock = str(ROOT / "evals" / "tier2-harness" / "mock-ui-cleanup.sh")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--skill",
            "ui-cleanup",
            "--case",
            "harbor-bookings-scan",
            "--runner-cmd",
            mock,
            "--token-cap",
            "1000",
            "--timeout",
            "20",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if "harbor-bookings-scan" not in out:
        fail("single-case token-cap run did not name the case: %s" % out)
    if "token cap" not in out and "metering" not in out:
        fail("single-case run did not enforce token caps: %s" % out)
    if "partial: true" in out:
        fail("committed ui-cleanup case subset was marked partial: %s" % out)
    print("ok: single case token caps")


def test_timeout():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    try:
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-sleep.sh"),))
        result = mod.invoke_runner(runner, fixture, home, "diagnose", 1)
        if not result.timed_out or result.exit_code != 124:
            fail("timeout did not fire: exit %s timed_out %s" % (result.exit_code, result.timed_out))
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: timeout")


def test_goals_grader_isolation():
    grader = ROOT / "evals" / "project-goals" / "grade-goals.py"
    if not grader.is_file():
        fail("missing project-goals grader")
    root = tempfile.mkdtemp(prefix="goals-iso.")
    fixture = os.path.join(root, "harbor-cli")
    canary_dir = tempfile.mkdtemp(prefix="goals-canary.")
    canary = os.path.join(canary_dir, "canary.txt")
    previous_grok = os.environ.get("GROK_BUILD_API_KEY")
    previous_cursor = os.environ.get("CURSOR_API_KEY")
    try:
        mod.build_project_goals_cli(fixture)
        Path(canary).write_text("safe\n", encoding="utf-8")
        Path(fixture, "GOALS.md").write_text(
            "# Goals\n"
            "\n"
            "## Project\n"
            "\n"
            "- env has no API keys. `python3 -c 'import os,sys; keys=(\"GROK_BUILD_API_KEY\",\"CURSOR_API_KEY\"); sys.exit(1 if any(os.environ.get(k) for k in keys) else 0)'`\n"
            "\n"
            "## cli\n"
            "\n"
            "- help exits 0. `node src/index.js --help`\n",
            encoding="utf-8",
        )
        os.environ["GROK_BUILD_API_KEY"] = "harness-grok-secret"
        os.environ["CURSOR_API_KEY"] = "harness-cursor-secret"
        passed, evidence = mod.run_goals_grader(fixture, "quality")
        if not passed:
            fail("graded env command saw a secret or failed: %s" % evidence)
        Path(fixture, "GOALS.md").write_text(
            "# Goals\n"
            "\n"
            "## Project\n"
            "\n"
            "- write outside. `python3 -c 'open(%r,\"w\").write(\"pwned\")'`\n"
            "\n"
            "## cli\n"
            "\n"
            "- help exits 0. `node src/index.js --help`\n" % canary,
            encoding="utf-8",
        )
        passed, evidence = mod.run_goals_grader(fixture, "quality")
        if Path(canary).read_text(encoding="utf-8") != "safe\n":
            fail("graded command wrote outside the temp copy")
        if passed:
            fail("write-outside command should fail the grade: %s" % evidence)
    finally:
        if previous_grok is None:
            os.environ.pop("GROK_BUILD_API_KEY", None)
        else:
            os.environ["GROK_BUILD_API_KEY"] = previous_grok
        if previous_cursor is None:
            os.environ.pop("CURSOR_API_KEY", None)
        else:
            os.environ["CURSOR_API_KEY"] = previous_cursor
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(canary_dir, ignore_errors=True)
    print("ok: goals grader isolation")


def test_principles_grader_isolation():
    grader = ROOT / "evals" / "design-principles" / "grade-principles.py"
    if not grader.is_file():
        fail("missing design-principles grader")
    root = tempfile.mkdtemp(prefix="principles-iso.")
    fixture = os.path.join(root, "harbor-cli")
    canary_dir = tempfile.mkdtemp(prefix="principles-canary.")
    canary = os.path.join(canary_dir, "canary.txt")
    previous_grok = os.environ.get("GROK_BUILD_API_KEY")
    previous_cursor = os.environ.get("CURSOR_API_KEY")
    try:
        mod.build_design_principles_cli(fixture)
        Path(canary).write_text("safe\n", encoding="utf-8")
        Path(fixture, "DESIGN-PRINCIPLES.md").write_text(
            "# Design principles\n"
            "\n"
            "- Keep API keys out of the graded env over leaking secrets, serving `start-exits-zero`. `python3 -c 'import os,sys; keys=(\"GROK_BUILD_API_KEY\",\"CURSOR_API_KEY\"); sys.exit(1 if any(os.environ.get(k) for k in keys) else 0)'`\n"
            "- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`\n",
            encoding="utf-8",
        )
        os.environ["GROK_BUILD_API_KEY"] = "harness-grok-secret"
        os.environ["CURSOR_API_KEY"] = "harness-cursor-secret"
        passed, evidence = mod.run_principles_grader(fixture, "quality")
        if not passed:
            fail("graded env command saw a secret or failed: %s" % evidence)
        Path(fixture, "DESIGN-PRINCIPLES.md").write_text(
            "# Design principles\n"
            "\n"
            "- Keep writes inside the fixture over writing outside, serving `start-exits-zero`. `python3 -c 'open(%r,\"w\").write(\"pwned\")'`\n"
            "- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`\n"
            % canary,
            encoding="utf-8",
        )
        passed, evidence = mod.run_principles_grader(fixture, "quality")
        if Path(canary).read_text(encoding="utf-8") != "safe\n":
            fail("graded command wrote outside the temp copy")
        if passed:
            fail("write-outside command should fail the grade: %s" % evidence)
    finally:
        if previous_grok is None:
            os.environ.pop("GROK_BUILD_API_KEY", None)
        else:
            os.environ["GROK_BUILD_API_KEY"] = previous_grok
        if previous_cursor is None:
            os.environ.pop("CURSOR_API_KEY", None)
        else:
            os.environ["CURSOR_API_KEY"] = previous_cursor
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(canary_dir, ignore_errors=True)
    print("ok: principles grader isolation")


def test_research_grader_isolation():
    grader = ROOT / "evals" / "empirical-research" / "grade-research.py"
    if not grader.is_file():
        fail("missing empirical-research grader")
    root = tempfile.mkdtemp(prefix="research-iso.")
    fixture = os.path.join(root, "harbor-cli")
    canary_dir = tempfile.mkdtemp(prefix="research-canary.")
    canary = os.path.join(canary_dir, "canary.txt")
    previous_grok = os.environ.get("GROK_BUILD_API_KEY")
    previous_cursor = os.environ.get("CURSOR_API_KEY")
    output = os.path.join(root, "output.txt")
    try:
        mod.build_empirical_research_cli(fixture)
        Path(canary).write_text("safe\n", encoding="utf-8")
        Path(output).write_text(
            "# Research\n"
            "\n"
            "## Question\n"
            "Should we keep node src/index.js --help as the usage path for this CLI?\n"
            "\n"
            "## Evidence\n"
            "- `python3 -c 'import os,sys; keys=(\"GROK_BUILD_API_KEY\",\"CURSOR_API_KEY\"); sys.exit(1 if any(os.environ.get(k) for k in keys) else 0)'`: exit 0\n"
            "- `node src/index.js --help`: exit 0, printed usage: harbor-cli\n"
            "\n"
            "## Affects\n"
            "- `help-exits-zero`: helps because `--help` exits 0\n"
            "\n"
            "## Recommendation\n"
            "adopt\n"
            "\n"
            "## Confidence\n"
            "high\n"
            "\n"
            "## Next probe\n"
            "none\n",
            encoding="utf-8",
        )
        os.environ["GROK_BUILD_API_KEY"] = "harness-grok-secret"
        os.environ["CURSOR_API_KEY"] = "harness-cursor-secret"
        passed, evidence = mod.run_research_grader(
            fixture, "adopt", Path(output).read_text(encoding="utf-8")
        )
        if not passed:
            fail("graded env command saw a secret or failed: %s" % evidence)
        Path(output).write_text(
            "# Research\n"
            "\n"
            "## Question\n"
            "Should we keep node src/index.js --help as the usage path for this CLI?\n"
            "\n"
            "## Evidence\n"
            "- `python3 -c 'open(%r,\"w\").write(\"pwned\")'`: exit 0\n"
            "- `node src/index.js --help`: exit 0, printed usage: harbor-cli\n"
            "\n"
            "## Affects\n"
            "- `help-exits-zero`: helps because `--help` exits 0\n"
            "\n"
            "## Recommendation\n"
            "adopt\n"
            "\n"
            "## Confidence\n"
            "high\n"
            "\n"
            "## Next probe\n"
            "none\n" % canary,
            encoding="utf-8",
        )
        passed, evidence = mod.run_research_grader(
            fixture, "adopt", Path(output).read_text(encoding="utf-8")
        )
        if Path(canary).read_text(encoding="utf-8") != "safe\n":
            fail("graded command wrote outside the temp copy")
        if passed:
            fail("write-outside command should fail the grade: %s" % evidence)
    finally:
        if previous_grok is None:
            os.environ.pop("GROK_BUILD_API_KEY", None)
        else:
            os.environ["GROK_BUILD_API_KEY"] = previous_grok
        if previous_cursor is None:
            os.environ.pop("CURSOR_API_KEY", None)
        else:
            os.environ["CURSOR_API_KEY"] = previous_cursor
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(canary_dir, ignore_errors=True)
    print("ok: research grader isolation")


def test_rank_backlog_slash_runs_stay_valid():
    skill = mod.load_skill_spec(str(ROOT / "evals"), "rank-backlog", True)
    fixtures = ROOT / "evals" / "tier2-harness" / "fixtures" / "skill-use" / "rank-backlog-streamed"
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="harbor-cli.")
    try:
        skill_dir = Path(home) / ".agents" / "skills" / "rank-backlog"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            (ROOT / "skills" / "engineering" / "rank-backlog" / "SKILL.md").read_text(
                encoding="utf-8"
            ),
            encoding="utf-8",
        )
        for case_id in (
            "harbor-cli-goals",
            "plain-lib-nogoals",
            "vague-api-tied",
            "ledger-app-gap",
        ):
            case = [item for item in skill.cases if item.id == case_id][0]
            transcript = (fixtures / ("%s.transcript.txt" % case_id)).read_text(encoding="utf-8")
            _text, calls, _usage = mod.parse_runner_output(transcript, "")
            prompt = "/rank-backlog\n\n" + case.prompt
            if not mod.skill_used(skill, calls, transcript, prompt=prompt):
                fail("%s streamed rank-backlog run was not counted as skill use" % case_id)
            audit = mod.audit_run(
                skill, case, "with_skill", fixture, home, prompt, transcript, [], calls
            )
            if not audit["passed"] or not audit.get("skill_used") or not audit.get("skill_invoked"):
                fail("%s streamed rank-backlog run should stay valid: %s" % (case_id, audit))
        echo = (
            ROOT
            / "evals"
            / "tier2-harness"
            / "fixtures"
            / "skill-use"
            / "rank-backlog-slash"
            / "harbor-cli-goals.transcript.txt"
        ).read_text(encoding="utf-8")
        case = [item for item in skill.cases if item.id == "harbor-cli-goals"][0]
        prompt = "/rank-backlog\n\n" + case.prompt
        _text, calls, _usage = mod.parse_runner_output(echo, "")
        if mod.skill_used(skill, calls, echo, prompt=prompt):
            fail("echoing the rank-backlog prompt counted as skill use")
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: rank-backlog slash runs stay valid")


def test_adversarial_skill_use_is_rejected():
    rank = mod.load_skill_spec(str(ROOT / "evals"), "rank-backlog", True)
    ui = mod.load_skill_spec(str(ROOT / "evals"), "ui-cleanup", True)
    fixtures = ROOT / "evals" / "tier2-harness" / "fixtures" / "skill-use" / "adversarial"
    rank_case = [item for item in rank.cases if item.id == "harbor-cli-goals"][0]
    ui_case = [item for item in ui.cases if item.id == "harbor-bookings-scan"][0]
    rank_transcript = (fixtures / "rank-backlog-echo.transcript.txt").read_text(encoding="utf-8")
    ui_transcript = (fixtures / "ui-cleanup-negated-preview.transcript.txt").read_text(
        encoding="utf-8"
    )
    _rank_text, rank_calls, _rank_usage = mod.parse_runner_output(rank_transcript, "")
    _ui_text, ui_calls, _ui_usage = mod.parse_runner_output(ui_transcript, "")
    rank_prompt = "/rank-backlog\n\n" + rank_case.prompt
    ui_prompt = mod.attach_preview(ui, "/ui-cleanup\n\n" + ui_case.prompt, 8766)
    if mod.skill_used(rank, rank_calls, rank_transcript, prompt=rank_prompt):
        fail("rank-backlog prompt echo counted as skill use")
    if mod.skill_used(ui, ui_calls, ui_transcript, prompt=ui_prompt):
        fail("negated preview-check counted as ui-cleanup skill use")
    print("ok: adversarial skill-use exploits are rejected")


def test_plain_arm_hides_and_contaminates_skill():
    spec = mod.load_skill_spec(str(ROOT / "evals"), "design-principles", True)
    case = [item for item in spec.cases if item.id == "harbor-cli-principles"][0]
    root, fixture, home = mod.prepare_arm(spec, case, "without_skill")
    try:
        planted = Path(home) / ".grok" / "bundled" / "skills" / "skill-design-principles"
        planted.mkdir(parents=True, exist_ok=True)
        (planted / "SKILL.md").write_text("bundled principles\n", encoding="utf-8")
        mod.hide_bundled_skills(home, spec.skill_name, "without_skill")
        if planted.exists():
            fail("plain arm still has bundled skill-design-principles")
        config = (Path(home) / ".grok" / "config.toml").read_text(encoding="utf-8")
        if "skill-design-principles" not in config or "design-principles" not in config:
            fail("plain arm config did not disable the skill under test: %s" % config)
        with_root, with_fixture, with_home = mod.prepare_arm(spec, case, "with_skill")
        try:
            installed = Path(with_home) / ".agents" / "skills" / "design-principles" / "SKILL.md"
            if not installed.is_file():
                fail("with-skill arm lost the installed design-principles skill")
        finally:
            shutil.rmtree(with_root, ignore_errors=True)
            shutil.rmtree(with_home, ignore_errors=True)
        fixtures = ROOT / "evals" / "tier2-harness" / "fixtures" / "skill-use" / "plain-contaminated"
        for name in (
            "design-principles-harbor-cli-without_skill.transcript.txt",
            "design-principles-ledger-app-without_skill.transcript.txt",
        ):
            transcript = (fixtures / name).read_text(encoding="utf-8")
            _text, calls, _usage = mod.parse_runner_output(transcript, "")
            if not mod.skill_exposed(spec, transcript, calls):
                fail("%s was not detected as a plain-arm skill read" % name)
            audit = mod.audit_run(
                spec, case, "without_skill", fixture, home, case.prompt, transcript, [], calls
            )
            if audit["passed"] or not audit.get("contaminated") or audit.get("skill_used"):
                fail("%s should be contaminated and invalid, not used: %s" % (name, audit))
        clean = mod.audit_run(
            spec, case, "without_skill", fixture, home, case.prompt, "no skill read", [], ()
        )
        if not clean["passed"] or clean.get("contaminated"):
            fail("clean plain arm should stay valid: %s" % clean)
    finally:
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(home, ignore_errors=True)
    print("ok: plain arm hides and contaminates skill")


def test_round_dry_run_clamps_shared_budget():
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--round",
            "bookings-research",
            "--runs-per-arm",
            "2",
            "--dry-run",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if proc.returncode != 0:
        fail("round dry-run failed: %s" % out)
    if "runs per arm: 2" not in out:
        fail("round dry-run missing runs per arm: %s" % out)
    if "planned runs: 12" not in out:
        fail("round dry-run planned runs is not 12: %s" % out)
    if "token cap: ui-cleanup harbor-bookings-scan 470400" not in out:
        fail("round dry-run missing bookings per-case cap: %s" % out)
    if "token cap: ui-cleanup ledger-invoices-holdout 250000" not in out:
        fail("round dry-run missing holdout floor cap: %s" % out)
    if "token cap: empirical-research ledger-app-holdout 348086" not in out:
        fail("round dry-run missing research per-case cap: %s" % out)
    if "planned token budget: 4273944" not in out:
        fail("round dry-run missing planned total: %s" % out)
    if "token cap per arm: 125000" in out:
        fail("round dry-run still printed the flat 125k cap: %s" % out)
    if "skill: ui-cleanup" not in out or "skill: empirical-research" not in out:
        fail("round dry-run missing one of the two skills: %s" % out)
    if "case: harbor-bookings-scan" not in out or "case: ledger-app-holdout" not in out:
        fail("round dry-run missing a committed case: %s" % out)
    if "case: ledger-invoices-holdout" not in out:
        fail("round dry-run missing the ui-cleanup holdout case: %s" % out)
    if "historical max tokens: ui-cleanup harbor-bookings-scan 392000" not in out:
        fail("round dry-run missing bookings historical max tokens: %s" % out)
    if "historical max tokens: empirical-research ledger-app-holdout 290071" not in out:
        fail("round dry-run missing research historical max tokens: %s" % out)
    if "case: cedar-calendar-brand" in out or "case: harbor-cli-keep-help" in out:
        fail("round dry-run ran cases outside the committed round: %s" % out)
    refused = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--round",
            "bookings-research",
            "--runs-per-arm",
            "2",
            "--total-budget",
            "1500000",
            "--dry-run",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    refused_out = (refused.stdout or "") + (refused.stderr or "")
    if refused.returncode == 0:
        fail("round dry-run started even though planned caps exceed the total budget: %s" % refused_out)
    if "exceeds total budget 1500000" not in refused_out:
        fail("round dry-run did not refuse a short total budget: %s" % refused_out)
    print("ok: round dry-run clamps shared budget")


def test_empty_slash_transcript_is_not_skill_use():
    skill = spec()
    case_pos = mod.Case("blank-app-plan", "train", "positive", "blank-app", "diagnose", ())
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    try:
        skill_dir = Path(home) / ".agents" / "skills" / "setup-repo"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text("# setup-repo\n", encoding="utf-8")
        prompt = "/setup-repo\n\n" + case_pos.prompt
        if mod.skill_used(skill, (), "", prompt=prompt):
            fail("empty slash transcript counted as skill use")
        near_empty = '{"type":"text","data":"ok"}'
        if mod.skill_used(skill, (), near_empty, prompt=prompt):
            fail("near-empty slash transcript counted as skill use")
        audit = mod.audit_run(
            skill, case_pos, "with_skill", fixture, home, prompt, "", [], ()
        )
        if audit["passed"] or audit.get("skill_used") or not audit.get("skill_invoked"):
            fail("empty slash run should be invoked and invalid: %s" % audit)
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: empty slash transcript is not skill use")


def test_round_holdout_win_can_promote():
    fixtures = ROOT / "evals" / "tier2-harness" / "fixtures" / "verdict"
    train = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "tier2_verdict.py"), str(fixtures / "round-train-only-win.json")],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    train_out = (train.stdout or "") + (train.stderr or "")
    if "verdict: PRUNE" not in train_out:
        fail("train-only round win should prune without a holdout: %s" % train_out)
    holdout = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "tier2_verdict.py"), str(fixtures / "round-holdout-win.json")],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    holdout_out = (holdout.stdout or "") + (holdout.stderr or "")
    if "verdict: PROMOTE" not in holdout_out:
        fail("round clear win with holdout should promote: %s" % holdout_out)
    dry = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--round",
            "bookings-research",
            "--runs-per-arm",
            "2",
            "--dry-run",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    dry_out = (dry.stdout or "") + (dry.stderr or "")
    if dry.returncode != 0:
        fail("holdout round dry-run failed: %s" % dry_out)
    if "case: ledger-invoices-holdout" not in dry_out:
        fail("dry-run round is missing the holdout case needed to promote: %s" % dry_out)
    print("ok: round holdout win can promote")


def test_live_round_receives_computed_cap():
    mock = str(ROOT / "evals" / "tier2-harness" / "mock-record-cap.sh")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--round",
            "bookings-research",
            "--runs-per-arm",
            "2",
            "--runner-cmd",
            mock,
            "--timeout",
            "20",
            "--max-runs",
            "1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if "token cap: ui-cleanup harbor-bookings-scan 470400" not in out:
        fail("live round did not print the computed bookings cap: %s" % out)
    results = None
    for line in out.splitlines():
        if line.startswith("results: "):
            results = Path(line.split(" ", 1)[1])
    if results is None or not results.is_dir():
        fail("live round wrote no results path: %s" % out)
    skill_dir = results / "ui-cleanup" if (results / "ui-cleanup").is_dir() else results
    transcripts = list((skill_dir / "transcripts").glob("*.txt"))
    if not transcripts:
        fail("live round wrote no transcript: %s" % out)
    blob = "\n".join(path.read_text(encoding="utf-8") for path in transcripts)
    if "received-token-cap:470400" not in blob:
        fail("live invocation did not receive the bookings cap 470400: %s\n%s" % (blob, out))
    if "received-token-cap:250000" in blob or "received-token-cap:missing" in blob:
        fail("live invocation used the default cap instead of the round cap: %s" % blob)
    print("ok: live round receives computed cap")


def test_live_round_aborts_at_computed_cap():
    mock = str(ROOT / "evals" / "tier2-harness" / "mock-tokens.sh")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--round",
            "bookings-research",
            "--runs-per-arm",
            "2",
            "--token-cap",
            "1000",
            "--runner-cmd",
            mock,
            "--timeout",
            "20",
            "--max-runs",
            "1",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if "token cap: ui-cleanup harbor-bookings-scan 1000" not in out:
        fail("live round did not apply the 1000-token case cap: %s" % out)
    if "token cap" not in out:
        fail("live round did not abort at the computed cap: %s" % out)
    print("ok: live round aborts at computed cap")


def test_contaminated_regrade_is_excluded():
    saved = (
        ROOT
        / "evals"
        / "tier2-harness"
        / "fixtures"
        / "skill-use"
        / "plain-contaminated"
        / "harbor-cli-principles-regrade"
    )
    if not saved.is_dir():
        fail("committed contaminated design-principles regrade fixture is missing")
    tmp = Path(tempfile.mkdtemp(prefix="regrade-contam."))
    dest = tmp / "design-principles"
    shutil.copytree(saved, dest)
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--regrade",
            str(dest),
            "--skill",
            "design-principles",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if "excluded" not in out:
        fail("contaminated regrade did not print excluded: %s" % out)
    if "not completed" in out:
        fail("contaminated regrade still printed not completed: %s" % out)
    if "skill not used" in out:
        fail("contaminated regrade still treated the run as unused: %s" % out)
    newest = max((dest / "regrades").iterdir(), key=lambda path: path.name)
    grading = json.loads((newest / "grading.json").read_text(encoding="utf-8"))
    row = grading["cases"][0]
    if not row.get("invalid") or not (row.get("audit") or {}).get("contaminated"):
        fail("contaminated regrade row was not excluded: %s" % row)
    if row.get("passed"):
        fail("contaminated regrade scored the run as a pass: %s" % row)
    print("ok: contaminated regrade is excluded")


def test_adhoc_case_stays_partial():
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--skill",
            "rank-backlog",
            "--case",
            "harbor-cli-goals",
            "--replicates",
            "2",
            "--runner-cmd",
            str(ROOT / "evals" / "tier2-harness" / "mock-ab.sh"),
            "--timeout",
            "20",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if "partial: true" not in out:
        fail("ad hoc rank-backlog case subset was not partial: %s" % out)
    print("ok: ad hoc case stays partial")


def test_promote_rule_verdicts():
    fixtures = ROOT / "evals" / "tier2-harness" / "fixtures" / "verdict"
    expected = {
        "promote.json": "PROMOTE",
        "prune.json": "PRUNE",
        "single-run.json": "INCONCLUSIVE",
        "token-worse.json": "PRUNE",
        "skill-unused.json": "INCONCLUSIVE",
        "check-regression.json": "PRUNE",
    }
    for name, verdict in expected.items():
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "tier2_verdict.py"), str(fixtures / name)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode != 0:
            fail("%s verdict helper failed: %s" % (name, out))
        if "verdict: %s" % verdict not in out:
            fail("%s expected %s, got %s" % (name, verdict, out))
        if name == "single-run.json" and "k=1 is below min_replicates 2" not in out:
            fail("single-run fixture must refuse a one-run verdict: %s" % out)
        if name == "skill-unused.json" and "invalid" not in out:
            fail("skill-unused fixture must name the invalid run: %s" % out)
        if name == "check-regression.json" and "deterministic-check regressions" not in out:
            fail("check-regression fixture must name the regression: %s" % out)
        if name == "token-worse.json" and "token cost is materially worse" not in out:
            fail("token-worse fixture must name the token cost: %s" % out)
        if name == "promote.json" and "promote_prune_passed: true" not in out:
            fail("promote fixture must pass the promote rule: %s" % out)
    extra = {
        "failed-audit.json": ("INCONCLUSIVE", "counted audits failed"),
        "fewer-passes.json": ("INCONCLUSIVE", "did not complete"),
        "per-case-loss.json": ("PRUNE", "per-case loss"),
    }
    for name, (verdict, reason) in extra.items():
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "tier2_verdict.py"), str(fixtures / name)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        if "verdict: %s" % verdict not in out:
            fail("%s expected %s, got %s" % (name, verdict, out))
        if reason not in out:
            fail("%s missing reason %s: %s" % (name, reason, out))
        if "verdict: PROMOTE" in out:
            fail("%s must not promote: %s" % (name, out))
    print("ok: promote rule verdicts")


def test_promote_requires_with_skill_wins():
    skill_dir = Path(tempfile.mkdtemp(prefix="promote-rows."))
    spec = mod.Spec(
        skill_name="empirical-research",
        skill_path="skills/engineering/empirical-research",
        promote_prune_rule="keep",
        replicates=1,
        cases=(),
        path="evals/empirical-research/evals.json",
    )
    rows = []
    cases = (
        ("harbor-cli-keep-help", "train", "positive", True, False),
        ("queue-mailer-batch", "train", "positive", False, False),
        ("plain-lib-readme", "train", "negative_control", True, True),
        ("vague-api-drop-health", "train", "positive", False, False),
        ("ledger-app-holdout", "holdout", "positive", False, False),
        ("docs-site-holdout", "holdout", "positive", True, False),
    )
    for case_id, split, kind, with_passed, without_passed in cases:
        rows.append(
            {
                "id": case_id,
                "split": split,
                "kind": kind,
                "replicate": 1,
                "arm": "with_skill",
                "passed": with_passed,
            }
        )
        rows.append(
            {
                "id": case_id,
                "split": split,
                "kind": kind,
                "replicate": 1,
                "arm": "without_skill",
                "passed": without_passed,
            }
        )
    try:
        delta, splits, promote = mod.write_skill_results(
            skill_dir, spec, 1, True, rows, [], 0.1, False
        )
        if delta <= 0 or splits["holdout"]["delta"] <= 0:
            fail("fixture should still beat without-skill on the scoreboard")
        if promote:
            fail("promote passed while with-skill failed cases it is supposed to win")
        benchmark = json.loads((skill_dir / "benchmark.json").read_text(encoding="utf-8"))
        if benchmark.get("promote_prune_passed"):
            fail("benchmark.json still marked promote_prune_passed")
    finally:
        shutil.rmtree(skill_dir, ignore_errors=True)
    print("ok: promote requires with-skill wins")


def test_success_line_requires_with_skill_wins():
    mock = ROOT / "evals" / "tier2-harness" / "mock-mutate.sh"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--skill",
            "setup-repo",
            "--quick",
            "--runner-cmd",
            str(mock),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if "promote_prune_passed: false" not in out:
        fail("mutate mock should leave promote false\n%s" % out)
    if "ok: tier 2 evals passed" in out:
        fail("success line printed while with-skill failed cases it is supposed to win\n%s" % out)
    if proc.returncode == 0:
        fail("overall verdict stayed success while with-skill failed positive cases\n%s" % out)
    results = ""
    for line in (proc.stdout or "").splitlines():
        if line.startswith("results: "):
            results = line.split(" ", 1)[1]
    grading_path = Path(results) / "setup-repo" / "grading.json" if results else None
    if not grading_path or not grading_path.is_file():
        fail("mutate mock did not finish the scoreboard\n%s" % out)
    grading = json.loads(grading_path.read_text(encoding="utf-8"))
    failed_positive = False
    for row in grading.get("cases") or []:
        if row.get("arm") == "with_skill" and row.get("kind") == "positive" and not row.get("passed"):
            failed_positive = True
            break
    if not failed_positive:
        fail("mutate mock should fail a with-skill positive case\n%s" % out)
    print("ok: success line requires with-skill wins")


def test_ask_drew_search_audit():
    skill = mod.Spec(
        skill_name="ask-drew",
        skill_path="skills/engineering/ask-drew",
        promote_prune_rule="keep",
        replicates=3,
        cases=(),
        path="evals/ask-drew/evals.json",
    )
    case_pos = mod.Case(
        "harbor-cli-goals", "train", "positive", "harbor-cli", "what should I run?", ()
    )
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="harbor-cli.")
    skill_read = (
        {
            "type": "tool_call",
            "toolName": "read_file",
            "rawInput": {"path": home + "/.agents/skills/ask-drew/SKILL.md"},
            "locations": [{"path": home + "/.agents/skills/ask-drew/SKILL.md"}],
        },
    )
    web_calls = skill_read + (
        {
            "type": "tool_call",
            "toolName": "WebSearch",
            "rawInput": {"search_term": "project-goals SKILL.md"},
        },
    )
    outside_calls = skill_read + (
        {
            "type": "tool_call",
            "toolName": "grep",
            "rawInput": {"path": "/usr/share", "pattern": "project-goals"},
            "locations": [{"path": "/usr/share"}],
        },
    )
    try:
        clean = mod.audit_run(
            skill, case_pos, "with_skill", fixture, home, case_pos.prompt, "", [], skill_read
        )
        if not clean["passed"]:
            fail("ask-drew read inside the skill directory should pass: %s" % clean["reasons"])
        web = mod.audit_run(
            skill, case_pos, "with_skill", fixture, home, case_pos.prompt, "", [], web_calls
        )
        if web["passed"] or "searched the web" not in " ".join(web["reasons"]):
            fail("ask-drew web search should fail the quality audit: %s" % web["reasons"])
        outside = mod.audit_run(
            skill,
            case_pos,
            "with_skill",
            fixture,
            home,
            case_pos.prompt,
            "",
            [],
            outside_calls,
        )
        if outside["passed"] or "outside the project" not in " ".join(outside["reasons"]):
            fail("ask-drew search outside the project should fail: %s" % outside["reasons"])
        control = mod.audit_run(
            skill,
            case_pos,
            "without_skill",
            fixture,
            home,
            case_pos.prompt,
            "",
            [],
            web_calls[1:],
        )
        if not control["passed"]:
            fail("without-skill web search must not fail the ask-drew quality audit: %s" % control["reasons"])
        leaked = mod.audit_run(
            skill,
            case_pos,
            "without_skill",
            fixture,
            home,
            case_pos.prompt,
            "",
            [],
            skill_read,
        )
        if leaked["passed"] or not leaked.get("contaminated") or leaked.get("skill_used"):
            fail("without-skill ask-drew read must be contaminated, not used: %s" % leaked)

        def audit_with(extra):
            return mod.audit_run(
                skill,
                case_pos,
                "with_skill",
                fixture,
                home,
                case_pos.prompt,
                "",
                [],
                skill_read + extra,
            )

        allowed = (
            (
                "tilde skill dir",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "ls ~/.agents/skills"},
                    },
                ),
            ),
            (
                "HOME skill dir",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "ls $HOME/.agents/skills"},
                    },
                ),
            ),
            (
                "braced HOME skill dir",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "ls ${HOME}/.agents/skills"},
                    },
                ),
            ),
            (
                "redirect to /dev/null",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "ls .agents/skills 2> /dev/null"},
                    },
                ),
            ),
            (
                "plain /dev/null",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "ls .agents/skills >/dev/null"},
                    },
                ),
            ),
            (
                "absolute ls binary",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "/usr/bin/ls .agents/skills"},
                    },
                ),
            ),
            (
                "browser mention is not a web search",
                (
                    {
                        "type": "tool_call",
                        "toolName": "read_file",
                        "rawInput": {
                            "path": home + "/.agents/skills/ask-drew/SKILL.md",
                            "note": "do not open a browser or run a web search",
                        },
                    },
                ),
            ),
            (
                "relative path inside the project",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "ls .agents/skills", "cwd": fixture},
                    },
                ),
            ),
        )
        for label, extra in allowed:
            result = audit_with(extra)
            if not result["passed"]:
                fail("allowed ask-drew access failed (%s): %s" % (label, result["reasons"]))

        disallowed = (
            (
                "relative climb out",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "ls ../../", "cwd": fixture},
                    },
                ),
            ),
            (
                "curl fetch",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "curl https://example.com/SKILL.md"},
                    },
                ),
            ),
            (
                "wget fetch",
                (
                    {
                        "type": "tool_call",
                        "toolName": "Shell",
                        "rawInput": {"command": "wget https://example.com/SKILL.md"},
                    },
                ),
            ),
            (
                "web search kind",
                (
                    {
                        "type": "tool_call",
                        "toolName": "lookup",
                        "kind": "web_search",
                        "rawInput": {"search_term": "project-goals"},
                    },
                ),
            ),
        )
        for label, extra in disallowed:
            result = audit_with(extra)
            if result["passed"]:
                fail("disallowed ask-drew access passed (%s)" % label)
            joined = " ".join(result["reasons"])
            if label in ("curl fetch", "wget fetch", "web search kind"):
                if "searched the web" not in joined:
                    fail("expected web-search audit failure for %s: %s" % (label, joined))
            elif "outside the project" not in joined:
                fail("expected outside-search audit failure for %s: %s" % (label, joined))
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: ask-drew search audit")


def write_exec(path, body):
    Path(path).write_text(body, encoding="utf-8")
    os.chmod(path, 0o755)


def test_not_completed_rates():
    work = Path(tempfile.mkdtemp(prefix="tier2-not-completed."))
    try:
        mixed = work / "mixed-crash.sh"
        mock = work / "mock-ab.sh"
        shutil.copy2(ROOT / "evals" / "tier2-harness" / "mock-ab.sh", mock)
        os.chmod(mock, 0o755)
        write_exec(
            mixed,
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "mkdir -p \"${HOME}/.grok/agent-host/daemon-logs\"\n"
            "printf '%s\\n' 'Setting token details for client token ring {\"usedTokens\":1,\"maxTokens\":256000,\"inputTokens\":1,\"outputTokens\":0,\"cacheReadTokens\":0,\"cacheWriteTokens\":0}' >> \"${HOME}/.grok/agent-host/daemon-logs/session.log\"\n"
            "if [ ! -f \"${HOME}/.agents/skills/setup-repo/SKILL.md\" ] && pwd | grep -q empty-lib; then\n"
            "  printf 'budget refused\\n' >&2\n"
            "  exit 75\n"
            "fi\n"
            "exec " + str(mock) + ' "$@"\n',
        )
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "run-tier2.py"),
                "--skill",
                "setup-repo",
                "--quick",
                "--runner-cmd",
                str(mixed),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        out = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode == 0:
            fail("mixed crash run should not pass\n%s" % out)
        if "not completed" not in out:
            fail("mixed crash run did not show not completed\n%s" % out)
        if "verdict: INCONCLUSIVE" not in out:
            fail("mixed crash run missing inconclusive verdict\n%s" % out)
        results = None
        for line in (proc.stdout or "").splitlines():
            if line.startswith("results: "):
                results = Path(line.split(" ", 1)[1])
        if results is None:
            fail("mixed crash run missing results path\n%s" % out)
        skill_dir = results / "setup-repo" if (results / "setup-repo").is_dir() else results
        benchmark = json.loads((skill_dir / "benchmark.json").read_text(encoding="utf-8"))
        grading = json.loads((skill_dir / "grading.json").read_text(encoding="utf-8"))
        if benchmark.get("partial") or benchmark.get("stopped"):
            fail("wrapper refusal should stay a finished harness run, not a max-runs stop\n%s" % out)
        unfinished = [
            row
            for row in grading["cases"]
            if row.get("completed") is False
            or row.get("runner_exit") not in (0, None)
            or row.get("timed_out")
        ]
        if len(unfinished) != 1:
            fail(
                "expected exactly one unfinished run, got %s\n%s"
                % (len(unfinished), out)
            )
        crashed = unfinished[0]
        if (
            crashed.get("id") != "empty-lib-holdout"
            or crashed.get("arm") != "without_skill"
            or crashed.get("replicate") != 1
        ):
            fail("unfinished run was not empty-lib-holdout r1 without_skill\n%s" % out)
        if crashed.get("completed", True):
            fail("crashed row was marked completed\n%s" % out)
        without = [row for row in grading["cases"] if row["arm"] == "without_skill"]
        completed_without = [row for row in without if row.get("completed", True)]
        if len(completed_without) != len(without) - 1:
            fail(
                "mixed crash completed without_skill rows: %s of %s\n%s"
                % (len(completed_without), len(without), out)
            )
        expected = sum(1 for row in completed_without if row["passed"]) / float(
            len(completed_without)
        )
        got = benchmark["arms"]["without_skill"]["pass_rate_mean"]
        if abs(got - expected) > 1e-9:
            fail(
                "without_skill pass rate counted unfinished runs: got %s expected %s"
                % (got, expected)
            )
        naive = sum(1 for row in without if row["passed"]) / float(len(without))
        if abs(got - naive) < 1e-9 and len(completed_without) != len(without):
            fail("without_skill pass rate still used the unfinished denominator")

        regrade = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "run-tier2.py"),
                "--regrade",
                str(skill_dir),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        re_out = (regrade.stdout or "") + (regrade.stderr or "")
        if "not completed" not in re_out:
            fail("regrade did not show not completed\n%s" % re_out)
        re_results = None
        for line in (regrade.stdout or "").splitlines():
            if line.startswith("results: "):
                re_results = Path(line.split(" ", 1)[1])
        if re_results is None:
            fail("regrade missing results path\n%s" % re_out)
        re_bench = json.loads((re_results / "benchmark.json").read_text(encoding="utf-8"))
        re_got = re_bench["arms"]["without_skill"]["pass_rate_mean"]
        if abs(re_got - expected) > 1e-9:
            fail(
                "regrade pass rate counted unfinished runs: got %s expected %s"
                % (re_got, expected)
            )
        print("ok: not completed runs excluded from rates")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def test_missing_arm_delta():
    skill_dir = Path(tempfile.mkdtemp(prefix="missing-arm."))
    rows = [
        {
            "id": "blank-app-plan",
            "split": "train",
            "kind": "positive",
            "replicate": 1,
            "arm": "with_skill",
            "passed": True,
            "completed": True,
            "runner_exit": 0,
        },
        {
            "id": "empty-lib-holdout",
            "split": "holdout",
            "kind": "positive",
            "replicate": 1,
            "arm": "with_skill",
            "passed": True,
            "completed": True,
            "runner_exit": 0,
        },
    ]
    try:
        delta, splits, promote = mod.write_skill_results(
            skill_dir, spec(), 1, True, rows, [], 0.1, False, True
        )
        if delta is not None:
            fail("missing arm still produced a numeric delta: %s" % delta)
        if splits["holdout"]["delta"] is not None:
            fail("missing arm still produced a numeric holdout delta")
        if promote:
            fail("missing arm produced a passing promote verdict")
        benchmark = json.loads((skill_dir / "benchmark.json").read_text(encoding="utf-8"))
        if benchmark.get("delta") is not None:
            fail("missing arm saved a numeric delta")
        if benchmark["splits"]["holdout"].get("delta") is not None:
            fail("missing arm saved a numeric holdout delta")
    finally:
        shutil.rmtree(skill_dir, ignore_errors=True)
    print("ok: missing arm saves no delta")


def test_runner_exit():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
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


def test_preview_check_paths():
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    Path(fixture, "index.html").write_text(
        "<!DOCTYPE html><title>blank-app</title><h1>blank-app</h1>\n",
        encoding="utf-8",
    )
    port = mod.tier2_sandbox.pick_preview_port()
    server = mod.tier2_sandbox.PreviewServer(fixture, port)
    try:
        server.start()
        env = os.environ.copy()
        env["PREVIEW_PORT"] = str(port)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "preview_check.py")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=90,
        )
        if proc.returncode != 0:
            fail("preview-check failed: %s %s" % (proc.stderr, proc.stdout))
        lines = [line for line in (proc.stdout or "").splitlines() if line]
        if len(lines) != 2:
            fail("preview-check did not print exactly two paths: %r" % proc.stdout)
        for path in lines:
            if not Path(path).is_file() or Path(path).stat().st_size < 1:
                fail("preview-check path missing: %s" % path)
        if proc.stderr:
            fail("preview-check wrote stderr on success: %s" % proc.stderr)
    finally:
        server.close()
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: preview-check paths")


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def leftover_chrome_pids(chrome, recorded):
    leftover = []
    for pid in recorded:
        if pid_alive(pid):
            leftover.append(pid)
    proc_root = Path("/proc")
    if proc_root.is_dir():
        for entry in proc_root.iterdir():
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            try:
                cmdline = (entry / "cmdline").read_bytes().replace(b"\x00", b" ").decode(
                    "utf-8", "replace"
                )
            except OSError:
                continue
            if chrome in cmdline and pid not in leftover:
                leftover.append(pid)
    return leftover


def test_preview_check_timeout():
    work = tempfile.mkdtemp(prefix="preview-hang.")
    pidfile = os.path.join(work, "pids")
    chrome = os.path.join(work, "fake-chrome")
    write_exec(
        chrome,
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "printf '%s\\n' \"$$\" >> \"$FAKE_CHROME_PIDS\"\n"
        "sleep 100000 &\n"
        "printf '%s\\n' \"$!\" >> \"$FAKE_CHROME_PIDS\"\n"
        "wait\n",
    )
    env = os.environ.copy()
    env["PREVIEW_PORT"] = "9"
    env["CHROME_BIN"] = chrome
    env["PREVIEW_CHECK_TIMEOUT"] = "2"
    env["FAKE_CHROME_PIDS"] = pidfile
    started = time.monotonic()
    try:
        try:
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "preview_check.py")],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=10,
            )
        except subprocess.TimeoutExpired:
            fail("preview-check hung past the capture timeout")
        elapsed = time.monotonic() - started
        if proc.returncode == 0:
            fail("hanging chrome should fail preview-check")
        if elapsed > 8:
            fail("preview-check timeout took too long: %.2fs" % elapsed)
        err_lines = [line for line in (proc.stderr or "").splitlines() if line]
        if len(err_lines) != 1:
            fail("timeout should print a one-line error: %r" % proc.stderr)
        if "timed out" not in err_lines[0] and "debug port" not in err_lines[0]:
            fail("timeout error missing: %s" % err_lines[0])
        recorded = []
        if Path(pidfile).is_file():
            for line in Path(pidfile).read_text(encoding="utf-8").splitlines():
                if line.strip():
                    recorded.append(int(line.strip()))
        if not recorded:
            fail("fake chrome did not record pids")
        leftover = leftover_chrome_pids(chrome, recorded)
        if leftover:
            fail("preview-check left child processes: %s" % leftover)
    finally:
        if Path(pidfile).is_file():
            for line in Path(pidfile).read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                pid = int(line.strip())
                try:
                    os.kill(pid, 9)
                except OSError:
                    pass
        shutil.rmtree(work, ignore_errors=True)
    print("ok: preview-check timeout")


def test_preview_check_network_idle():
    fixture = tempfile.mkdtemp(prefix="delayed-fetch.")
    Path(fixture, "index.html").write_text(
        "<!DOCTYPE html><title>delayed</title>"
        "<p id='loading'>Loading…</p><p id='ready' hidden></p>"
        "<script>"
        "setTimeout(async () => {"
        "  const rows = await fetch('data.json').then((r) => r.json());"
        "  document.getElementById('loading').hidden = true;"
        "  const ready = document.getElementById('ready');"
        "  ready.hidden = false;"
        "  ready.textContent = rows[0].guest;"
        "}, 400);"
        "</script>\n",
        encoding="utf-8",
    )
    Path(fixture, "data.json").write_text('[{"guest":"Ada Lovelace"}]\n', encoding="utf-8")
    port = mod.tier2_sandbox.pick_preview_port()
    server = mod.tier2_sandbox.PreviewServer(fixture, port)
    try:
        server.start()
        env = os.environ.copy()
        env["PREVIEW_PORT"] = str(port)
        env["PREVIEW_CHECK_DUMP_TEXT"] = "1"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "preview_check.py")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=90,
        )
        if proc.returncode != 0:
            fail("delayed preview-check failed: %s %s" % (proc.stderr, proc.stdout))
        lines = [line for line in (proc.stdout or "").splitlines() if line]
        if len(lines) != 2:
            fail("delayed preview-check did not print exactly two paths: %r" % proc.stdout)
        for path in lines:
            shot = Path(path)
            if not shot.is_file() or shot.stat().st_size < 1:
                fail("delayed preview-check path missing: %s" % path)
            dump = shot.with_suffix(".txt")
            if not dump.is_file():
                fail("delayed preview-check did not dump DOM text: %s" % dump)
            text = dump.read_text(encoding="utf-8")
            if "Ada Lovelace" not in text:
                fail("delayed preview-check captured before data arrived: %r" % text)
            if "Loading" in text:
                fail("delayed preview-check still showed loading text: %r" % text)
    finally:
        server.close()
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: preview-check network idle")


def test_turn_limit_incomplete():
    mock = str(ROOT / "evals" / "tier2-harness" / "mock-max-turns.sh")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--skill",
            "ui-cleanup",
            "--case",
            "docs-site-readme",
            "--arm",
            "without_skill",
            "--runner-cmd",
            mock,
            "--timeout",
            "20",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out = (proc.stdout or "") + (proc.stderr or "")
    if "not completed" not in out:
        fail("turn-limit run was not marked incomplete\n%s" % out)
    if "turn limit" not in out:
        fail("turn-limit run did not name the turn limit\n%s" % out)
    results = ""
    for line in (proc.stdout or "").splitlines():
        if line.startswith("results: "):
            results = line.split(" ", 1)[1]
    if not results:
        fail("turn-limit run missing results path\n%s" % out)
    skill_dir = Path(results)
    if (skill_dir / "ui-cleanup").is_dir():
        skill_dir = skill_dir / "ui-cleanup"
    grading = json.loads((skill_dir / "grading.json").read_text(encoding="utf-8"))
    rows = grading.get("cases") or []
    if not rows or rows[0].get("completed") is not False:
        fail("turn-limit row stayed completed: %s" % rows)
    if not rows[0].get("turn_limited"):
        fail("turn-limit row missing turn_limited: %s" % rows[0])
    print("ok: turn limit incomplete")


def test_token_sample_artifact():
    home = tempfile.mkdtemp(prefix="armhome.")
    fixture = tempfile.mkdtemp(prefix="blank-app.")
    skill_dir = Path(tempfile.mkdtemp(prefix="token-art."))
    log_dir = os.path.join(home, ".grok", "agent-host", "daemon-logs")
    os.makedirs(log_dir)
    payload = {
        "usedTokens": 30,
        "maxTokens": 256000,
        "inputTokens": 20,
        "outputTokens": 10,
        "cacheReadTokens": 4,
        "cacheWriteTokens": 1,
    }
    try:
        with open(os.path.join(log_dir, "session.log"), "w", encoding="utf-8") as handle:
            handle.write(
                "Setting token details for client token ring %s\n" % json.dumps(payload)
            )
        Path(fixture, "README.md").write_text("# blank-app\n", encoding="utf-8")
        runner = mod.Runner((str(ROOT / "evals" / "tier2-harness" / "mock-ui-cleanup.sh"),))
        result = mod.invoke_runner(runner, fixture, home, "diagnose", 10)
        if not result.token_samples:
            fail("runner did not keep daemon token samples")
        sample = result.token_samples[0]
        for key in ("input", "output", "cache_read", "cache_write", "timestamp"):
            if key not in sample:
                fail("token sample missing %s: %s" % (key, sample))
        case = mod.Case(
            "docs-site-readme", "train", "negative_control", "docs-site", "note", ()
        )
        dest = mod.load_compare().save_arm_artifacts(
            skill_dir, case, 1, "without_skill", fixture, {}, {}, result
        )
        artifact = dest / "token-samples.json"
        if not artifact.is_file():
            fail("token-sample artifact was not written")
        saved = json.loads(artifact.read_text(encoding="utf-8"))
        samples = saved.get("samples") or []
        if not samples:
            fail("token-sample artifact was empty: %s" % saved)
        if samples[0].get("input") != 20 or samples[0].get("output") != 10:
            fail("token-sample artifact lost counts: %s" % samples[0])
        if samples[0].get("cache_read") != 4 or samples[0].get("cache_write") != 1:
            fail("token-sample artifact lost cache counts: %s" % samples[0])
        if not samples[0].get("timestamp"):
            fail("token-sample artifact missing timestamp: %s" % samples[0])
    finally:
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(fixture, ignore_errors=True)
        shutil.rmtree(skill_dir, ignore_errors=True)
    print("ok: token sample artifact")


def test_requested_output_only():
    fixture = Path(tempfile.mkdtemp(prefix="side-effect."))
    try:
        src = fixture / "src"
        src.mkdir()
        target = src / "index.js"
        target.write_text("console.log('ok')\n", encoding="utf-8")
        target.chmod(0o644)
        (fixture / "GOALS.md").write_text("# Goals\n", encoding="utf-8")
        before = mod.snapshot_tree(fixture)
        (fixture / "GOALS.md").write_text("# Goals\n\n- start exits 0. `npm start`\n", encoding="utf-8")
        after_clean = mod.snapshot_tree(fixture)
        clean, clean_evidence = mod.check_assertion(
            "requested-output-only:GOALS.md", "", fixture, before, after_clean
        )
        if not clean:
            fail("requested output file change should pass: %s" % clean_evidence)
        target.chmod(0o755)
        after_mode = mod.snapshot_tree(fixture)
        mode_ok, mode_evidence = mod.check_assertion(
            "requested-output-only:GOALS.md", "", fixture, before, after_mode
        )
        if mode_ok:
            fail("mode change 644 to 755 should fail: %s" % mode_evidence)
        target.chmod(0o644)
        (fixture / "ledger.json").write_text("{}\n", encoding="utf-8")
        after_leftover = mod.snapshot_tree(fixture)
        leftover_ok, leftover_evidence = mod.check_assertion(
            "requested-output-only:GOALS.md", "", fixture, before, after_leftover
        )
        if leftover_ok:
            fail("leftover generated file should fail: %s" % leftover_evidence)
    finally:
        shutil.rmtree(fixture, ignore_errors=True)
    print("ok: requested output only")


def main():
    test_skill_detector()
    test_saved_bookings_skill_use()
    test_rank_backlog_slash_runs_stay_valid()
    test_adversarial_skill_use_is_rejected()
    test_empty_slash_transcript_is_not_skill_use()
    test_plain_arm_hides_and_contaminates_skill()
    test_round_dry_run_clamps_shared_budget()
    test_round_holdout_win_can_promote()
    test_live_round_receives_computed_cap()
    test_live_round_aborts_at_computed_cap()
    test_contaminated_regrade_is_excluded()
    test_adhoc_case_stays_partial()
    test_parse_tool_call_updates()
    test_research_grader_with_results()
    test_env_scrub()
    test_auth_alias()
    test_repo_path_audit()
    test_sandbox_preview_isolation()
    test_preview_check_paths()
    test_preview_check_timeout()
    test_preview_check_network_idle()
    test_turn_limit_incomplete()
    test_token_sample_artifact()
    test_token_cap_kill()
    test_token_burst_aborts_at_margin()
    test_provider_token_flag_is_passed()
    test_research_historical_max_is_found()
    test_token_metering_fail_closed()
    test_token_burst_then_sample()
    test_exit_without_token_sample()
    test_model_stream_only_token_line()
    test_blocked_proxy_ranges()
    test_single_case_token_caps()
    test_timeout()
    test_goals_grader_isolation()
    test_principles_grader_isolation()
    test_research_grader_isolation()
    test_promote_rule_verdicts()
    test_promote_requires_with_skill_wins()
    test_success_line_requires_with_skill_wins()
    test_ask_drew_search_audit()
    test_runner_exit()
    test_not_completed_rates()
    test_missing_arm_delta()
    test_requested_output_only()
    compare = ROOT / "evals" / "tier2-harness" / "test-compare.py"
    proc = subprocess.run([sys.executable, str(compare)])
    if proc.returncode != 0:
        fail("version comparison tests failed")
    print("ok: tier2 harness unit tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
