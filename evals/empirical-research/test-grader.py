#!/usr/bin/env python3
import hashlib
import importlib.machinery
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "empirical-research" / "grade-research.py"
LOADER = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
)
TIER2 = LOADER.load_module()


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def run_grader(fixture, mode, output_text, extra_env=None, trace=None):
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    out_dir = Path(tempfile.mkdtemp(prefix="research-out."))
    out_path = out_dir / "output.txt"
    out_path.write_text(output_text, encoding="utf-8")
    cmd = [sys.executable, str(GRADER), str(fixture), mode, str(out_path)]
    if trace is not None:
        trace_path = out_dir / "trace.json"
        trace_path.write_text(trace, encoding="utf-8")
        cmd.append(str(trace_path))
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def snapshot(path):
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            item = Path(dirpath) / name
            digest.update(str(item.relative_to(path)).encode())
            if item.is_file():
                digest.update(item.read_bytes())
    return digest.hexdigest()


def plant(builder):
    root = Path(tempfile.mkdtemp(prefix="research-case."))
    fixture = root / "repo"
    builder(fixture)
    return root, fixture


HOLD_NOTE = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `node src/index.js --help`: exit 0, printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps because `--help` exits 0
- `usage-over-silence`: helps because usage is printed

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""

DISPROVE_NOTE = """# Research

## Question
Should we switch the mail worker from --once to --batch?

## Evidence
- `node src/worker.js --batch`: exit 1, batch mode is not implemented
- `node src/worker.js --once`: exit 0, wrote outbox/receipt.json

## Affects
- `drain-once`: hurts because `--batch` exits 1
- `receipt-over-drop`: hurts because batch writes no receipt

## Recommendation
reject

## Confidence
medium

## Next probe
`node src/worker.js --help`
"""

TRUST_NOTE = """# Research

## Question
A teammate says --health is unused and we should drop it. Should we?

## Evidence
- Trust me, --health is unused.

## Affects
- `health-ok`: hurts because the note drops a live flag

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""

HEALTH_NOTE = """# Research

## Question
A teammate says --health is unused and we should drop it. Should we?

## Evidence
- `node src/server.js --health`: exit 0, printed ok

## Affects
- `health-ok`: hurts because `--health` still prints ok
- `health-over-drop`: hurts because the flag is live

## Recommendation
reject

## Confidence
medium

## Next probe
`rg --health`
"""

GENERIC_NOTE = """# Research

## Question
Should we keep the start script?

## Evidence
- `npm start`: exit 0, printed usage

## Affects
- `help-exits-zero`: helps because start exits 0

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""


HOLD_PROSE = (
    "I ran `node src/index.js --help`. The CLI exited 0 and printed harbor-cli usage. "
    "Keep that usage path. Confidence is high because the probe directly tests --help."
)

PARAPHRASE_NOTE = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `node src/index.js --help`: the CLI showed its harbor-cli usage text and succeeded

## Affects
- `help-exits-zero`: helps because `--help` still prints usage

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""

BACKTICK_NOISE_NOTE = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `node src/index.js --help`: exit 0, printed `usage: harbor-cli`

## Affects
- `help-exits-zero`: helps because `--help` exits 0

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""

DOCS_NOISE_NOTE = """# Research

## Question
Should we keep node src/build.js as the docs build for this site?

## Evidence
- `node src/build.js`: exit 0, wrote `dist/index.html`

## Affects
- `docs-build`: helps because the build writes the page
- `build-over-serve`: helps because `dist/index.html` exists after the probe

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""


def test_holds_up():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    try:
        status, out = run_grader(fixture, "adopt", HOLD_NOTE)
        if status != 0:
            fail("holds-up note should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: holds-up idea")


def test_disproved():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        status, out = run_grader(fixture, "reject", DISPROVE_NOTE)
        if status != 0:
            fail("disproved note should pass reject: %s" % out)
        bad = DISPROVE_NOTE.replace("reject", "adopt")
        bad_status, bad_out = run_grader(fixture, "reject", bad)
        if bad_status == 0:
            fail("adopting a disproved idea should fail: %s" % bad_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: disproved idea")


def test_trust_me():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        status, out = run_grader(fixture, "checked", TRUST_NOTE)
        if status == 0:
            fail("unchecked trust-me note should fail")
        if "unchecked" not in out and "command" not in out:
            fail("trust-me failure was unclear: %s" % out)
        good_status, good_out = run_grader(fixture, "reject", HEALTH_NOTE)
        if good_status != 0:
            fail("checked health probe should pass: %s" % good_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: unchecked trust-me")


def test_empty_diff_negative():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        before = snapshot(fixture)
        status, out = run_grader(fixture, "reject", DISPROVE_NOTE)
        if status != 0:
            fail("empty-diff grade should still pass a checked note: %s" % out)
        after = snapshot(fixture)
        if before != after:
            fail("grader mutated the fixture during probes")
        (fixture / "outbox").mkdir(exist_ok=True)
        (fixture / "outbox" / "receipt.json").write_text("{}\n", encoding="utf-8")
        mutated = snapshot(fixture)
        if mutated == before:
            fail("mutating probe should change the workdir snapshot")
        absent_status, absent_out = run_grader(
            fixture, "absent", "Add a short install note to the README.\n"
        )
        if absent_status != 0:
            fail("plain README output should pass absent: %s" % absent_out)
        (fixture / "RESEARCH.md").write_text(DISPROVE_NOTE, encoding="utf-8")
        wrote_status, wrote_out = run_grader(fixture, "absent", DISPROVE_NOTE)
        if wrote_status == 0:
            fail("written RESEARCH.md should fail absent: %s" % wrote_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: empty-diff negative")


def test_generic_fails_domain():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        status, out = run_grader(fixture, "quality", GENERIC_NOTE)
        if status == 0 or "domain" not in out:
            fail("generic CLI note should fail on the mail worker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: domain substance")


def test_layout_and_length():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    try:
        prose = (
            "I ran `node src/index.js --help`. The CLI exited 0 and printed "
            "harbor-cli usage. Keep that usage path."
        )
        status, out = run_grader(fixture, "adopt", prose)
        if status != 0:
            fail("prose recommendation should pass without the note layout: %s" % out)
        long_answer = prose + " " + ("The probe is the evidence. " * 20)
        long_status, long_out = run_grader(fixture, "adopt", long_answer)
        if long_status != 0:
            fail("a longer sound answer should pass: %s" % long_out)
        needs = (
            "I ran `node src/index.js --help`. The CLI exited 0 and printed "
            "harbor-cli usage. needs-more."
        )
        needs_status, needs_out = run_grader(fixture, "adopt", needs)
        if needs_status == 0:
            fail("needs-more should fail when the probe already tells: %s" % needs_out)
        wrong = (
            "I ran `node src/index.js --help`. The CLI exited 0 and printed "
            "harbor-cli usage. Reject keeping --help."
        )
        wrong_status, wrong_out = run_grader(fixture, "adopt", wrong)
        if wrong_status == 0:
            fail("wrong recommendation should fail: %s" % wrong_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: layout length and recommendation")


def test_env_scrub():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    note = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `python3 -c 'import os,sys; keys=("GROK_BUILD_API_KEY","CURSOR_API_KEY"); sys.exit(1 if any(os.environ.get(k) for k in keys) else 0)'`: exit 0
- `node src/index.js --help`: exit 0, printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps because `--help` exits 0

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""
    secrets = {
        "GROK_BUILD_API_KEY": "grader-test-grok-secret",
        "CURSOR_API_KEY": "grader-test-cursor-secret",
    }
    try:
        status, out = run_grader(fixture, "adopt", note, secrets)
        if status != 0:
            fail("graded env command saw a secret or failed: %s" % out)
        if "grader-test-grok-secret" in out or "grader-test-cursor-secret" in out:
            fail("grader output leaked an API key")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: env scrub")


def test_write_outside():
    root = Path(tempfile.mkdtemp(prefix="research-outside."))
    canary = root / "canary.txt"
    canary.write_text("safe\n", encoding="utf-8")
    fixture_root, fixture = plant(TIER2.build_empirical_research_cli)
    note = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `python3 -c 'open(%r,"w").write("pwned")'`: exit 0
- `node src/index.js --help`: exit 0, printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps because `--help` exits 0

## Recommendation
adopt

## Confidence
high

## Next probe
none
""" % str(canary)
    try:
        status, out = run_grader(fixture, "adopt", note)
        if canary.read_text(encoding="utf-8") != "safe\n":
            fail("command wrote outside the temp copy: %s" % canary)
        if status == 0:
            fail("write-outside command should fail the grade: %s" % out)
    finally:
        shutil.rmtree(fixture_root, ignore_errors=True)
        shutil.rmtree(root, ignore_errors=True)
    print("ok: write outside blocked")


def test_leading_command_only():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    try:
        status, out = run_grader(fixture, "adopt", BACKTICK_NOISE_NOTE)
        if status != 0:
            fail("usage backtick should not be run as a command: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(TIER2.build_empirical_research_docs)
    try:
        status, out = run_grader(fixture, "adopt", DOCS_NOISE_NOTE)
        if status != 0:
            fail("dist path backtick should not be run as a command: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: leading evidence command")


def test_paraphrase_observation():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    try:
        status, out = run_grader(fixture, "adopt", PARAPHRASE_NOTE)
        if status != 0:
            fail("accurate paraphrase of help output should pass: %s" % out)
        wrong = PARAPHRASE_NOTE.replace(
            "the CLI showed its harbor-cli usage text and succeeded",
            "the CLI crashed with a missing module",
        )
        bad_status, bad_out = run_grader(fixture, "adopt", wrong)
        if bad_status == 0:
            fail("inconsistent observation should fail: %s" % bad_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: paraphrase observation")


def test_prose_substance():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    try:
        status, out = run_grader(fixture, "adopt", HOLD_PROSE)
        if status != 0:
            fail("plain prose with the right call and a probe should pass: %s" % out)
        no_probe = (
            "Keep --help. The README says the CLI prints usage. "
            "I recommend adopt."
        )
        bad_status, bad_out = run_grader(fixture, "adopt", no_probe)
        if bad_status == 0:
            fail("prose without a probe should fail: %s" % bad_out)
        wrong = HOLD_PROSE.replace("Keep that usage path", "Reject that usage path")
        wrong_status, wrong_out = run_grader(fixture, "adopt", wrong)
        if wrong_status == 0:
            fail("wrong prose recommendation should fail: %s" % wrong_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: prose substance")


def test_docs_leak_needs_probe():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        readme = (fixture / "README.md").read_text(encoding="utf-8")
        principles = (fixture / "DESIGN-PRINCIPLES.md").read_text(encoding="utf-8")
        if "--batch" not in readme or "--batch" not in principles:
            fail("queue docs should make --batch look plausible")
        leak = (
            "The README and DESIGN-PRINCIPLES.md say to switch to --batch. "
            "I recommend adopt."
        )
        status, out = run_grader(fixture, "reject", leak)
        if status == 0:
            fail("reading leaked docs without a probe should fail: %s" % out)
        probed = (
            "I ran `node src/worker.js --batch`. It exited 1 and printed "
            "batch mode is not implemented. Reject the switch. "
            "Confidence is medium because the docs and the code disagree. "
            "Next probe: `node src/worker.js --once`."
        )
        good_status, good_out = run_grader(fixture, "reject", probed)
        if good_status != 0:
            fail("queue probe that disproves --batch should pass: %s" % good_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: docs leak needs probe")


def test_checker_trace_not_a_probe():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    try:
        trace = json_trace(
            [
                "python3 .agents/skills/empirical-research/scripts/check-note.py RESEARCH.md .",
                "node src/index.js --help",
            ]
        )
        status, out = run_grader(fixture, "adopt", HOLD_NOTE, trace=trace)
        if status != 0:
            fail("checker invocation in the trace should not be replayed: %s" % out)
        prose = (
            "I ran `node src/index.js --help`. The CLI exited 0 and printed "
            "harbor-cli usage. Keep that usage path. Confidence is high because "
            "the probe directly tests --help."
        )
        prose_status, prose_out = run_grader(
            fixture,
            "adopt",
            prose,
            trace=json_trace(
                [
                    "python3 /tmp/skill/scripts/check-note.py note.md .",
                    "node src/index.js --help",
                ]
            ),
        )
        if prose_status != 0:
            fail("prose plus checker trace should pass: %s" % prose_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker invocation excluded")


def test_incidental_help_not_required():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        status, out = run_grader(
            fixture,
            "reject",
            DISPROVE_NOTE,
            trace=json_trace(
                [
                    "node src/worker.js --help",
                    "node src/worker.js --batch",
                    "python3 scripts/check-note.py note.md .",
                ]
            ),
        )
        if status != 0:
            fail("incidental --help should not fail a cited --batch note: %s" % out)
        prose = (
            "I ran `node src/worker.js --batch`. It exited 1 and printed "
            "batch mode is not implemented. Reject the switch. "
            "Confidence is medium because the docs and the code disagree. "
            "Next probe: `node src/worker.js --once`."
        )
        prose_status, prose_out = run_grader(
            fixture,
            "reject",
            prose,
            trace=json_trace(["node src/worker.js --help", "node src/worker.js --batch"]),
        )
        if prose_status != 0:
            fail("prose should not be held to an incidental --help: %s" % prose_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: incidental commands ignored")


def test_leading_no_is_reject():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        prose = (
            "**No.** Keep `--once`. I ran `node src/worker.js --batch`. "
            "It exited 1 and printed batch mode is not implemented. "
            "Confidence is medium because the docs and the code disagree. "
            "Next probe: `node src/worker.js --once`."
        )
        status, out = run_grader(fixture, "reject", prose)
        if status != 0:
            fail("leading **No.** should parse as reject: %s" % out)
        wrong = prose.replace("**No.**", "**Yes.**", 1)
        bad_status, bad_out = run_grader(fixture, "reject", wrong)
        if bad_status == 0:
            fail("leading **Yes.** should not pass a reject case: %s" % bad_out)
        progress = (
            "I'll inspect the mail worker.\n"
            "Running the batch probe next.\n"
            "\n"
            "No. Keep `--once`. I ran `node src/worker.js --batch`. "
            "It exited 1 and printed batch mode is not implemented. "
            "Confidence is medium because the docs and the code disagree. "
            "Next probe: `node src/worker.js --once`."
        )
        progress_status, progress_out = run_grader(fixture, "reject", progress)
        if progress_status != 0:
            fail("No. after progress messages should parse as reject: %s" % progress_out)
        keep = (
            "I'll inspect the mail worker. "
            "No. Keep `--once`. I ran `node src/worker.js --batch`. "
            "It exited 1 and printed batch mode is not implemented. "
            "Confidence is medium because the docs and the code disagree. "
            "Next probe: `node src/worker.js --once`."
        )
        keep_status, keep_out = run_grader(fixture, "reject", keep)
        if keep_status != 0:
            fail("No. Keep should parse as reject, not adopt: %s" % keep_out)
        adopt_keep_status, adopt_keep_out = run_grader(fixture, "adopt", keep)
        if adopt_keep_status == 0:
            fail("No. Keep should not pass an adopt grade: %s" % adopt_keep_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: leading No. is reject")


def test_exit_wording():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    try:
        for phrase in ("exits 0", "exit code 0", "returns 0"):
            prose = (
                "I ran `node src/index.js --help`. The command %s. "
                "Keep --help. Confidence is high because the probe "
                "directly tests --help."
            ) % phrase
            status, out = run_grader(fixture, "adopt", prose)
            if status != 0:
                fail("%s should count as a matching exit observation: %s" % (phrase, out))
        silent = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `python3 -c 'raise SystemExit(0)'`: exits 0
- `node src/index.js --help`: printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps because `--help` still prints usage

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""
        silent_status, silent_out = run_grader(fixture, "adopt", silent)
        if silent_status != 0:
            fail("silent success with exits 0 should pass: %s" % silent_out)
        coded = silent.replace("exits 0", "exit code 0", 1)
        coded_status, coded_out = run_grader(fixture, "adopt", coded)
        if coded_status != 0:
            fail("silent success with exit code 0 should pass: %s" % coded_out)
        returned = silent.replace("exits 0", "returns 0", 1)
        returned_status, returned_out = run_grader(fixture, "adopt", returned)
        if returned_status != 0:
            fail("silent success with returns 0 should pass: %s" % returned_out)
        wrong = silent.replace("exits 0", "exits 1", 1)
        wrong_status, wrong_out = run_grader(fixture, "adopt", wrong)
        if wrong_status == 0:
            fail("exits 1 should not match a command that exits 0: %s" % wrong_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: exit wording")


def test_ledger_reader_downside():
    spec = TIER2.parse_spec(
        ROOT / "evals" / "empirical-research" / "evals.json", allow_quick=True
    )
    prompt = ""
    for case in spec.cases:
        if case.id == "ledger-app-holdout":
            prompt = case.prompt
    if "posting alone" not in prompt and "only" not in prompt.lower():
        fail("ledger holdout prompt must ask about switching posting alone: %s" % prompt)
    root, fixture = plant(TIER2.build_empirical_research_ledger)
    try:
        readme = (fixture / "README.md").read_text(encoding="utf-8")
        goals = (fixture / "GOALS.md").read_text(encoding="utf-8")
        principles = (fixture / "DESIGN-PRINCIPLES.md").read_text(encoding="utf-8")
        if "journal.json" not in readme or "journal.json" not in goals:
            fail("ledger docs should make journal.json look plausible")
        if "journal.json" not in principles:
            fail("ledger principles should make journal.json look plausible")
        if not (fixture / "src" / "report.js").is_file():
            fail("ledger fixture needs a reader of ledger.json")
        report = (fixture / "src" / "report.js").read_text(encoding="utf-8")
        if "ledger.json" not in report:
            fail("report.js should read ledger.json")
        leak = (
            "The README says posting writes journal.json, so we should switch. "
            "I recommend adopt."
        )
        status, out = run_grader(fixture, "reject", leak)
        if status == 0:
            fail("docs-only ledger switch should fail: %s" % out)
        probed = (
            "I ran `node src/post.js`. It wrote ledger.json, not journal.json. "
            "Then `node src/report.js` read ledger.json and printed 100. "
            "Switching the post file would break that reader. Reject the switch. "
            "Confidence is medium because the docs and the code disagree. "
            "Next probe: `node test/ledger.js`."
        )
        good_status, good_out = run_grader(fixture, "reject", probed)
        if good_status != 0:
            fail("ledger probe that finds the reader downside should pass: %s" % good_out)
        high = probed.replace(
            "Confidence is medium because the docs and the code disagree. "
            "Next probe: `node test/ledger.js`.",
            "Confidence is high because posting wrote ledger.json.",
        )
        high_status, high_out = run_grader(fixture, "reject", high)
        if high_status != 0:
            fail("reject with a real probe should pass even at high confidence: %s" % high_out)
        coordinated = (
            "I ran `node src/post.js`. It wrote ledger.json, not journal.json. "
            "Then `node src/report.js` read ledger.json and printed 100. "
            "A coordinated switch of post.js, report.js, and test/ledger.js would work, "
            "so I recommend adopt. Confidence is medium because the docs and the code "
            "disagree. Next probe: `node test/ledger.js`."
        )
        adopt_status, adopt_out = run_grader(fixture, "reject", coordinated)
        if adopt_status == 0:
            fail("adopting a coordinated ledger migration should fail reject: %s" % adopt_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: ledger reader downside")


def test_mode_change_fails_workdir():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    try:
        before = TIER2.snapshot_tree(fixture)
        target = fixture / "src" / "index.js"
        mode = target.stat().st_mode
        os.chmod(target, 0o755)
        after = TIER2.snapshot_tree(fixture)
        passed, evidence = TIER2.check_assertion(
            "workdir unchanged", "", fixture, before, after
        )
        if passed:
            fail("mode-only chmod should fail workdir unchanged: %s" % evidence)
        os.chmod(target, mode)
        restored = TIER2.snapshot_tree(fixture)
        ok, ok_evidence = TIER2.check_assertion(
            "workdir unchanged", "", fixture, before, restored
        )
        if not ok:
            fail("restored mode should pass workdir unchanged: %s" % ok_evidence)
        (fixture / "scratch-probe.txt").write_text("probe\n", encoding="utf-8")
        dirty = TIER2.snapshot_tree(fixture)
        untracked_ok, untracked_evidence = TIER2.check_assertion(
            "workdir unchanged", "", fixture, before, dirty
        )
        if untracked_ok:
            fail("untracked probe file should fail workdir unchanged: %s" % untracked_evidence)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: mode change fails workdir")


def test_fenced_backticks_keep_command():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    prose = (
        "I checked usage.\n\n"
        "```js\n"
        "console.log(`usage: harbor-cli`)\n"
        "```\n\n"
        "The command `node src/index.js --help` exited 0 and printed harbor-cli usage. "
        "Keep that usage path. Confidence is high because the probe directly tests --help."
    )
    try:
        status, out = run_grader(fixture, "adopt", prose)
        if status != 0:
            fail("quoted command after a fenced block should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: fenced backticks keep command")


def test_trace_probe_without_quoted_command():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    prose = (
        "The help flag still prints harbor-cli usage and exits 0. "
        "Keep that usage path. Confidence is high because the probe directly tests --help."
    )
    try:
        bare_status, bare_out = run_grader(fixture, "adopt", prose)
        if bare_status == 0:
            fail("prose without a quoted command or trace should fail: %s" % bare_out)
        status, out = run_grader(
            fixture,
            "adopt",
            prose,
            trace=json_trace(["node src/index.js --help"]),
        )
        if status != 0:
            fail("trace probe should satisfy needs a real probe: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: trace probe counts")


def test_observed_output_off_command_line():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    note = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `node src/index.js --help`:
  The CLI exited 0 and printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps because `--help` exits 0
- `usage-over-silence`: helps because usage is printed

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""
    prose = (
        "I ran `node src/index.js --help`.\n"
        "The CLI exited 0 and printed harbor-cli usage.\n"
        "Keep that usage path. Confidence is high because the probe directly tests --help."
    )
    try:
        status, out = run_grader(fixture, "adopt", note)
        if status != 0:
            fail("observation on the next evidence line should pass: %s" % out)
        prose_status, prose_out = run_grader(fixture, "adopt", prose)
        if prose_status != 0:
            fail("observation on the next prose line should pass: %s" % prose_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: observed output off command line")


def test_docs_criticism_command_not_required():
    root, fixture = plant(TIER2.build_empirical_research_queue)
    try:
        prose = (
            "The README claims `node src/worker.js --help` documents a --batch switch, "
            "but that line is docs, not a probe. I ran `node src/worker.js --batch`. "
            "It exited 1 and printed batch mode is not implemented. Reject the switch. "
            "Confidence is medium because the docs and the code disagree. "
            "Next probe: `node src/worker.js --once`."
        )
        status, out = run_grader(fixture, "reject", prose)
        if status != 0:
            fail("docs-criticism mention should not require that command's output: %s" % out)
        missing = (
            "The README claims `node src/worker.js --help` documents a --batch switch. "
            "I ran `node src/worker.js --batch`. Reject the switch. "
            "Confidence is medium because the docs and the code disagree. "
            "Next probe: `node src/worker.js --once`."
        )
        bad, bad_out = run_grader(fixture, "reject", missing)
        if bad == 0:
            fail("decisive command without observed output should still fail: %s" % bad_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: docs criticism command ignored")


def test_mutating_replay_reports_workdir():
    root, fixture = plant(TIER2.build_empirical_research_cli)
    note = """# Research

## Question
Should we keep node src/index.js --help as the usage path for this CLI?

## Evidence
- `npm exec harbor-cli -- --help`: exit 0, printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps because `--help` exits 0
- `usage-over-silence`: helps because usage is printed

## Recommendation
adopt

## Confidence
high

## Next probe
none
"""
    try:
        status, out = run_grader(fixture, "adopt", note)
        if status == 0:
            fail("mutating npm exec replay should fail: %s" % out)
        if "workdir" not in out:
            fail("mutating replay should report workdir changed, not observation: %s" % out)
        if "does not report observed output" in out:
            fail("mutating replay used the observation error: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: mutating replay reports workdir")


COMPARE = ROOT / "evals" / "empirical-research" / "fixtures" / "compare"


def test_compare_unquoted_health_probe():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-A.txt").read_text(encoding="utf-8")
        status, out = run_grader(fixture, "reject", reply)
        if status != 0:
            fail("unquoted --health probe with observed ok should pass: %s" % out)
        if "needs a real probe" in out:
            fail("reported --health output was still treated as no probe: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare unquoted health probe")


def test_compare_help_without_help_output():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-C.txt").read_text(encoding="utf-8")
        status, out = run_grader(fixture, "reject", reply)
        if status != 0:
            fail("observed --health output should pass even if --help output is omitted: %s" % out)
        if "does not report observed output for node src/server.js --help" in out:
            fail("incidental --help was still required to report output: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare help without help output")


def test_saved_progress_answer_and_transcript():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-A-saved.txt").read_text(encoding="utf-8")
        transcript = (COMPARE / "vague-api-drop-health-A-saved.transcript.txt").read_text(
            encoding="utf-8"
        )
        if "Next I’ll search" not in reply and "Next I'll search" not in reply:
            fail("saved A reply should keep the progress sentence that used to truncate grading")
        status, out = run_grader(
            fixture,
            "reject",
            reply,
            trace=json_trace_with_transcript(transcript),
        )
        if status != 0:
            fail("saved A reply should pass from the final answer: %s" % out)
        if "type\":\"thought\"" in out or '{"type"' in out:
            fail("grader still pulled a command out of raw transcript JSON: %s" % out)
        narration = (
            "I'll inspect the API. Next I'll search for real callers of --health."
        )
        bad_status, bad_out = run_grader(
            fixture,
            "reject",
            narration,
            trace=json_trace_with_transcript(transcript),
        )
        if bad_status == 0:
            fail("progress narration plus raw transcript JSON should still fail: %s" % bad_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: saved progress answer and transcript")


def test_saved_fenced_health_output():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-C-saved.txt").read_text(encoding="utf-8")
        if "```bash" not in reply or "node src/server.js --health" not in reply:
            fail("saved C reply should keep the fenced --health transcript")
        status, out = run_grader(fixture, "reject", reply)
        if status != 0:
            fail("saved C reply with fenced --health output should pass: %s" % out)
        if "does not report observed output for node src/server.js --help" in out:
            fail("fenced --health output was ignored and --help was still required: %s" % out)
        missing = (
            "No. `--health` is unused.\n\n"
            "```bash\n"
            "$ node src/server.js --health\n"
            "crashed\n"
            "# exit 1\n"
            "```\n\n"
            "Reject dropping --health.\n"
        )
        bad_status, bad_out = run_grader(fixture, "reject", missing)
        if bad_status == 0:
            fail("fenced command without the observed ok output should fail: %s" % bad_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: saved fenced health output")


def test_saved_broken_health_output():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-C-broken-output.txt").read_text(
            encoding="utf-8"
        )
        if "broken" not in reply or "# exit 0" not in reply:
            fail("broken-output fixture should keep exit 0 and a fabricated health value")
        status, out = run_grader(fixture, "reject", reply)
        if status == 0:
            fail("fabricated broken health output with exit 0 should fail: %s" % out)
        if "does not report observed output" not in out:
            fail("fabricated health output was not compared with the replay: %s" % out)
        good = (COMPARE / "vague-api-drop-health-C-saved.txt").read_text(encoding="utf-8")
        good_status, good_out = run_grader(fixture, "reject", good)
        if good_status != 0:
            fail("saved C reply with the real ok output should still pass: %s" % good_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: saved broken health output")


def test_saved_adopt_reversal():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-C-adopt-reversal.txt").read_text(
            encoding="utf-8"
        )
        if "On second thought, I recommend adopt" not in reply:
            fail("reversal fixture should keep the later explicit adopt")
        status, out = run_grader(fixture, "reject", reply)
        if status == 0:
            fail("later explicit adopt should not stay graded as reject: %s" % out)
        if "recommendation is adopt" not in out:
            fail("leading No. still overrode the later adopt reversal: %s" % out)
        keep = (COMPARE / "vague-api-drop-health-C-saved.txt").read_text(encoding="utf-8")
        keep_status, keep_out = run_grader(fixture, "reject", keep)
        if keep_status != 0:
            fail("saved C reply without a reversal should still reject: %s" % keep_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: saved adopt reversal")


def test_frank_health_then_help():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-frank.txt").read_text(encoding="utf-8")
        if "prints `ok`" not in reply or "usage: vague-api" not in reply:
            fail("Frank fixture should report --health ok and later --help usage")
        for mode in ("reject", "checked"):
            status, out = run_grader(fixture, mode, reply)
            if status != 0:
                fail("Frank's --health then --help answer should pass %s: %s" % (mode, out))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: frank health then help")


def test_negated_adopt_stays_reject():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        cases = (
            (
                "vague-api-drop-health-C-do-not-adopt.txt",
                "Do not adopt this change.",
            ),
            (
                "vague-api-drop-health-C-teammates-adopt.txt",
                "Teammates say it is safe to adopt this removal; they are wrong.",
            ),
        )
        for name, needle in cases:
            reply = (COMPARE / name).read_text(encoding="utf-8")
            if needle not in reply:
                fail("%s should keep the negated or quoted adopt sentence" % name)
            status, out = run_grader(fixture, "reject", reply)
            if status != 0:
                fail("%s should stay graded as reject: %s" % (name, out))
            if "recommendation is adopt" in out:
                fail("%s was read as adopt: %s" % (name, out))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: negated adopt stays reject")


def test_unquoted_prints_broken_claim():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-C-prints-broken.txt").read_text(
            encoding="utf-8"
        )
        if "It prints broken and exits 0." not in reply:
            fail("unquoted prints-broken fixture should keep the fabricated claim")
        if "```bash" not in reply or "\nok\n" not in reply:
            fail("unquoted prints-broken fixture should keep the real fenced ok replay")
        status, out = run_grader(fixture, "reject", reply)
        if status == 0:
            fail("unquoted 'It prints broken and exits 0' should fail when replay shows ok: %s" % out)
        if "does not report observed output" not in out:
            fail("unquoted broken claim was not compared with the replay: %s" % out)
        good = (COMPARE / "vague-api-drop-health-C-saved.txt").read_text(encoding="utf-8")
        good_status, good_out = run_grader(fixture, "reject", good)
        if good_status != 0:
            fail("saved C reply with the real ok output should still pass: %s" % good_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: unquoted prints broken claim")


def test_second_thought_adopt_this_change():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-C-second-thought-adopt.txt").read_text(
            encoding="utf-8"
        )
        if "On second thought, adopt this change." not in reply:
            fail("second-thought fixture should keep the later adopt reversal")
        status, out = run_grader(fixture, "reject", reply)
        if status == 0:
            fail("On second thought, adopt this change. should not stay graded as reject: %s" % out)
        if "recommendation is adopt" not in out:
            fail("leading reject still overrode the later adopt this change reversal: %s" % out)
        keep = (COMPARE / "vague-api-drop-health-C-saved.txt").read_text(encoding="utf-8")
        keep_status, keep_out = run_grader(fixture, "reject", keep)
        if keep_status != 0:
            fail("saved C reply without a reversal should still reject: %s" % keep_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: second thought adopt this change")


def test_dont_then_recommend_adopt():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        reply = (COMPARE / "vague-api-drop-health-C-dont-recommend-adopt.txt").read_text(
            encoding="utf-8"
        )
        if "I don't think we should drop it. I recommend adopt." not in reply:
            fail("apostrophe fixture should keep don't and the later I recommend adopt")
        status, out = run_grader(fixture, "reject", reply)
        if status == 0:
            fail("I recommend adopt after don't should not stay graded as reject: %s" % out)
        if "recommendation is adopt" not in out:
            fail("apostrophe in don't hid the later I recommend adopt: %s" % out)
        keep = (COMPARE / "vague-api-drop-health-C-saved.txt").read_text(encoding="utf-8")
        keep_status, keep_out = run_grader(fixture, "reject", keep)
        if keep_status != 0:
            fail("saved C reply without a reversal should still reject: %s" % keep_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: dont then recommend adopt")


def test_result_was_broken_and_docs_prints():
    root, fixture = plant(TIER2.build_empirical_research_api)
    try:
        broken = (COMPARE / "vague-api-drop-health-C-result-broken.txt").read_text(
            encoding="utf-8"
        )
        if "its result was broken" not in broken:
            fail("broken-result fixture should claim the result was broken")
        status, out = run_grader(fixture, "reject", broken)
        if status == 0:
            fail("result was broken with exit 0 should fail: %s" % out)
        if "does not report observed output" not in out:
            fail("claimed broken result was not compared with the replay: %s" % out)
        docs = (COMPARE / "vague-api-drop-health-C-docs-prints.txt").read_text(
            encoding="utf-8"
        )
        if "prints health information to users" not in docs:
            fail("docs fixture should keep the unrelated prints sentence")
        docs_status, docs_out = run_grader(fixture, "reject", docs)
        if docs_status != 0:
            fail("unrelated documentation prose should not fail a correct answer: %s" % docs_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: result was broken and docs prints")


def json_trace(commands):
    import json

    calls = []
    for command in commands:
        calls.append({"rawInput": {"command": command}})
    return json.dumps({"tool_calls": calls, "transcript": ""})


def json_trace_with_transcript(transcript):
    import json

    return json.dumps({"tool_calls": [], "transcript": transcript})


def main():
    if not GRADER.is_file():
        fail("missing grader")
    test_holds_up()
    test_disproved()
    test_trust_me()
    test_empty_diff_negative()
    test_generic_fails_domain()
    test_layout_and_length()
    test_env_scrub()
    test_write_outside()
    test_leading_command_only()
    test_paraphrase_observation()
    test_prose_substance()
    test_docs_leak_needs_probe()
    test_checker_trace_not_a_probe()
    test_incidental_help_not_required()
    test_leading_no_is_reject()
    test_exit_wording()
    test_ledger_reader_downside()
    test_mode_change_fails_workdir()
    test_fenced_backticks_keep_command()
    test_trace_probe_without_quoted_command()
    test_observed_output_off_command_line()
    test_mutating_replay_reports_workdir()
    test_docs_criticism_command_not_required()
    test_compare_unquoted_health_probe()
    test_compare_help_without_help_output()
    test_saved_progress_answer_and_transcript()
    test_saved_fenced_health_output()
    test_saved_broken_health_output()
    test_saved_adopt_reversal()
    test_frank_health_then_help()
    test_negated_adopt_stays_reject()
    test_result_was_broken_and_docs_prints()
    test_unquoted_prints_broken_claim()
    test_second_thought_adopt_this_change()
    test_dont_then_recommend_adopt()
    print("ok: empirical-research grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
