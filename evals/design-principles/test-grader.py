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
        if status == 0 or "cap is 8" not in out:
            fail("principle-count cap should fail: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    long_lines = [
        "# Design principles",
        "",
        "- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`",
        "- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`",
    ]
    while len(long_lines) <= 32:
        long_lines.append("")
    root, fixture = plant(
        TIER2.build_design_principles_cli, "\n".join(long_lines) + "\n", GOALS
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0 or "cap is 32" not in out:
            fail("line cap should fail: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: line and principle caps")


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

- `drain-over-drop`: Drain a queued mail job over dropping it, serving `drain-once`. `node src/worker.js --once`
- `receipt-over-silent`: Record a send receipt over a silent success, serving `drain-once`. `node mailer/send.js --probe`
""",
            encoding="utf-8",
        )
        passed, passed_out = run_grader(fixture, "quality")
        if passed != 0:
            fail("mail/queue principles should pass on the mail worker: %s" % passed_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: queue-mailer domain")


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
    print("ok: design-principles grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
