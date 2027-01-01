#!/usr/bin/env python3
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "skills" / "engineering" / "design-principles" / "scripts" / "check-principles.py"
GOALS = """# Goals

## Project

- `start-exits-zero`: `npm start` exits 0. `npm start`

## cli

- `help-exits-zero`: `node src/index.js --help` exits 0 and prints usage. `node src/index.js --help`
"""


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def plant(principles_text, extra=None):
    root = Path(tempfile.mkdtemp(prefix="principles-check."))
    fixture = root / "repo"
    fixture.mkdir()
    (fixture / "src").mkdir()
    (fixture / "src" / "index.js").write_text("console.log('usage: harbor-cli')\n", encoding="utf-8")
    (fixture / "package.json").write_text('{"name":"harbor-cli"}\n', encoding="utf-8")
    (fixture / "DESIGN-PRINCIPLES.md").write_text(principles_text, encoding="utf-8")
    (fixture / "GOALS.md").write_text(GOALS, encoding="utf-8")
    if extra:
        extra(fixture)
    return root, fixture


def run_check(fixture):
    proc = subprocess.run(
        [sys.executable, str(CHECK), str(fixture)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def test_labeled_tradeoffs():
    root, fixture = plant(
        """# Design principles

- `usage-over-silence`: **Tradeoff:** Print command usage vs a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- `start-must-run`: **Chose:** Keep the start script passing. **Gave up:** a broken entry, serving `start-exits-zero`. `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("labeled Tradeoff/Chose/Gave up should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker labeled tradeoffs")


def test_heading_label_block():
    root, fixture = plant(
        """# Design principles

### Help command
**Chose:** Print command usage, serving `help-exits-zero`
**Gave up:** a silent `--help`
**Check:** `node src/index.js --help`

### Start command
**Tradeoff:** Keep the start script passing vs a broken entry, serving `start-exits-zero`
**Check:** `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("heading-plus-label blocks should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker heading-plus-label")


def test_heading_label_caps():
    over = ["# Design principles", ""]
    for index in range(9):
        over.extend(
            [
                "### Principle %s" % (index + 1),
                "**Tradeoff:** Keep check %s over skipping it, serving `start-exits-zero`"
                % (index + 1),
                "**Check:** `npm start`",
                "",
            ]
        )
    root, fixture = plant("\n".join(over) + "\n")
    try:
        status, out = run_check(fixture)
        if status == 0 or "cap is 8" not in out:
            fail("heading-plus-label principle cap should fail: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)

    long_lines = [
        "# Design principles",
        "",
        "### Help command",
        "**Tradeoff:** Print command usage vs a silent `--help`, serving `help-exits-zero`",
        "**Check:** `node src/index.js --help`",
        "",
        "### Start command",
        "**Tradeoff:** Keep the start script passing vs a broken entry, serving `start-exits-zero`",
        "**Check:** `npm start`",
        "",
        "The help path costs a noisier success. The start path does not prove help.",
    ]
    while len(long_lines) <= 32:
        long_lines.append("Extra explanation line %s." % len(long_lines))
    root, fixture = plant("\n".join(long_lines) + "\n")
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("heading-plus-label file longer than 32 lines should pass: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker heading-plus-label caps")


def test_bare_filename():
    root, fixture = plant(
        """# Design principles

- `usage-over-silence`: Print command usage over a silent `--help`, serving `help-exits-zero`. `index.js`
- `start-must-run`: Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("bare index.js should resolve to src/index.js: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker bare filename")


def test_chosen_buys_labels():
    root, fixture = plant(
        """# Design principles

- `usage-over-silence`: **Chosen:** Print command usage. **Given up:** a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- `start-must-run`: **Buys:** a passing start script. **Costs:** a broken entry, serving `start-exits-zero`. `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("Chosen/Given up and Buys/Costs should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker chosen and buys labels")


def test_fenced_json_is_not_a_path():
    root, fixture = plant(
        """# Design principles

- `usage-over-silence`: Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`

```json
{"out": "missing-ledger.json"}
```

- `start-must-run`: Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("fenced JSON should not fail path resolution: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker fenced json ignored")


def test_conflict_we_use_tradeoff():
    root, fixture = plant(
        """# Design principles

- `usage-over-silence`: When a silent `--help` conflicts with printed usage, we use printed usage, serving `help-exits-zero`. `node src/index.js --help`
- `start-must-run`: When a broken entry conflicts with a passing start script, we keep the start script, serving `start-exits-zero`. `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("When X conflicts with Y, we use Y should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker conflict we-use tradeoff")


def test_default_and_invariant():
    root, fixture = plant(
        """# Design principles

- `help-must-print`: `--help` must exit 0 and print usage, serving `help-exits-zero`. `node src/index.js --help`
- `start-default`: Default to a passing start script, serving `start-exits-zero`. `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("defaults and hard invariants should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker default and invariant")


def test_numbered_list():
    root, fixture = plant(
        """# Design principles

1. **Usage over silence.** Pick printed usage over a silent exit, serving `help-exits-zero`. Check: `node src/index.js --help`
2. **Start runs.** Always keep start exiting 0, serving `start-exits-zero`. Check: `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("numbered principles should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(
        """# Design principles

1. Write clean code
2. Keep it simple
"""
    )
    try:
        status, out = run_check(fixture)
        if status == 0:
            fail("numbered platitudes should fail the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker numbered list")


def test_paragraph_form():
    root, fixture = plant(
        """# Design principles

Pick printed usage over a silent exit, serving `help-exits-zero`. Check: `node src/index.js --help`

Always keep start exiting 0, serving `start-exits-zero`. Check: `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("paragraph principles should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(
        """# Design principles

Write clean code.

Keep it simple.
"""
    )
    try:
        status, out = run_check(fixture)
        if status == 0:
            fail("paragraph platitudes should fail the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker paragraph form")


def test_heading_tradeoff_check_path_bullets():
    root, fixture = plant(
        """# Design principles

## Help command

- Tradeoff: Print command usage over a silent `--help`, serving `help-exits-zero`
- Check: `node src/index.js --help`
- Path: `src/index.js`

## Start command

- Tradeoff: Keep the start script passing over a broken entry, serving `start-exits-zero`
- Check: `npm start`
- Path: `package.json`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("heading plus Tradeoff/Check/Path bullets should pass as one principle each: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(
        """# Design principles

## Help command

- Tradeoff: Print command usage over a silent `--help`, serving `help-exits-zero`
- Path: `src/index.js`

## Start command

- Tradeoff: Keep the start script passing over a broken entry, serving `start-exits-zero`
- Path: `package.json`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("heading bullets with a repo path should still count as one principle: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker heading tradeoff check path bullets")


COST_GOALS = """# Goals

## Project

- `start-ok`: `npm start` succeeds. `npm start`

## cli

- `help-ok`: `node src/index.js --help` succeeds and shows usage. `node src/index.js --help`
"""


def test_accepting_and_cost_wording():
    root, fixture = plant(
        """# Design principles

- Store usage text, accepting that `--help` is noisier than a silent success, serving `help-ok`. `node src/index.js --help`
- Keep the start script, at the cost of not proving help, serving `start-ok`. `npm start`
"""
    )
    try:
        (fixture / "GOALS.md").write_text(COST_GOALS, encoding="utf-8")
        status, out = run_check(fixture)
        if status != 0:
            fail("accepting that / at the cost of should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(
        """# Design principles

- Print usage on `--help`. This choice gives up a silent success, serving `help-ok`. `node src/index.js --help`
- Keep the start script. This choice gives up dropping start, serving `start-ok`. `npm start`
"""
    )
    try:
        (fixture / "GOALS.md").write_text(COST_GOALS, encoding="utf-8")
        status, out = run_check(fixture)
        if status != 0:
            fail("natural gives-up wording should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    root, fixture = plant(
        """# Design principles

- Prefer a short help message, serving `help-ok`. `node src/index.js --help`
- Prefer the start script, serving `start-ok`. `npm start`
"""
    )
    try:
        (fixture / "GOALS.md").write_text(COST_GOALS, encoding="utf-8")
        status, out = run_check(fixture)
        if status == 0:
            fail("principles with no tradeoff or cost should fail the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker accepting and cost wording")


def test_plain_bullet_form():
    root, fixture = plant(
        """# Design principles

- Pick printed usage over a silent exit, serving `help-exits-zero`. Check: `node src/index.js --help`
- Always keep start exiting 0, serving `start-exits-zero`. Check: `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("plain bullet principles should pass the checker: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker plain bullets")


def test_inline_help_list():
    root, fixture = plant(
        """# Design principles

- `usage-over-silence`: Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- usage: harbor-cli
- options: --help
- `start-must-run`: Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
"""
    )
    try:
        status, out = run_check(fixture)
        if status != 0:
            fail("inline help list should stay inside one principle: %s" % out)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker inline help list")


def test_write_mode_alternative_and_path():
    root, fixture = plant(
        """# Design principles

- Store integer cents over floating dollars, serving `start-exits-zero`. `node test/cents.js`
- Overwrite `ledger.json` over skipping the post, serving `start-exits-zero`. `node src/post.js`
"""
    )
    try:
        (fixture / "src" / "post.js").write_text(
            "import { writeFileSync } from 'fs';\nwriteFileSync('ledger.json', '{}\\n');\n",
            encoding="utf-8",
        )
        (fixture / "test").mkdir()
        (fixture / "test" / "cents.js").write_text("process.exit(0)\n", encoding="utf-8")
        status, out = run_check(fixture)
        if status != 0:
            fail("overwrite wording on a write command should pass the checker: %s" % out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Store integer cents over floating dollars, serving `start-exits-zero`. `node test/cents.js`
- Write `ledger.json` over skipping the post, serving `start-exits-zero`. `node src/post.js`
""",
            encoding="utf-8",
        )
        bad, bad_out = run_check(fixture)
        if bad == 0 or "overwrite" not in bad_out:
            fail("write command without overwrite or append should fail the checker: %s" % bad_out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
            encoding="utf-8",
        )
        help_ok, help_out = run_check(fixture)
        if help_ok != 0:
            fail("help over a silent --help should pass the checker: %s" % help_out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Print command usage over a no-argument run, serving `help-exits-zero`. `node src/index.js --help`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
            encoding="utf-8",
        )
        fake, fake_out = run_check(fixture)
        if fake == 0 or "same behavior" not in fake_out:
            fail("help versus a no-argument run should fail the checker: %s" % fake_out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Keep source under src over putting it in lib, serving `start-exits-zero`. `src/index.js`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
            encoding="utf-8",
        )
        path_only, path_out = run_check(fixture)
        if path_only == 0 or "path principle" not in path_out:
            fail("path-only principle should fail the checker: %s" % path_out)
        (fixture / "test" / "a.test.js").write_text(
            "import { writeFileSync } from 'fs';\n"
            "import { tmpdir } from 'os';\n"
            "writeFileSync(tmpdir() + '/fixture.json', '{}\\n');\n",
            encoding="utf-8",
        )
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- `cents-over-floats`: Store integer cents over floating dollars, serving `start-exits-zero`. `node test/a.test.js`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
            encoding="utf-8",
        )
        test_ok, test_out = run_check(fixture)
        if test_ok != 0:
            fail("test command that writes a temp fixture should not need overwrite or append: %s" % test_out)
        (fixture / "src" / "scratch.js").write_text(
            "import { writeFileSync } from 'fs';\n"
            "import { tmpdir } from 'os';\n"
            "writeFileSync(tmpdir() + '/scratch.json', '{}\\n');\n",
            encoding="utf-8",
        )
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Store integer cents over floating dollars, serving `start-exits-zero`. `node src/scratch.js`
- Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
""",
            encoding="utf-8",
        )
        temp_ok, temp_out = run_check(fixture)
        if temp_ok != 0:
            fail("command that writes only a temp file should not need overwrite or append: %s" % temp_out)
        (fixture / "DESIGN-PRINCIPLES.md").write_text(
            """# Design principles

- Print command usage over a silent `--help`. Help must not overwrite the previous usage line. `node src/index.js --help`
- Write `ledger.json` over skipping the post, serving `start-exits-zero`. `node src/post.js`
""",
            encoding="utf-8",
        )
        elsewhere, elsewhere_out = run_check(fixture)
        if elsewhere == 0 or "overwrite" not in elsewhere_out:
            fail(
                "overwrite wording on a help principle should not satisfy a writing principle: %s"
                % elsewhere_out
            )
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("ok: checker write mode alternative and path")


def main():
    if not CHECK.is_file():
        fail("missing checker")
    test_labeled_tradeoffs()
    test_heading_label_block()
    test_heading_label_caps()
    test_bare_filename()
    test_chosen_buys_labels()
    test_fenced_json_is_not_a_path()
    test_conflict_we_use_tradeoff()
    test_default_and_invariant()
    test_inline_help_list()
    test_numbered_list()
    test_paragraph_form()
    test_plain_bullet_form()
    test_heading_tradeoff_check_path_bullets()
    test_accepting_and_cost_wording()
    test_write_mode_alternative_and_path()
    print("ok: design-principles checker tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
