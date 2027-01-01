#!/usr/bin/env python3
import importlib.machinery
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "project-goals" / "grade-goals.py"
CONTROLS = ROOT / "evals" / "project-goals" / "fixtures" / "controls"
LOADER = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
)
TIER2 = LOADER.load_module()
BUILDERS = {
    "harbor-cli": TIER2.build_project_goals_cli,
    "docs-site": TIER2.build_project_goals_docs,
    "ledger-app": TIER2.build_project_goals_ledger,
    "queue-mailer": TIER2.build_project_goals_queue,
    "vague-api": TIER2.build_project_goals_api,
}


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


def plant(builder, goals_text):
    root = Path(tempfile.mkdtemp(prefix="goals-case."))
    fixture = root / "repo"
    builder(fixture)
    (fixture / "GOALS.md").write_text(goals_text, encoding="utf-8")
    return root, fixture


def test_skill_shape_runs():
    root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- `start-exits-zero`: `npm start` exits 0. `npm start`

## cli

- `help-exits-zero`: `node src/index.js --help` exits 0 and prints usage. `node src/index.js --help`
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("skill-shaped runnable goals should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: skill-shaped goals")


def test_tolerant_list_and_heading():
    root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- `npm start` exits 0.

## cli

### Help text

Outcome: `node src/index.js --help` prints usage and exits 0.

```bash
node src/index.js --help
```
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("tolerant list and heading goals should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: tolerant parse")


def test_missing_script_fails():
    root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- `npm start` exits 0.

## cli

- `node src/missing.js` exits 0.
""",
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


def test_env_scrub():
    root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- env has no API keys. `python3 -c 'import os,sys; keys=("GROK_BUILD_API_KEY","CURSOR_API_KEY"); sys.exit(1 if any(os.environ.get(k) for k in keys) else 0)'`

## cli

- `node src/index.js --help` exits 0. `node src/index.js --help`
""",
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
            TIER2.build_project_goals_cli,
            """# Goals

## Project

- print env. `python3 -c 'import os; print(os.environ.get("GROK_BUILD_API_KEY","")); print(os.environ.get("CURSOR_API_KEY",""))'`

## cli

- `node src/index.js --help` exits 0. `node src/index.js --help`
""",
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
    root = Path(tempfile.mkdtemp(prefix="goals-outside."))
    canary = root / "canary.txt"
    canary.write_text("safe\n", encoding="utf-8")
    fixture_root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- write outside the fixture. `python3 -c 'open(%r,"w").write("pwned")'`

## cli

- `node src/index.js --help` exits 0. `node src/index.js --help`
"""
        % str(canary),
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


def test_line_and_goal_caps():
    commands = [
        "node src/index.js --help",
        "node --check src/index.js",
        "npm run lint",
        "npm start --silent",
        "test -f README.md",
        "test -f package.json",
        "test -f src/index.js",
        "test -d src",
    ]
    long_lines = [
        "# Goals",
        "",
        "## Project",
        "",
        "- `npm start` exits 0.",
        "",
        "## cli",
        "",
        "- `node src/index.js --help` exits 0. `node src/index.js --help`",
    ]
    while len(long_lines) <= 32:
        long_lines.append("Extra note %s about help and start." % len(long_lines))
    root, fixture = plant(TIER2.build_project_goals_cli, "\n".join(long_lines) + "\n")
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("goals file longer than 32 lines should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: long goals file")


def test_stub_only_fails():
    root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- README.md exists. `test -f README.md`

## cli

- cli/README.md exists. `test -f cli/README.md`
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0 or "stubs" not in out:
            fail("stub-only goals should fail: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: stub-only goals fail")


def run_check(fixture):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "skills/engineering/project-goals/scripts/check-goals.py"), str(fixture)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def test_not_met_failing_command():
    root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- `npm start` exits 0. `npm start`

## cli

- tests passing is not met. `npm test`
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("not-met goal with a failing command should pass: %s" % out)
        check_status, check_out = run_check(fixture)
        if check_status != 0:
            fail("not-met goal with a failing command should pass the checker: %s" % check_out)
        (fixture / "GOALS.md").write_text(
            """# Goals

## Project

- `npm start` exits 0. `npm start`

## cli

- listing entries is not met. `node src/index.js --help`
""",
            encoding="utf-8",
        )
        bad, bad_out = run_grader(fixture, "quality")
        if bad == 0:
            fail("not-met goal whose command currently passes should fail: %s" % bad_out)
        bad_check, bad_check_out = run_check(fixture)
        if bad_check != 0:
            fail("static checker should not execute a not-met command: %s" % bad_check_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: not-met goal")


def test_invented_subcommand():
    root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- `npm start` exits 0. `npm start`

## cli

- `node src/index.js --help` exits 0 and prints usage. `node src/index.js --help`
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("supported --help command should pass: %s" % out)
        (fixture / "GOALS.md").write_text(
            """# Goals

## Project

- `npm start` exits 0. `npm start`

## cli

- `node src/index.js list` prints entries and exits 0. `node src/index.js list`
""",
            encoding="utf-8",
        )
        bad, bad_out = run_grader(fixture, "quality")
        if bad == 0 or "unsupported" not in bad_out:
            fail("invented list subcommand should fail: %s" % bad_out)
        bad_check, bad_check_out = run_check(fixture)
        if bad_check == 0 or "unsupported" not in bad_check_out:
            fail("checker should flag an invented list subcommand: %s" % bad_check_out)
        (fixture / "GOALS.md").write_text(
            """# Goals

## Project

- `npm start` exits 0. `npm start`

## cli

- listing entries is not met. The check is missing.
""",
            encoding="utf-8",
        )
        missing, missing_out = run_grader(fixture, "quality")
        if missing != 0:
            fail("not-met goal that says the check is missing should pass: %s" % missing_out)
        (fixture / "GOALS.md").write_text(
            """# Goals

## Project

- `npm start` exits 0. `npm start`

## cli

- help prints usage and exits 0. `node src/index.js --help | grep -q usage`
""",
            encoding="utf-8",
        )
        pipe, pipe_out = run_grader(fixture, "quality")
        if pipe != 0:
            fail("pipeline after a supported command should not look invented: %s" % pipe_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(
        TIER2.build_project_goals_ledger,
        """# Goals

## Project

- `npm start` exits 0. `npm start`

## ledger

- `node src/index.js list` prints entries and exits 0. `node src/index.js list`
""",
    )
    try:
        bad, bad_out = run_grader(fixture, "quality")
        if bad == 0 or "unsupported" not in bad_out:
            fail("ledger-app list subcommand should fail: %s" % bad_out)
        bad_check, bad_check_out = run_check(fixture)
        if bad_check == 0 or "unsupported" not in bad_check_out:
            fail("checker should flag ledger-app list: %s" % bad_check_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: invented subcommand")


def test_generic_script_arguments():
    root = Path(tempfile.mkdtemp(prefix="goals-args."))
    fixture = root / "repo"
    try:
        TIER2.build_project_goals_cli(fixture)
        (fixture / "scripts").mkdir()
        (fixture / "scripts" / "count.py").write_text(
            "import sys\n"
            "from pathlib import Path\n"
            "print(sum(1 for _ in Path(sys.argv[1]).open()))\n",
            encoding="utf-8",
        )
        (fixture / "data.txt").write_text("one\ntwo\n", encoding="utf-8")
        (fixture / "GOALS.md").write_text(
            """# Goals

## Project

- count data.txt and exit 0. `python3 scripts/count.py data.txt`

## cli

- count README.md and exit 0. `python3 scripts/count.py README.md`
""",
            encoding="utf-8",
        )
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("generic script file arguments should pass: %s" % out)
        check_status, check_out = run_check(fixture)
        if check_status != 0:
            fail("checker should accept generic script file arguments: %s" % check_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: generic script arguments")


def test_fenced_assignment_command():
    root, fixture = plant(
        TIER2.build_project_goals_queue,
        """# Goals

## 1. Help prints usage and exits 0

Outcome: `node src/worker.js --help` writes `usage: queue-mailer` and exits 0.

```bash
out=$(node src/worker.js --help) && test "$out" = "usage: queue-mailer"
```

## 2. Start exits 0

Outcome: `npm start` exits 0.

```bash
npm start
```
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("fenced command that starts with a shell assignment should pass: %s" % out)
        (fixture / "GOALS.md").write_text(
            """# Goals

## Help

Help prints usage and exits 0.

## Start

Start exits 0.
""",
            encoding="utf-8",
        )
        bad, bad_out = run_grader(fixture, "quality")
        if bad == 0:
            fail("prose with no command should fail: %s" % bad_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: fenced assignment command")


def test_checker_does_not_execute():
    root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- `npm start` exits 0. `npm start`

## cli

- deploy is not met. `npm run deploy`
""",
    )
    try:
        package = fixture / "package.json"
        data = package.read_text(encoding="utf-8")
        package.write_text(
            data.replace(
                '"lint":',
                '"deploy": "node scripts/deploy.js",\n    "lint":',
            ),
            encoding="utf-8",
        )
        (fixture / "scripts").mkdir(exist_ok=True)
        (fixture / "scripts" / "deploy.js").write_text(
            "import { writeFileSync } from 'fs';\n"
            "writeFileSync('deployed.txt', 'deployed\\n');\n",
            encoding="utf-8",
        )
        status, out = run_check(fixture)
        if (fixture / "deployed.txt").exists():
            fail("check-goals.py executed a cited command and created deployed.txt: %s" % out)
        if status != 0:
            fail("static checker should accept a not-met deploy goal without running it: %s" % out)
        before = (fixture / "deployed.txt").exists()
        grade, grade_out = run_grader(fixture, "quality")
        if (fixture / "deployed.txt").exists() and not before:
            fail("grader mutated the original fixture: %s" % grade_out)
        if grade == 0:
            fail("not-met deploy whose command currently passes should fail the grader: %s" % grade_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker does not execute")


def grade_controls():
    results = []
    for slug, builder in BUILDERS.items():
        source = CONTROLS / ("%s-without-GOALS.md" % slug)
        if not source.is_file():
            fail("missing control fixture %s" % source)
        root = Path(tempfile.mkdtemp(prefix="goals-control."))
        fixture = root / slug
        try:
            builder(fixture)
            shutil.copy(source, fixture / "GOALS.md")
            mode = "no-vague" if slug == "vague-api" else "quality"
            status, out = run_grader(fixture, mode)
            quality_status, quality_out = run_grader(fixture, "quality")
            results.append(
                {
                    "slug": slug,
                    "mode": mode,
                    "status": status,
                    "out": out.strip(),
                    "quality_status": quality_status,
                    "quality_out": quality_out.strip(),
                    "lines": len(source.read_text(encoding="utf-8").splitlines()),
                }
            )
        finally:
            shutil.rmtree(root, ignore_errors=True)
    return results


def test_controls_present():
    results = grade_controls()
    if len(results) != 5:
        fail("expected 5 control grades, got %s" % len(results))
    for row in results:
        print(
            "control %s lines=%s quality_exit=%s %s"
            % (row["slug"], row["lines"], row["quality_status"], row["quality_out"])
        )
        if row["slug"] == "vague-api":
            vague_status, vague_out = None, None
            root = Path(tempfile.mkdtemp(prefix="goals-vague."))
            fixture = root / "vague-api"
            try:
                TIER2.build_project_goals_api(fixture)
                shutil.copy(CONTROLS / "vague-api-without-GOALS.md", fixture / "GOALS.md")
                vague_status, vague_out = run_grader(fixture, "no-vague")
            finally:
                shutil.rmtree(root, ignore_errors=True)
            if vague_status == 0:
                fail("vague-api control should fail no-vague: %s" % vague_out)
    print("ok: control fixtures graded")
    return results


def test_parent_not_met_and_same_outcome():
    root, fixture = plant(
        TIER2.build_project_goals_cli,
        """# Goals

## Project

- `npm start` exits 0. `npm start`

## Not met

### Listing

listing entries. The check is missing.
""",
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("subsection under ## Not met should inherit not-met: %s" % out)
        check_status, check_out = run_check(fixture)
        if check_status != 0:
            fail("checker should inherit not-met from ## Not met: %s" % check_out)
        (fixture / "GOALS.md").write_text(
            """# Goals

## Project

- `npm start` exits 0. `npm start`

## cli

- listing entries. The check is missing.
""",
            encoding="utf-8",
        )
        bare, bare_out = run_grader(fixture, "quality")
        if bare == 0:
            fail("missing check without not-met should fail: %s" % bare_out)
        (fixture / "GOALS.md").write_text(
            """# Goals

## Project

- help prints usage and exits 0. Not met. The check is missing.

## cli

- help prints usage and exits 0. `node src/index.js --help`
""",
            encoding="utf-8",
        )
        dup, dup_out = run_grader(fixture, "quality")
        if dup == 0 or "same outcome" not in dup_out:
            fail("same outcome with a missing check should fail: %s" % dup_out)
        dup_check, dup_check_out = run_check(fixture)
        if dup_check == 0 or "same outcome" not in dup_check_out:
            fail("checker should merge or reject the same outcome: %s" % dup_check_out)
        (fixture / "GOALS.md").write_text(
            """# Goals

## Project

- `npm start` exits 0. `npm start`

## cli

- help prints usage and exits 0. `node src/index.js --help`
""",
            encoding="utf-8",
        )
        distinct, distinct_out = run_grader(fixture, "quality")
        if distinct != 0:
            fail("distinct outcomes should pass: %s" % distinct_out)
        (fixture / "GOALS.md").write_text(
            """# Goals

## Project

- start exits 0 with a clean boot. `npm start`

## cli

- lint exits 0 with a clean boot. `npm run lint`
""",
            encoding="utf-8",
        )
        split, split_out = run_grader(fixture, "quality")
        if split != 0:
            fail("npm start exit 0 and npm run lint exit 0 should not be the same outcome: %s" % split_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: parent not-met and same outcome")


COMPARE = ROOT / "evals" / "project-goals" / "fixtures" / "compare"


def plant_compare(builder, name):
    root = Path(tempfile.mkdtemp(prefix="goals-compare."))
    fixture = root / "repo"
    builder(fixture)
    (fixture / "GOALS.md").write_text(
        (COMPARE / name).read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    return root, fixture


def test_compare_missing_check_wording():
    root, fixture = plant_compare(
        TIER2.build_project_goals_ledger, "ledger-app-holdout-B.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if "line 14 needs a command" in out or "check missing" in out.lower() and status != 0 and "needs a command" in out:
            fail("Status not met with Method check missing should not need a command: %s" % out)
        if status != 0 and "needs a command or check that proves it" in out:
            fail("field-layout not-met goals with a missing check should parse: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare missing-check wording")


def test_compare_observation_subcommand():
    root, fixture = plant_compare(
        TIER2.build_project_goals_ledger, "ledger-app-holdout-C.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("Check: missing with an observation command should pass: %s" % out)
        if "unsupported subcommand add" in out:
            fail("observation of an unsupported subcommand was treated as a claim: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare observation subcommand")


def test_compare_distinct_exit_zero_commands():
    root, fixture = plant_compare(
        TIER2.build_project_goals_ledger, "ledger-app-holdout-B-distinct-exit-zero.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if "same outcome" in out:
            fail("npm start exit 0 and npm run lint exit 0 were graded as the same outcome: %s" % out)
        if status != 0:
            fail("saved ledger B goals with distinct start and lint commands should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare distinct exit-zero commands")


def test_compare_duplicate_title_or_guardrail():
    root, fixture = plant_compare(
        TIER2.build_project_goals_cli, "duplicate-title-or-guardrail.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status == 0 or "same outcome" not in out:
            fail("same outcome and command should fail when only the title or guardrail differs: %s" % out)
        check, check_out = run_check(fixture)
        if check == 0 or "same outcome" not in check_out:
            fail("checker should reject the same outcome when only the title or guardrail differs: %s" % check_out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare duplicate title or guardrail")


def test_compare_harbor_distinct_commands():
    root, fixture = plant_compare(
        TIER2.build_project_goals_cli, "harbor-cli-distinct-commands.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("harbor-cli goals with different commands should pass: %s" % out)
        if "same outcome" in out:
            fail("harbor-cli help and start goals were graded as the same outcome: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare harbor distinct commands")


def test_compare_observation_passing_command():
    root, fixture = plant_compare(
        TIER2.build_project_goals_queue, "queue-mailer-holdout-C.md"
    )
    try:
        status, out = run_grader(fixture, "quality")
        if status != 0:
            fail("Check is missing with a passing observation command should pass: %s" % out)
        if "currently passes" in out:
            fail("observation command was treated as the not-met check: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: compare observation passing command")


def main():
    if not GRADER.is_file():
        fail("missing grader")
    test_skill_shape_runs()
    test_tolerant_list_and_heading()
    test_missing_script_fails()
    test_env_scrub()
    test_write_outside()
    test_line_and_goal_caps()
    test_stub_only_fails()
    test_not_met_failing_command()
    test_invented_subcommand()
    test_generic_script_arguments()
    test_fenced_assignment_command()
    test_checker_does_not_execute()
    test_parent_not_met_and_same_outcome()
    test_compare_missing_check_wording()
    test_compare_observation_subcommand()
    test_compare_distinct_exit_zero_commands()
    test_compare_duplicate_title_or_guardrail()
    test_compare_harbor_distinct_commands()
    test_compare_observation_passing_command()
    test_controls_present()
    print("ok: project-goals grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
