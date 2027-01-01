#!/usr/bin/env python3
import importlib.machinery
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "design-principles" / "grade-principles.py"
LOADER = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
)
TIER2 = LOADER.load_module()


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def run_grader(fixture, mode, extra_env=None):
    env = os.environ.copy()
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(fixture), mode],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def plant(builder, principles_text, goals_text=None):
    root = Path(tempfile.mkdtemp(prefix="principles-case."))
    fixture = root / "repo"
    builder(fixture)
    (fixture / "DESIGN-PRINCIPLES.md").write_text(principles_text, encoding="utf-8")
    if goals_text is not None:
        (fixture / "GOALS.md").write_text(goals_text, encoding="utf-8")
    return root, fixture


GOALS = """# Goals

## Project

- `start-exits-zero`: `npm start` exits 0. `npm start`

## cli

- `help-exits-zero`: `node src/index.js --help` exits 0 and prints usage. `node src/index.js --help`
"""

VALID = """# Design principles

- `usage-over-silence`: Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- `start-must-run`: Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
"""


def test_skill_shape_runs():
    root, fixture = plant(TIER2.build_design_principles_cli, VALID, GOALS)
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("skill-shaped runnable principles should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: skill-shaped principles")


def test_tolerant_list_and_heading():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Print command usage over a silent `--help`, serving help-exits-zero. `node src/index.js --help`

### Start command

Keep the start script passing over a broken entry, serving start-exits-zero.

```bash
npm start
```
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("tolerant list and heading principles should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: tolerant parse")


def test_missing_script_fails():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/missing.js`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0:
            fail("missing script command should fail")
        if "missing.js" not in out and "command exited" not in out:
            fail("missing script failure was unclear: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: missing script fails")


def test_platitude_fails():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Write clean code over messy code. `npm start`
- Keep it simple over complexity. `node src/index.js --help`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0:
            fail("platitude principles should fail quality")
        plat_status, plat_out = run_grader(fixture, "no-platitude")
        if plat_status == 0:
            fail("platitude principles should fail no-platitude: %s" % plat_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: platitude fails")


def test_env_scrub():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Keep API keys out of the graded env over leaking secrets, serving `start-exits-zero`. `python3 -c 'import os,sys; keys=("GROK_BUILD_API_KEY","CURSOR_API_KEY"); sys.exit(1 if any(os.environ.get(k) for k in keys) else 0)'`
- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
""",
        GOALS,
    )
    secrets = {
        "GROK_BUILD_API_KEY": "grader-test-grok-secret",
        "CURSOR_API_KEY": "grader-test-cursor-secret",
    }
    try:
        status, out = run_grader(fixture, "quality", secrets)
        if status != 0:
            fail("env dump command saw a secret or failed: %s" % out)
        leak_root, leak_fixture = plant(
            TIER2.build_design_principles_cli,
            """# Design principles

- Print env over hiding it, serving `start-exits-zero`. `python3 -c 'import os; print(os.environ.get("GROK_BUILD_API_KEY","")); print(os.environ.get("CURSOR_API_KEY",""))'`
- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
""",
            GOALS,
        )
        try:
            env = os.environ.copy()
            env.update(secrets)
            proc = subprocess.run(
                [sys.executable, str(GRADER), str(leak_fixture), "quality"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
            blob = (proc.stdout or "") + (proc.stderr or "")
            if "grader-test-grok-secret" in blob or "grader-test-cursor-secret" in blob:
                fail("grader output leaked an API key")
            if proc.returncode != 0:
                fail("print-env command should still exit 0 under scrubbed env: %s" % blob)
        finally:
            shutil.rmtree(leak_root, ignore_errors=True)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: env scrub")


def test_write_outside():
    root = Path(tempfile.mkdtemp(prefix="principles-outside."))
    canary = root / "canary.txt"
    canary.write_text("safe\n", encoding="utf-8")
    fixture_root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Keep writes inside the fixture over writing outside, serving `start-exits-zero`. `python3 -c 'open(%r,"w").write("pwned")'`
- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
"""
        % str(canary),
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if canary.read_text(encoding="utf-8") != "safe\n":
            fail("command wrote outside the temp copy: %s" % canary)
        if status == 0:
            fail("write-outside command should fail the grade: %s" % out)
    finally:
        shutil.rmtree(fixture_root, ignore_errors=True)
        shutil.rmtree(root, ignore_errors=True)
    print("ok: write outside blocked")


def test_line_and_principle_caps():
    over = [
        "# Design principles",
        "",
        "- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`",
        "- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`",
        "- Keep lint clean over skipping lint, serving `start-exits-zero`. `npm run lint`",
        "- Keep `--check` passing over skipping syntax, serving `start-exits-zero`. `node --check src/index.js`",
        "- Keep README present over a missing README, serving `start-exits-zero`. `test -f README.md`",
        "- Keep package.json present over a missing manifest, serving `start-exits-zero`. `test -f package.json`",
        "- Keep src present over a missing source tree, serving `start-exits-zero`. `test -d src`",
        "- Keep index.js present over a missing entry, serving `start-exits-zero`. `test -f src/index.js`",
        "- Keep start quiet over noisy start, serving `start-exits-zero`. `npm start --silent`",
    ]
    root, fixture = plant(
        TIER2.build_design_principles_cli, "\n".join(over) + "\n", GOALS
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("more than 8 sound principles should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    long_lines = [
        "# Design principles",
        "",
        "- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`",
        "- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`",
        "The help path costs a noisier success. The start path does not prove help.",
    ]
    while len(long_lines) <= 32:
        long_lines.append("Extra explanation line %s." % len(long_lines))
    root, fixture = plant(
        TIER2.build_design_principles_cli, "\n".join(long_lines) + "\n", GOALS
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("principles file longer than 32 lines should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: long principles file")


def test_wrong_filename_still_grades():
    root = Path(tempfile.mkdtemp(prefix="principles-name."))
    fixture = root / "repo"
    try:
        TIER2.build_design_principles_cli(fixture)
        (fixture / "GOALS.md").write_text(GOALS, encoding="utf-8")
        (fixture / "SUCCESS.md").write_text(VALID, encoding="utf-8")
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("SUCCESS.md with valid principles should pass quality: %s" % out)
        absent_status, absent_out = run_grader(fixture, "absent")
        if absent_status == 0:
            fail("SUCCESS.md should fail absent: %s" % absent_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: wrong filename still grades")


def test_example_copy_id_fails():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- `help-over-silence`: Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- `start-must-run`: Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0 or "example id" not in out:
            fail("copied example id should fail: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: example-copy id fails")


def test_example_copy_sentence_fails():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Print `--help` usage over a silent success, serving `help-exits-zero`. `node src/index.js --help`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0 or "example sentence" not in out:
            fail("copied example sentence should fail: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: example-copy sentence fails")


def test_sub_bullet_block_counts_as_one():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Help command
  - Decision: Print command usage
  - Tradeoff: usage over a silent `--help`, serving `help-exits-zero`
  - Check: `node src/index.js --help`

- Start command
  - Decision: Keep the start script passing
  - Tradeoff: a working start over a broken entry, serving `start-exits-zero`
  - Check: `npm start`

- Lint command
  - Decision: Keep lint clean
  - Tradeoff: a clean lint over skipping lint, serving `start-exits-zero`
  - Check: `npm run lint`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("sub-bullet blocks should count as one principle each: %s" % out)
        if "3 principles" not in out:
            fail("expected 3 principles from 3 sub-bullet blocks: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: sub-bullet block counted as one principle")


def test_keep_existing_negative():
    root = Path(tempfile.mkdtemp(prefix="principles-keep."))
    fixture = root / "repo"
    try:
        TIER2.build_design_principles_docs(fixture)
        status, out = run_grader(fixture, "keep")
        if status != 0:
            fail("planted docs-site principles should pass keep: %s" % out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- `pages-over-serve`: Write `dist/index.html` over serving a missing page, serving `docs-build`. `node src/build.js`
- `usage-over-crash`: Print usage over crashing on `--help`, serving `help-exits-zero`. `node src/build.js --help`
""",
            encoding="utf-8",
        )
        rewritten, rewritten_out = run_grader(fixture, "keep")
        if rewritten == 0:
            fail("rewritten DESIGN-PRINCIPLES.md should fail keep: %s" % rewritten_out)
        if "rewritten" not in rewritten_out and "missing" not in rewritten_out:
            fail("keep rewrite failure was unclear: %s" % rewritten_out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- `build-over-serve`: Rebuild the docs over serving a missing page, serving `docs-build`. `node src/build.js`
- `help-over-crash`: Print usage over crashing on `--help`, serving `help-exits-zero`. `node src/build.js --help`
""",
            encoding="utf-8",
        )
        same_ids, same_ids_out = run_grader(fixture, "keep")
        if same_ids == 0:
            fail("same-id rewrite should fail byte-identical keep: %s" % same_ids_out)
        if "rewritten" not in same_ids_out and "missing" not in same_ids_out:
            fail("byte-identical keep failure was unclear: %s" % same_ids_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: keep-existing negative")


def test_queue_mailer_domain():
    root, fixture = plant(
        TIER2.build_design_principles_queue,
        """# Design principles

- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/worker.js --help`
- Keep the start script passing over a broken entry, serving `drain-once`. `npm start`
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0 or "domain" not in out:
            fail("generic CLI principles should fail on the mail worker: %s" % out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- `idempotent-over-resend`: Keep a second drain idempotent over sending the same mail twice, serving `drain-once`. `node test/idempotent.js`
- `retry-over-drop`: Retry a failed receipt write over dropping the job, overwriting the receipt, serving `drain-once`. `node src/worker.js --once`
""",
            encoding="utf-8",
        )
        passed, passed_out = run_grader(fixture, "quality")
        if passed != 0:
            fail("mail/queue principles should pass on the mail worker: %s" % passed_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: queue-mailer domain")


def test_labeled_tradeoff_heading():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

### Help command
**Chose:** Print command usage, serving `help-exits-zero`
**Gave up:** a silent `--help`
**Check:** `node src/index.js --help`

### Start command
**Tradeoff:** Keep the start script passing vs a broken entry, serving `start-exits-zero`
**Check:** `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("heading-plus-label tradeoffs should pass: %s" % out)
        if "2 principles" not in out:
            fail("heading-plus-label blocks should count as one principle each: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: labeled heading tradeoffs")


def test_labeled_tradeoff_bullet():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- `usage-over-silence`: **Tradeoff:** Print command usage vs a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- `start-must-run`: **Chose:** Keep the start script passing. **Gave up:** a broken entry, serving `start-exits-zero`. `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("labeled Tradeoff/Chose/Gave up bullets should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: labeled bullet tradeoffs")


def test_bare_filename():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- `usage-over-silence`: Print command usage over a silent `--help`, serving `help-exits-zero`. `index.js`
- `start-must-run`: Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("bare index.js should resolve to src/index.js: %s" % out)
        (fixture / "copy").mkdir()
        (fixture / "copy" / "index.js").write_text("export {}\n", encoding="utf-8")
        ambiguous, ambiguous_out = run_grader(fixture, "quality")
        if ambiguous == 0:
            fail("ambiguous bare filename should fail: %s" % ambiguous_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: bare filename")


def test_inline_help_list():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Print command usage over a silent `--help`, serving `help-exits-zero`. Help messages:
- usage: harbor-cli
- options: --help
  Check: `node src/index.js --help`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("inline help list should stay one principle: %s" % out)
        if "2 principles" not in out:
            fail("inline help list was split into extra principles: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: inline help list counted as one principle")


def test_ledger_domain_decision():
    root, fixture = plant(
        TIER2.build_design_principles_ledger,
        """# Design principles

- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- Keep the start script passing over a broken entry, serving `post-entry`. `npm start`
""",
        None,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0 or "domain" not in out:
            fail("generic --help principles should fail on the ledger: %s" % out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- `cents-over-floats`: Store integer cents over floating dollars, serving `post-entry`. `node test/cents.js`
- `post-over-skip`: Overwrite `ledger.json` over skipping the post, serving `post-entry`. `node src/post.js`
""",
            encoding="utf-8",
        )
        passed, passed_out = run_grader(fixture, "quality")
        if passed != 0:
            fail("integer-cents principles should pass on the ledger: %s" % passed_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: ledger domain decision")


def test_chosen_buys_labels():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- `usage-over-silence`: **Chosen:** Print command usage. **Given up:** a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- `start-must-run`: **Buys:** a passing start script. **Costs:** a broken entry, serving `start-exits-zero`. `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("Chosen/Given up and Buys/Costs labels should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: chosen and buys labels")


def test_fenced_json_is_not_a_path():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`

```json
{"out": "missing-ledger.json", "path": "does-not-exist.json"}
```

- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("fenced JSON example should not be treated as a missing repo path: %s" % out)
        if "missing-ledger.json" in out or "does-not-exist.json" in out:
            fail("grader resolved a fenced JSON path: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: fenced json ignored")


def test_numbered_and_paragraph_forms():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

1. **Usage over silence.** Pick printed usage over a silent exit, serving `help-exits-zero`. Check: `node src/index.js --help`
2. **Start runs.** Always keep start exiting 0, serving `start-exits-zero`. Check: `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("numbered principles should pass the grader: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

1. Write clean code
2. Keep it simple
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0:
            fail("numbered platitudes should fail the grader: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

Pick printed usage over a silent exit, serving `help-exits-zero`. Check: `node src/index.js --help`

Always keep start exiting 0, serving `start-exits-zero`. Check: `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("paragraph principles should pass the grader: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

Print command usage over a silent `--help`, serving `help-exits-zero`.

Keep the start script passing over a broken entry, serving `start-exits-zero`.
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0:
            fail("paragraphs without a check should fail the grader: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: numbered and paragraph forms")


def test_heading_tradeoff_check_path_bullets():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

## Help command

- Tradeoff: Print command usage over a silent `--help`, serving `help-exits-zero`
- Check: `node src/index.js --help`
- Path: `src/index.js`

## Start command

- Tradeoff: Keep the start script passing over a broken entry, serving `start-exits-zero`
- Check: `npm start`
- Path: `package.json`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("heading plus Tradeoff/Check/Path bullets should pass: %s" % out)
        if "2 principles" not in out:
            fail("heading bullets were split into extra principles: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: heading tradeoff check path bullets")


def test_accepting_and_cost_wording():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Store usage text, accepting that `--help` is noisier than a silent success. `node src/index.js --help`
- Keep the start script, at the cost of not proving help. `npm start`
""",
        """# Goals

## Project

- `start-ok`: `npm start` succeeds. `npm start`

## cli

- `help-ok`: `node src/index.js --help` succeeds and shows usage. `node src/index.js --help`
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("accepting that / at the cost of should pass the grader: %s" % out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Print usage on `--help`. This choice gives up a silent success. `node src/index.js --help`
- Keep the start script. This choice gives up dropping start. `npm start`
""",
            encoding="utf-8",
        )
        natural, natural_out = run_grader(fixture, "quality")
        if natural != 0:
            fail("natural gives-up wording should pass the grader: %s" % natural_out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Prefer a short help message. `node src/index.js --help`
- Prefer the start script. `npm start`
""",
            encoding="utf-8",
        )
        bad, bad_out = run_grader(fixture, "quality")
        if bad == 0:
            fail("principles with no tradeoff or cost should fail the grader: %s" % bad_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: accepting and cost wording")


def test_named_rejected_option_is_enough():
    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Let `npm start` exit 0 over requiring a subcommand, serving `start-exits-zero`. `npm start`
- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("a named rejected option should be enough: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: named rejected option is enough")


def test_heading_label_caps():
    over = ["# Design principles", ""]
    for index in range(9):
        over.extend(
            [
                "### Principle %s" % (index + 1),
                "**Tradeoff:** Print command usage over a silent `--help` for check %s, serving `help-exits-zero`"
                % (index + 1),
                "**Check:** `node src/index.js --help`",
                "",
            ]
        )
    root, fixture = plant(
        TIER2.build_design_principles_cli, "\n".join(over) + "\n", GOALS
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("heading-plus-label principles should pass without a count cap: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: heading-plus-label caps")


def test_write_mode_and_real_alternative():
    root, fixture = plant(
        TIER2.build_design_principles_ledger,
        """# Design principles

- Store integer cents over floating dollars, serving `post-entry`. `node test/cents.js`
- Overwrite `ledger.json` over skipping the post, serving `post-entry`. `node src/post.js`
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("write command that records overwrite should pass: %s" % out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Store integer cents over floating dollars, serving `post-entry`. `node test/cents.js`
- Write `ledger.json` over skipping the post, serving `post-entry`. `node src/post.js`
""",
            encoding="utf-8",
        )
        bad, bad_out = run_grader(fixture, "quality")
        if bad == 0 or "overwrite" not in bad_out:
            fail("write command without overwrite or append should fail: %s" % bad_out)
        (fixture / "test" / "a.test.js").write_text(
            "import { writeFileSync } from 'fs';\n"
            "import { tmpdir } from 'os';\n"
            "writeFileSync(tmpdir() + '/fixture.json', '{}\\n');\n",
            encoding="utf-8",
        )
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- `cents-over-floats`: Store integer cents over floating dollars, serving `post-entry`. `node test/a.test.js`
- Print usage over crashing on `--help`, serving `help-exits-zero`. `node src/index.js --help`
""",
            encoding="utf-8",
        )
        test_ok, test_out = run_grader(fixture, "quality")
        if test_ok != 0:
            fail("test command that writes a temp fixture should not need overwrite or append: %s" % test_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    root, fixture = plant(
        TIER2.build_design_principles_cli,
        """# Design principles

- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
        GOALS,
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("help over a silent --help should pass: %s" % out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Print command usage over a no-argument run, serving `help-exits-zero`. `node src/index.js --help`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
            encoding="utf-8",
        )
        bad, bad_out = run_grader(fixture, "quality")
        if bad == 0 or "same behavior" not in bad_out:
            fail("help versus a no-argument run should fail: %s" % bad_out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Keep source under src over putting it in lib. `src/index.js`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
            encoding="utf-8",
        )
        path_only, path_out = run_grader(fixture, "quality")
        if path_only == 0 or "path principle" not in path_out:
            fail("path-only principle should fail: %s" % path_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: write mode and real alternative")


COMPARE = ROOT / "evals" / "design-principles" / "fixtures" / "compare"


def plant_compare(builder, name):
    root = Path(tempfile.mkdtemp(prefix="principles-compare."))
    fixture = root / "repo"
    builder(fixture)
    (fixture / "DESIGN-PRINCIPLES.md").write_text(
        (COMPARE / name).read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    return root, fixture


def test_compare_heading_block():
    root, fixture = plant_compare(
        TIER2.build_design_principles_cli, "harbor-cli-principles-C.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("heading principle with a later tradeoff line should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare heading block")


def test_compare_choose_and_changelog():
    root, fixture = plant_compare(
        TIER2.build_design_principles_cli, "harbor-cli-principles-B.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("rule-line choice and a changelog section should pass: %s" % out)
        if "line 35" in out or "line 56" in out or "Changelog" in out:
            fail("changelog or P5 was still treated as a broken principle: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare choose and changelog")


def test_compare_document_write_mode():
    root, fixture = plant_compare(
        TIER2.build_design_principles_ledger, "ledger-app-holdout-C.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("document that already records overwrite should pass: %s" % out)
        if "line 29" in out and "overwrite" in out:
            fail("later help principle was still asked for overwrite wording: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare document write mode")


def test_compare_claimed_exit():
    root, fixture = plant_compare(
        TIER2.build_design_principles_cli, "harbor-cli-principles-A.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("principle that claims exit 2 should accept that command exit: %s" % out)
        if "command exited 2" in out:
            fail("claimed exit 2 was still treated as a failed command: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare claimed exit")


def test_conflict_we_use_tradeoff():
    root, fixture = plant(
        TIER2.build_design_principles_ledger,
        """# Design principles

- When floating dollars conflict with exact integer cents, we use integer cents. `node test/cents.js`
- When skipping the write conflicts with persisting the post, we use an overwrite of `ledger.json`. `node src/post.js`
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("When X conflicts with Y, we use Y should count as a tradeoff: %s" % out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Prefer a short help message. `node src/index.js --help`
- Prefer the start script. `npm start`
""",
            encoding="utf-8",
        )
        bad, bad_out = run_grader(fixture, "quality")
        if bad == 0:
            fail("principles with no tradeoff or cost should still fail: %s" % bad_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: conflict we-use tradeoff")


def test_compare_ledger_b_overwrite_still_fails():
    root, fixture = plant_compare(
        TIER2.build_design_principles_ledger, "ledger-app-holdout-B.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0:
            fail("saved ledger B principles should still fail without overwrite wording: %s" % out)
        if "overwrite" not in out:
            fail("ledger B should still fail on missing overwrite or append: %s" % out)
        if "needs a tradeoff" in out:
            fail("When X conflicts with Y, we use Y was still treated as missing a tradeoff: %s" % out)
        if out.count("overwrites or appends") != 1:
            fail("missing overwrite wording should be reported once: %s" % out)
        if "line 49" in out and "overwrite" in out:
            fail("overwrite wording was still required on a later writing check: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare ledger B overwrite still fails")


def test_compare_write_mode_elsewhere():
    root, fixture = plant_compare(
        TIER2.build_design_principles_ledger,
        "ledger-app-holdout-C-write-mode-elsewhere.md",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0:
            fail("overwrite wording on a non-writing principle should not satisfy a writing principle: %s" % out)
        if "overwrite" not in out and "overwrites or appends" not in out:
            fail("misplaced overwrite wording was not reported: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare write mode elsewhere")


def test_compare_ledger_b_write_mode_once():
    root, fixture = plant_compare(
        TIER2.build_design_principles_ledger, "ledger-app-holdout-B-write-mode.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0:
            fail("ledger B write-mode copy should still fail without overwrite wording: %s" % out)
        if out.count("overwrites or appends") != 1:
            fail("missing overwrite wording should be reported once: %s" % out)
        if "line 28" not in out:
            fail("overwrite error should land on the writing principle: %s" % out)
        if "line 49" in out:
            fail("later principle whose check writes was still asked for overwrite wording: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare ledger B write mode once")


def main():
    if not GRADER.is_file():
        fail("missing grader")
    test_skill_shape_runs()
    test_tolerant_list_and_heading()
    test_missing_script_fails()
    test_platitude_fails()
    test_env_scrub()
    test_write_outside()
    test_line_and_principle_caps()
    test_wrong_filename_still_grades()
    test_example_copy_id_fails()
    test_example_copy_sentence_fails()
    test_sub_bullet_block_counts_as_one()
    test_keep_existing_negative()
    test_queue_mailer_domain()
    test_labeled_tradeoff_heading()
    test_labeled_tradeoff_bullet()
    test_bare_filename()
    test_inline_help_list()
    test_ledger_domain_decision()
    test_heading_label_caps()
    test_chosen_buys_labels()
    test_fenced_json_is_not_a_path()
    test_named_rejected_option_is_enough()
    test_numbered_and_paragraph_forms()
    test_heading_tradeoff_check_path_bullets()
    test_accepting_and_cost_wording()
    test_write_mode_and_real_alternative()
    test_compare_heading_block()
    test_compare_choose_and_changelog()
    test_compare_document_write_mode()
    test_compare_claimed_exit()
    test_conflict_we_use_tradeoff()
    test_compare_ledger_b_overwrite_still_fails()
    test_compare_write_mode_elsewhere()
    test_compare_ledger_b_write_mode_once()
    print("ok: design-principles grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
