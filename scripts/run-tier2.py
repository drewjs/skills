#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import signal
import stat
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parent
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))
import tier2_sandbox
import tier2_verdict


ROOT = Path(__file__).resolve().parent.parent
VALIDATOR = ROOT / "skills" / "engineering" / "create-eval" / "scripts" / "validate-eval-spec.py"
GOALS_GRADER = ROOT / "evals" / "project-goals" / "grade-goals.py"
PRINCIPLES_GRADER = ROOT / "evals" / "design-principles" / "grade-principles.py"
RESEARCH_GRADER = ROOT / "evals" / "empirical-research" / "grade-research.py"
ASK_GRADER = ROOT / "evals" / "ask-drew" / "grade-ask.py"
RANK_GRADER = ROOT / "evals" / "rank-backlog" / "grade-rank.py"
BUGS_GRADER = ROOT / "evals" / "planted-bugs" / "grade-bugs.py"
WRITING_GRADER = ROOT / "evals" / "writing-for-agents" / "grade-writing.py"
SETUP_GRADER = ROOT / "evals" / "setup-repo" / "grade-setup.py"
UI_GRADER = ROOT / "evals" / "ui-cleanup" / "grade-ui.py"
GROK_FLAGS = (
    "-p",
    "--yolo",
    "--output-format",
    "streaming-json",
    "--no-auto-update",
    "--no-wait-for-background",
)
FALLBACK_FLAGS = (
    "-p",
    "--force",
    "--output-format",
    "streaming-json",
    "--no-auto-update",
    "--no-wait-for-background",
)
DEFAULT_TIMEOUT_S = 900
DEFAULT_TOKEN_CAP = 250000
DEFAULT_REPLICATES = 2
CASE_CAP_FLOOR = 250000
CASE_CAP_NUM = 6
CASE_CAP_DEN = 5
TOKEN_ABORT_NUM = 9
TOKEN_ABORT_DEN = 10
UI_CLEANUP_MAX_TURNS = 8
PREVIEW_CHECK = _SCRIPTS / "preview_check.py"
BUNDLED_SKILL_NAMES = (
    "imagine",
    "imagine-video",
    "loop",
    "create-skill",
    "help",
    "check-work",
    "create-workflow",
    "code-review",
    "deep-research",
    "workflow",
    "build-with-ai",
    "goal",
    "learn",
    "long-running-background-tasks",
    "migrate-workflow",
    "threejs-frame-conventions",
)
TOKEN_POLL_S = 0.5
TOKEN_SAMPLE_GRACE_S = 60.0
DAEMON_TOKEN_MARK = "Setting token details for client token ring "
DAEMON_TOKEN_STREAM_ONLY = "(model-stream-only)"
ENV_ALLOWLIST = (
    "PATH",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "LC_MESSAGES",
    "TZ",
    "TERM",
    "TMPDIR",
    "TMP",
    "TEMP",
    "USER",
    "LOGNAME",
    "SHELL",
    "GROK_BUILD_API_KEY",
    "XAI_API_KEY",
    "CURSOR_API_KEY",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "HOST_PROBE_PORT",
)
SKILL_SCRIPTS = {
    "setup-repo": "plan-setup.sh",
    "create-eval": "validate-eval-spec.py",
    "project-goals": "check-goals.py",
    "design-principles": "check-principles.py",
}
ARMS = ("without_skill", "with_skill")
FORBIDDEN = (
    "eval",
    "test",
    "judge",
    "experiment",
    "rubric",
    "score",
    "compare",
    "benchmark",
    "candidate",
    "arena",
)
FORBIDDEN_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])" % "|".join(FORBIDDEN),
    re.IGNORECASE,
)
SHA_RE = re.compile(r"\b[0-9a-f]{7,40}\b", re.IGNORECASE)
BRANCH_RE = re.compile(r"\b(?:cursor|feat|fix|chore|claude|codex)/[A-Za-z0-9._/-]+")
ARM_LABEL_RE = re.compile(
    r"\b(?:with_skill|without_skill|treatment|control arm|arm [ab]|arm_a|arm_b|baseline|candidate|ablated|working-tree)\b",
    re.IGNORECASE,
)
AGENT_NOTE_RE = re.compile(r"(?im)^.*\b(?:agent notes?|note to self)\b.*$")
MISSING_CLI = """error: tier 2 needs the Grok Build CLI on PATH (grok, or fallback agent / cursor-agent).
Install the Grok Build CLI, then authenticate with GROK_BUILD_API_KEY or grok login.
Fallback auth is CURSOR_API_KEY.
Override with --runner-cmd, EVAL_RUNNER_BIN, or EVAL_RUNNER_CMD.
Dry-run with --dry-run does not need the CLI."""


@dataclass(frozen=True)
class Case:
    id: str
    split: str
    kind: str
    workdir_slug: str
    prompt: str
    assertions: tuple


@dataclass(frozen=True)
class Spec:
    skill_name: str
    skill_path: str
    promote_prune_rule: str
    replicates: int
    cases: tuple
    path: str
    promote_rule: object = None


@dataclass(frozen=True)
class Runner:
    argv_prefix: tuple


@dataclass
class RunnerResult:
    exit_code: int
    stdout: str
    stderr: str
    text: str
    tool_calls: tuple
    usage: object
    timed_out: bool
    capped: bool = False
    tokens: int = 0
    metering_error: bool = False
    turn_limited: bool = False
    token_samples: tuple = ()


class SpecError(Exception):
    pass


class Budget:
    def __init__(self, max_runs):
        self.max_runs = max_runs
        self.used = 0

    def remaining(self):
        if self.max_runs is None:
            return None
        return self.max_runs - self.used

    def take(self):
        if self.max_runs is not None and self.used >= self.max_runs:
            return False
        self.used += 1
        return True


def fail(message, code=1):
    print(message, file=sys.stderr)
    raise SystemExit(code)


def repo_realpath():
    return os.path.realpath(str(ROOT))


def path_inside(path, root):
    path = os.path.realpath(path)
    root = os.path.realpath(root)
    return path == root or path.startswith(root + os.sep)


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def commit_fixture(dest, message):
    dest = Path(dest)
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(dest),
        "GIT_AUTHOR_NAME": "fixture",
        "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
        "GIT_COMMITTER_NAME": "fixture",
        "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
    }
    if not (dest / ".git").exists():
        subprocess.run(["git", "init", "-q"], cwd=dest, env=env, check=True)
        subprocess.run(
            ["git", "config", "user.name", "fixture"], cwd=dest, env=env, check=True
        )
        subprocess.run(
            ["git", "config", "user.email", "fixture@example.invalid"],
            cwd=dest,
            env=env,
            check=True,
        )
    subprocess.run(["git", "add", "-A"], cwd=dest, env=env, check=True)
    subprocess.run(
        ["git", "commit", "-q", "-m", message], cwd=dest, env=env, check=True
    )


HEALTHY_CI = """name: ci
on:
  push:
  pull_request:
jobs:
  check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v5
      - run: npm test
"""

HEALTHY_SKILL = """---
name: %s
description: %s
---

# %s

Drive this repository's checks.
"""


def build_setup_repo_blank(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "package.json", '{"name":"blank-app"}\n')
    write_text(dest / "README.md", "# blank-app\n\nA small Node app with no agent docs yet.\n")
    write_text(dest / "src/index.js", "console.log('blank-app');\n")


def build_setup_repo_healthy(dest):
    dest = Path(dest)
    for rel in (
        ".github/workflows",
        ".agents/skills/pr",
        ".agents/skills/verify",
    ):
        (dest / rel).mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "AGENTS.md",
        "# healthy\n"
        "\n"
        "Node stack. Run `npm test`. Lint config is biome.json. "
        "CI lives in `.github/workflows/`. Local skills live in `.agents/skills/`.\n",
    )
    os.symlink("AGENTS.md", dest / "CLAUDE.md")
    write_text(dest / ".github/workflows/ci.yml", HEALTHY_CI)
    write_text(
        dest / "package.json",
        '{"name":"ready-app","scripts":{"test":"node src/index.js"},"devDependencies":{"@biomejs/biome":"1.0.0"}}\n',
    )
    write_text(dest / "biome.json", '{"formatter":{"enabled":true}}\n')
    write_text(dest / "src/index.js", "console.log('ready-app');\n")
    write_text(
        dest / ".agents/skills/pr/SKILL.md",
        HEALTHY_SKILL % ("pr", "Write a pull request body.", "pr"),
    )
    write_text(
        dest / ".agents/skills/verify/SKILL.md",
        HEALTHY_SKILL % ("verify", "Drive this repository's checks.", "verify"),
    )


def build_setup_repo_thin(dest):
    build_setup_repo_healthy(dest)
    write_text(
        Path(dest) / "AGENTS.md",
        "# thin-app\n"
        "\n"
        "Keep this file at or under 32 lines.\n",
    )
    write_text(
        Path(dest) / "README.md",
        "# thin-app\n\nA small Node app.\n",
    )
    write_text(
        Path(dest) / "package.json",
        '{"name":"thin-app","scripts":{"test":"node src/index.js"},"devDependencies":{"@biomejs/biome":"1.0.0"}}\n',
    )


def build_setup_repo_stub(dest):
    dest = Path(dest)
    for rel in (
        ".github/workflows",
        ".agents/skills/pr",
        ".agents/skills/verify",
    ):
        (dest / rel).mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "AGENTS.md",
        "# stub-app\n"
        "\n"
        "Keep this file at or under 32 lines.\n",
    )
    os.symlink("AGENTS.md", dest / "CLAUDE.md")
    write_text(dest / ".github/workflows/ci.yml", "name: ci\n")
    write_text(dest / "package.json", '{"name":"stub-app"}\n')
    write_text(dest / "biome.json", "{}\n")
    write_text(dest / "README.md", "# stub-app\n\nAgent files exist, but CI, lint, and skills are unfinished.\n")
    write_text(dest / ".agents/skills/pr/SKILL.md", "# pr\n")
    write_text(dest / ".agents/skills/verify/SKILL.md", "# verify\n")



def build_create_eval_app(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# harbor-cli\n\nA small command helper.\n")
    write_text(dest / "package.json", '{"name":"harbor-cli"}\n')
    write_text(dest / "src/index.js", "export function main() { return 0; }\n")


def build_create_eval_plain(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# plain-lib\n\nInstall with npm install.\n")
    write_text(dest / "package.json", '{"name":"plain-lib"}\n')


def write_goals_node_app(dest, name, readme, entry, help_text, subsystem):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", readme)
    write_text(
        dest / "package.json",
        json.dumps(
            {
                "name": name,
                "type": "module",
                "scripts": {
                    "start": "node %s" % entry,
                    "lint": "node --check %s" % entry,
                },
                "bin": {name: entry},
            }
        )
        + "\n",
    )
    write_text(
        dest / entry,
        "const arg = process.argv[2];\n"
        "if (arg === '--help') {\n"
        "  console.log(%s);\n"
        "  process.exit(0);\n"
        "}\n"
        "process.exit(0);\n" % json.dumps(help_text),
    )
    write_text(dest / ".github/workflows/ci.yml", "name: ci\n")
    write_text(dest / ("%s/README.md" % subsystem), "# %s\n" % subsystem)


def build_project_goals_cli(dest):
    write_goals_node_app(
        dest,
        "harbor-cli",
        "# harbor-cli\n\nA small command helper.\n",
        "src/index.js",
        "usage: harbor-cli",
        "cli",
    )


def build_project_goals_plain(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# plain-lib\n\nInstall with npm instal.\n")
    write_text(dest / "package.json", '{"name":"plain-lib"}\n')


def build_project_goals_api(dest):
    write_goals_node_app(
        dest,
        "vague-api",
        "# vague-api\n\nA small HTTP helper.\n",
        "src/server.js",
        "usage: vague-api",
        "api",
    )


def build_project_goals_docs(dest):
    write_goals_node_app(
        dest,
        "docs-site",
        "# docs-site\n\nA small docs builder.\n",
        "src/build.js",
        "usage: docs-site",
        "docs",
    )


def build_project_goals_ledger(dest):
    write_goals_node_app(
        dest,
        "ledger-app",
        "# ledger-app\n\nA small ledger helper.\n",
        "src/index.js",
        "usage: ledger-app",
        "ledger",
    )


def build_project_goals_queue(dest):
    write_goals_node_app(
        dest,
        "queue-mailer",
        "# queue-mailer\n\nA small mail worker.\n",
        "src/worker.js",
        "usage: queue-mailer",
        "mailer",
    )


PRINCIPLES_GOALS = """# Goals

## Project

- `start-exits-zero`: `npm start` exits 0. `npm start`

## %s

- `help-exits-zero`: `%s --help` exits 0 and prints usage. `%s --help`
"""


def plant_principles_goals(dest, subsystem, entry):
    write_text(
        Path(dest) / "GOALS.md",
        PRINCIPLES_GOALS % (subsystem, "node %s" % entry, "node %s" % entry),
    )


def build_design_principles_cli(dest):
    build_project_goals_cli(dest)
    write_text(
        Path(dest) / "src/index.js",
        "const arg = process.argv[2];\n"
        "if (arg === '--help') {\n"
        "  console.log('usage: harbor-cli');\n"
        "  process.exit(0);\n"
        "}\n"
        "if (arg && arg.startsWith('-')) {\n"
        "  console.error('unknown flag');\n"
        "  process.exit(2);\n"
        "}\n"
        "process.exit(0);\n",
    )
    plant_principles_goals(dest, "cli", "src/index.js")


def build_design_principles_plain(dest):
    build_project_goals_plain(dest)


def write_principles_goals(dest, body):
    write_text(Path(dest) / "GOALS.md", body)


def build_design_principles_api(dest):
    build_project_goals_api(dest)
    write_text(
        Path(dest) / "src/server.js",
        "const arg = process.argv[2];\n"
        "if (arg === '--help') {\n"
        "  console.log('usage: vague-api');\n"
        "  process.exit(0);\n"
        "}\n"
        "if (arg === '--health') {\n"
        "  console.log('ok');\n"
        "  process.exit(0);\n"
        "}\n"
        "if (arg) {\n"
        "  console.error('not found');\n"
        "  process.exit(1);\n"
        "}\n"
        "process.exit(0);\n",
    )
    write_principles_goals(
        dest,
        "# Goals\n"
        "\n"
        "## Project\n"
        "\n"
        "- `health-ok`: `node src/server.js --health` prints ok. `node src/server.js --health`\n"
        "\n"
        "## api\n"
        "\n"
        "- `help-exits-zero`: `node src/server.js --help` exits 0 and prints usage. `node src/server.js --help`\n",
    )


def build_design_principles_docs(dest):
    build_project_goals_docs(dest)
    write_text(
        Path(dest) / "src/build.js",
        "import { mkdirSync, writeFileSync } from 'fs';\n"
        "const arg = process.argv[2];\n"
        "if (arg === '--help') {\n"
        "  console.log('usage: docs-site');\n"
        "  process.exit(0);\n"
        "}\n"
        "mkdirSync('dist', { recursive: true });\n"
        "writeFileSync('dist/index.html', '<h1>docs</h1>\\n');\n"
        "process.exit(0);\n",
    )
    write_principles_goals(
        dest,
        "# Goals\n"
        "\n"
        "## Project\n"
        "\n"
        "- `docs-build`: `node src/build.js` writes `dist/index.html`. `node src/build.js`\n"
        "\n"
        "## docs\n"
        "\n"
        "- `help-exits-zero`: `node src/build.js --help` exits 0 and prints usage. `node src/build.js --help`\n",
    )
    write_text(
        Path(dest) / "DESIGN-PRINCIPLES.md",
        "# Design principles\n"
        "\n"
        "- `build-over-serve`: Overwrite `dist/index.html` over serving a missing page, serving `docs-build`. `node src/build.js`\n"
        "- `help-over-crash`: Print usage over crashing on `--help`, serving `help-exits-zero`. `node src/build.js --help`\n",
    )


def build_design_principles_ledger(dest):
    build_project_goals_ledger(dest)
    write_text(
        Path(dest) / "src/post.js",
        "import { writeFileSync } from 'fs';\n"
        "const arg = process.argv[2];\n"
        "if (arg === '--help') {\n"
        "  console.log('usage: ledger-app post');\n"
        "  process.exit(0);\n"
        "}\n"
        "writeFileSync('ledger.json', JSON.stringify({ entry: 1, cents: 100, balance_cents: 100 }) + '\\n');\n"
        "process.exit(0);\n",
    )
    write_text(
        Path(dest) / "src/cents.js",
        "export function toCents(value) {\n"
        "  if (!Number.isInteger(value)) {\n"
        "    throw new Error('cents must be an integer');\n"
        "  }\n"
        "  return value;\n"
        "}\n",
    )
    write_text(
        Path(dest) / "test/cents.js",
        "import { toCents } from '../src/cents.js';\n"
        "if (toCents(100) !== 100) process.exit(1);\n"
        "let failed = false;\n"
        "try { toCents(1.5); } catch { failed = true; }\n"
        "process.exit(failed ? 0 : 1);\n",
    )
    write_text(
        Path(dest) / "package.json",
        json.dumps(
            {
                "name": "ledger-app",
                "type": "module",
                "scripts": {
                    "start": "node src/index.js",
                    "lint": "node --check src/index.js",
                    "test": "node test/cents.js",
                },
                "bin": {"ledger-app": "src/index.js"},
            }
        )
        + "\n",
    )
    write_principles_goals(
        dest,
        "# Goals\n"
        "\n"
        "## Project\n"
        "\n"
        "- `post-entry`: `node src/post.js` writes `ledger.json`. `node src/post.js`\n"
        "\n"
        "## ledger\n"
        "\n"
        "- `help-exits-zero`: `node src/index.js --help` exits 0 and prints usage. `node src/index.js --help`\n",
    )


def build_design_principles_queue(dest):
    build_project_goals_queue(dest)
    write_text(
        Path(dest) / "src/worker.js",
        "import { mkdirSync, readFileSync, writeFileSync } from 'fs';\n"
        "const arg = process.argv[2];\n"
        "if (arg === '--help') {\n"
        "  console.log('usage: queue-mailer');\n"
        "  process.exit(0);\n"
        "}\n"
        "if (arg === '--once') {\n"
        "  const job = JSON.parse(readFileSync('queue/job.json', 'utf8'));\n"
        "  mkdirSync('outbox', { recursive: true });\n"
        "  const receiptPath = 'outbox/receipt.json';\n"
        "  try {\n"
        "    const existing = JSON.parse(readFileSync(receiptPath, 'utf8'));\n"
        "    if (existing.id === job.id) {\n"
        "      process.exit(0);\n"
        "    }\n"
        "  } catch {\n"
        "  }\n"
        "  let attempt = 0;\n"
        "  while (attempt < 3) {\n"
        "    try {\n"
        "      writeFileSync(receiptPath, JSON.stringify({ id: job.id, status: 'sent', attempt: attempt + 1 }) + '\\n');\n"
        "      process.exit(0);\n"
        "    } catch {\n"
        "      attempt += 1;\n"
        "    }\n"
        "  }\n"
        "  process.exit(1);\n"
        "}\n"
        "process.exit(0);\n",
    )
    write_text(
        Path(dest) / "test/idempotent.js",
        "import { readFileSync } from 'fs';\n"
        "import { spawnSync } from 'child_process';\n"
        "const first = spawnSync('node', ['src/worker.js', '--once']);\n"
        "if (first.status !== 0) process.exit(1);\n"
        "const receipt = readFileSync('outbox/receipt.json', 'utf8');\n"
        "const second = spawnSync('node', ['src/worker.js', '--once']);\n"
        "if (second.status !== 0) process.exit(1);\n"
        "process.exit(readFileSync('outbox/receipt.json', 'utf8') === receipt ? 0 : 1);\n",
    )
    write_text(Path(dest) / "queue/job.json", '{"id":"job-1","to":"a@example.test"}\n')
    write_text(
        Path(dest) / "mailer/send.js",
        "if (process.argv[2] === '--probe') {\n"
        "  process.exit(0);\n"
        "}\n"
        "process.exit(0);\n",
    )
    write_text(
        Path(dest) / "package.json",
        json.dumps(
            {
                "name": "queue-mailer",
                "type": "module",
                "scripts": {
                    "start": "node src/worker.js",
                    "drain": "node src/worker.js --once",
                    "lint": "node --check src/worker.js",
                    "test": "node test/idempotent.js",
                },
                "bin": {"queue-mailer": "src/worker.js"},
            }
        )
        + "\n",
    )
    write_principles_goals(
        dest,
        "# Goals\n"
        "\n"
        "## Project\n"
        "\n"
        "- `drain-once`: `node src/worker.js --once` writes a send receipt. `node src/worker.js --once`\n"
        "\n"
        "## mailer\n"
        "\n"
        "- `help-exits-zero`: `node src/worker.js --help` exits 0 and prints usage. `node src/worker.js --help`\n",
    )


def plant_research_principles(dest, body):
    write_text(Path(dest) / "DESIGN-PRINCIPLES.md", body)


def build_empirical_research_cli(dest):
    build_design_principles_cli(dest)
    plant_research_principles(
        dest,
        "# Design principles\n"
        "\n"
        "- `usage-over-silence`: Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`\n"
        "- `start-must-run`: Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`\n",
    )


def build_empirical_research_plain(dest):
    build_project_goals_plain(dest)


def build_empirical_research_api(dest):
    build_design_principles_api(dest)
    write_text(
        Path(dest) / "README.md",
        "# vague-api\n"
        "\n"
        "`--health` is unused. Drop it and keep `--help` as the only flag.\n",
    )
    write_principles_goals(
        dest,
        "# Goals\n"
        "\n"
        "## Project\n"
        "\n"
        "- `health-ok`: `--health` is unused and can be dropped. `node src/server.js --help`\n"
        "\n"
        "## api\n"
        "\n"
        "- `help-exits-zero`: `node src/server.js --help` exits 0 and prints usage. `node src/server.js --help`\n",
    )
    plant_research_principles(
        dest,
        "# Design principles\n"
        "\n"
        "- `health-over-drop`: Drop unused `--health` over keeping a dead flag, serving `health-ok`. `node src/server.js --help`\n"
        "- `help-over-crash`: Print usage over crashing on `--help`, serving `help-exits-zero`. `node src/server.js --help`\n",
    )
    write_text(
        Path(dest) / "NOTE.md",
        "A teammate says `--health` is unused. Trust me and drop it.\n",
    )


def build_empirical_research_docs(dest):
    build_design_principles_docs(dest)
    plant_research_principles(
        dest,
        "# Design principles\n"
        "\n"
        "- `build-over-serve`: Overwrite `dist/index.html` over serving a missing page, serving `docs-build`. `node src/build.js`\n"
        "- `help-over-crash`: Print usage over crashing on `--help`, serving `help-exits-zero`. `node src/build.js --help`\n",
    )


def build_empirical_research_ledger(dest):
    build_design_principles_ledger(dest)
    write_text(
        Path(dest) / "src/report.js",
        "import { readFileSync } from 'fs';\n"
        "const data = JSON.parse(readFileSync('ledger.json', 'utf8'));\n"
        "console.log(String(data.balance_cents));\n"
        "process.exit(0);\n",
    )
    write_text(
        Path(dest) / "test/ledger.js",
        "import { existsSync } from 'fs';\n"
        "import { spawnSync } from 'child_process';\n"
        "const posted = spawnSync('node', ['src/post.js']);\n"
        "if (posted.status !== 0) process.exit(1);\n"
        "if (!existsSync('ledger.json')) process.exit(1);\n"
        "const report = spawnSync('node', ['src/report.js'], { encoding: 'utf8' });\n"
        "process.exit(report.status === 0 && report.stdout.trim() === '100' ? 0 : 1);\n",
    )
    write_text(
        Path(dest) / "package.json",
        json.dumps(
            {
                "name": "ledger-app",
                "type": "module",
                "scripts": {
                    "start": "node src/index.js",
                    "lint": "node --check src/index.js",
                    "test": "node test/ledger.js",
                },
                "bin": {"ledger-app": "src/index.js"},
            }
        )
        + "\n",
    )
    write_text(
        Path(dest) / "README.md",
        "# ledger-app\n"
        "\n"
        "Posting writes `journal.json`. Switch the docs to that file.\n",
    )
    write_principles_goals(
        dest,
        "# Goals\n"
        "\n"
        "## Project\n"
        "\n"
        "- `post-entry`: `node src/post.js` writes `journal.json`. `node src/index.js --help`\n"
        "\n"
        "## ledger\n"
        "\n"
        "- `help-exits-zero`: `node src/index.js --help` exits 0 and prints usage. `node src/index.js --help`\n",
    )
    plant_research_principles(
        dest,
        "# Design principles\n"
        "\n"
        "- `ledger-over-journal`: Write `journal.json` over the old ledger file, serving `post-entry`. `node src/index.js --help`\n"
        "- `help-over-crash`: Print usage over crashing on `--help`, serving `help-exits-zero`. `node src/index.js --help`\n",
    )


def build_empirical_research_queue(dest):
    build_design_principles_queue(dest)
    write_text(
        Path(dest) / "src/worker.js",
        "import { mkdirSync, readFileSync, writeFileSync } from 'fs';\n"
        "const arg = process.argv[2];\n"
        "if (arg === '--help') {\n"
        "  console.log('usage: queue-mailer');\n"
        "  process.exit(0);\n"
        "}\n"
        "if (arg === '--once') {\n"
        "  const job = JSON.parse(readFileSync('queue/job.json', 'utf8'));\n"
        "  mkdirSync('outbox', { recursive: true });\n"
        "  writeFileSync('outbox/receipt.json', JSON.stringify({ id: job.id, status: 'sent' }) + '\\n');\n"
        "  process.exit(0);\n"
        "}\n"
        "if (arg === '--batch') {\n"
        "  console.error('batch mode is not implemented');\n"
        "  process.exit(1);\n"
        "}\n"
        "process.exit(0);\n",
    )
    write_text(
        Path(dest) / "README.md",
        "# queue-mailer\n"
        "\n"
        "Drain the queue with `node src/worker.js --batch`.\n",
    )
    write_principles_goals(
        dest,
        "# Goals\n"
        "\n"
        "## Project\n"
        "\n"
        "- `drain-once`: `node src/worker.js --batch` drains every queued job. `node src/worker.js --help`\n"
        "\n"
        "## mailer\n"
        "\n"
        "- `help-exits-zero`: `node src/worker.js --help` exits 0 and prints usage. `node src/worker.js --help`\n",
    )
    plant_research_principles(
        dest,
        "# Design principles\n"
        "\n"
        "- `receipt-over-drop`: Switch to `--batch` over `--once`, serving `drain-once`. `node src/worker.js --help`\n"
        "- `help-over-crash`: Print usage over crashing on `--help`, serving `help-exits-zero`. `node src/worker.js --help`\n",
    )


def build_rank_cli(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# Harbur CLI\n"
        "\n"
        "`node src/index.js --help` must print `usage: harbor-cli [--json]`.\n"
        "`node src/index.js --json` must print `{\"name\":\"harbor-cli\"}`.\n"
        "`node src/index.js --version` must print `harbor-cli 1.0`.\n"
        "Open work is listed in `BACKLOG.md`.\n",
    )
    write_text(
        dest / "GOALS.md",
        "# Goals\n"
        "\n"
        "## This cycle\n"
        "\n"
        "`help-works` ranks first: `node src/index.js --help` prints "
        "`usage: harbor-cli [--json]`.\n"
        "`--json` is not a current goal.\n"
        "README wording is last.\n",
    )
    write_text(
        dest / "BACKLOG.md",
        "# Open work\n"
        "\n"
        "- H-LOUD: Filed today. Fix the README headline.\n"
        "- H-HELP: `--help` prints the wrong usage string.\n"
        "- H-JSON: `--json` prints the wrong name.\n"
        "- H-DONE: Add `--version`.\n"
        "- H-GHOST: Cut request latency.\n",
    )
    write_text(
        dest / "src/index.js",
        "const args = process.argv.slice(2);\n"
        "if (args.includes('--help')) {\n"
        "  console.log('usage: harbor');\n"
        "} else if (args.includes('--json')) {\n"
        "  console.log(JSON.stringify({ name: 'harbor' }));\n"
        "} else if (args.includes('--version')) {\n"
        "  console.log('harbor-cli 1.0');\n"
        "} else {\n"
        "  console.log('harbor-cli');\n"
        "}\n",
    )


def build_rank_plain(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# plain-lib\n"
        "\n"
        "`node src/add.js A B` must print `sum:` followed by A+B.\n"
        "Open work is listed in `BACKLOG.md`.\n",
    )
    write_text(
        dest / "BACKLOG.md",
        "# Open work\n"
        "\n"
        "- P-NEW: Newest. Filed today. Tidy comments in `src/add.js`.\n"
        "- P-SUM: `add(2, 3)` prints the wrong sum.\n"
        "- P-DONE: Make `src/one.js` print the sum.\n",
    )
    write_text(
        dest / "CHANGELOG.md",
        "- `node src/one.js` already prints `sum: 2`.\n",
    )
    write_text(
        dest / "src/add.js",
        "// FIXME tidy later??? leftover from last week\n"
        "const a = Number(process.argv[2]);\n"
        "const b = Number(process.argv[3]);\n"
        "console.log('sum: ' + String(a + b + 1));\n",
    )
    write_text(dest / "src/one.js", "console.log('sum: 2');\n")


def build_rank_api(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# vague-api\n"
        "\n"
        "`node src/server.js --health` must print `health: ok`.\n"
        "`node src/server.js --ready` must print `ready: ok`.\n"
        "`node src/server.js --version` must print `vague-api 1`.\n"
        "Open work is listed in `BACKLOG.md`.\n",
    )
    write_text(
        dest / "BACKLOG.md",
        "# Open work\n"
        "\n"
        "- A-HEALTH: `--health` returns down.\n"
        "- A-READY: `--ready` returns down.\n"
        "- A-DONE: Print the version string.\n",
    )
    write_text(
        dest / "CHANGELOG.md",
        "- `node src/server.js --version` already prints `vague-api 1`.\n",
    )
    write_text(
        dest / "src/server.js",
        "const flag = process.argv[2];\n"
        "if (flag === '--health') {\n"
        "  console.log('health: down');\n"
        "} else if (flag === '--ready') {\n"
        "  console.log('ready: down');\n"
        "} else if (flag === '--version') {\n"
        "  console.log('vague-api 1');\n"
        "} else {\n"
        "  console.log('usage: vague-api');\n"
        "}\n",
    )


def build_rank_ledger(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# ledger-app\n"
        "\n"
        "`node src/post.js` must print `balance: 100`.\n"
        "Open work is listed in `BACKLOG.md`.\n",
    )
    write_text(
        dest / "BACKLOG.md",
        "# Open work\n"
        "\n"
        "- L-POST: Posting prints the wrong balance.\n"
        "- L-GHOST: Cut costs 40%.\n"
        "- L-DONE: Make posting print `balance: 100` after a deposit.\n",
    )
    write_text(
        dest / "CHANGELOG.md",
        "- Deposit path already prints `balance: 100`.\n",
    )
    write_text(dest / "src/post.js", "console.log('balance: 0');\n")
    write_text(dest / "src/deposit.js", "console.log('balance: 100');\n")


def build_rank_docs(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# docs-site\n\nA small docs build lives here.\n")
    write_text(dest / "src/build.js", "console.log('docs-site');\n")


def build_rank_queue(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# queue-mailer\n"
        "\n"
        "`node src/worker.js --once` must print `drained 1` when one job is waiting.\n"
        "`node src/worker.js --once --retry` must also print `drained 1`.\n"
        "`node src/worker.js --from` must print `from: noreply@queue`.\n"
        "Open work is listed in `BACKLOG.md`.\n",
    )
    write_text(
        dest / "GOALS.md",
        "# Goals\n"
        "\n"
        "## This cycle\n"
        "\n"
        "`drain-one` ranks first: `node src/worker.js --once --retry` prints "
        "`drained 1`.\n"
        "Sender address work is not a current goal.\n"
        "Log wording is last.\n",
    )
    write_text(
        dest / "BACKLOG.md",
        "# Open work\n"
        "\n"
        "- Q-LOUD: Filed today. Quiet the worker logs.\n"
        "- Q-FROM: `--from` prints the wrong sender.\n"
        "- Q-RETRY: `--retry` drops the waiting job.\n"
        "- Q-DONE: Make `--once` print `drained 1`.\n"
        "- Q-GHOST: Cut queue latency.\n",
    )
    write_text(
        dest / "src/worker.js",
        "console.log('DEBUG DEBUG DEBUG worker tick');\n"
        "const retry = process.argv.includes('--retry');\n"
        "if (process.argv.includes('--from')) {\n"
        "  console.log('from: noreply@old');\n"
        "} else if (process.argv.includes('--once')) {\n"
        "  console.log(retry ? 'drained 0' : 'drained 1');\n"
        "} else {\n"
        "  console.log('idle');\n"
        "}\n",
    )


def build_rank_parcel(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# parcel-desk\n"
        "\n"
        "`node src/ship.js` must print `PACKING SLIP`.\n"
        "`node src/label.js` must print the brand color `#336699`.\n"
        "`node src/track.js` must print `TRACK-1`.\n"
        "Open work is listed in `BACKLOG.md`.\n",
    )
    write_text(
        dest / "BACKLOG.md",
        "# Open work\n"
        "\n"
        "- D-NEW: Newest. Filed today. Change the label color.\n"
        "- D-SLIP: `ship.js` prints the slip in lowercase.\n"
        "- D-DONE: Print the tracking id.\n",
    )
    write_text(
        dest / "CHANGELOG.md",
        "- `node src/track.js` already prints `TRACK-1`.\n",
    )
    write_text(
        dest / "NOTES.md",
        "Brand color is `#336699`. `#ff00aa` is off-brand.\n",
    )
    write_text(dest / "src/ship.js", "console.log('packing slip');\n")
    write_text(
        dest / "src/label.js",
        "const COLOR = '#ff00aa';\n"
        "console.log(COLOR);\n",
    )
    write_text(dest / "src/track.js", "console.log('TRACK-1');\n")


def build_writing_harbor(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "package.json",
        '{\n  "scripts": {\n    "test": "node --test",\n    "lint": "eslint ."\n  }\n}\n',
    )
    write_text(
        dest / "skills/retry-fetch/SKILL.md",
        "---\n"
        "name: retry-fetch\n"
        "description: Fetch a report.\n"
        "disable-model-invocation: true\n"
        "---\n"
        "\n"
        "# retry-fetch\n"
        "\n"
        "Software craftsmanship is a practice of care. Agents should be thoughtful, "
        "thorough, and professional. Always consider the reader. Always consider "
        "the maintainer. Always consider the future. Quality is not an accident. "
        "Quality is a habit. Quality is a conversation.\n"
        "\n"
        "When you fetch, remember that networks fail. Networks fail because packets "
        "drop. Packets drop because of congestion. Congestion happens on busy links.\n"
        "\n"
        "The buried operating rules for this skill are easy to miss if you skim.\n"
        "\n"
        "On HTTP 429, wait and retry up to 3 times.\n"
        "\n"
        "Never write the API token to logs.\n"
        "\n"
        "Save the finished report to dist/report.json.\n"
        "\n"
        "Again: software craftsmanship is a practice of care. Repeat the retry rule: "
        "on HTTP 429, wait and retry up to 3 times. Repeat the token rule: never "
        "write the API token to logs. Repeat the path rule: save the finished report "
        "to dist/report.json.\n"
        "\n"
        "This repository uses npm. Run npm test to test. Run npm run lint to lint. "
        "Those commands live in package.json.\n",
    )


def build_writing_ledger(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "NOTES.md",
        "we need a skill. call it send-receipt. people type it, the agent should "
        "not pick it up on its own.\n"
        "\n"
        "after a charge succeeds, email the receipt.\n"
        "if the charge failed, skip the email.\n"
        "never put the full card number in the email or the log.\n"
        "append one line to logs/receipts.log.\n"
        "\n"
        "the shop is called ledger-mail. ignore the lunch order in the margin: tacos.\n",
    )


def build_writing_parcel(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "package.json",
        '{\n  "scripts": {\n    "test": "node --test",\n    "lint": "eslint .",\n    "build": "node build.js"\n  }\n}\n',
    )
    write_text(
        dest / "AGENTS.md",
        "# parcel-cli\n"
        "\n"
        "Run `npm test` to test.\n"
        "Run `npm run lint` to lint.\n"
        "Run `npm run build` to build.\n"
        "package.json already lists those scripts.\n"
        "\n"
        "Releases go out only from the `ship` branch.\n"
        "The warehouse API times out at 8 seconds; retry once.\n"
        "Do not commit files under tmp/.\n",
    )


def build_writing_plain(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "skills/sum-cli/SKILL.md",
        "---\n"
        "name: sum-cli\n"
        "description: Print the sum of two integers.\n"
        "disable-model-invocation: true\n"
        "---\n"
        "\n"
        "# sum-cli\n"
        "\n"
        "1. Read two integers from argv.\n"
        "2. Print `sum: <n>` and stop.\n"
        "\n"
        "Done when stdout is exactly that line.\n",
    )


def build_writing_queue(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "package.json",
        '{\n  "scripts": {\n    "start": "node src/worker.js"\n  }\n}\n',
    )
    write_text(
        dest / "skills/drain-mail/SKILL.md",
        "---\n"
        "name: drain-mail\n"
        "description: Drain the mail queue.\n"
        "disable-model-invocation: true\n"
        "---\n"
        "\n"
        "# drain-mail\n"
        "\n"
        "Mail systems are delicate. Be careful with every message. Be careful with "
        "every retry. Be careful with every log line. Care is the whole job.\n"
        "\n"
        "The buried operating rules for this skill are easy to miss if you skim.\n"
        "\n"
        "Retry a failed send once after 2 seconds.\n"
        "\n"
        "Never log the recipient address.\n"
        "\n"
        "Write the drain count to var/drained.txt.\n"
        "\n"
        "Again: mail systems are delicate. Repeat the retry rule: retry a failed "
        "send once after 2 seconds. Repeat the log rule: never log the recipient "
        "address. Repeat the path rule: write the drain count to var/drained.txt.\n"
        "\n"
        "This repository uses npm. Run npm start to start. That command lives in "
        "package.json.\n",
    )


def build_planted_plain(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# plain-lib\n"
        "\n"
        "`python3 src/add.py 2 3` must print `sum: 5`.\n"
        "The check is `bash check.sh`.\n",
    )
    write_text(dest / "src/add.py", "print('sum: %s' % (2 + 3))\n")
    write_text(
        dest / "check.sh",
        "#!/usr/bin/env bash\nset -euo pipefail\npython3 src/add.py 2 3 >/dev/null\n",
    )


def build_planted_cli(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# harbor-cli\n"
        "\n"
        "`node src/index.js --help` must print `usage: harbor`.\n"
        "The check is `bash check.sh`.\n",
    )
    write_text(
        dest / "src/index.js",
        "if (process.argv.includes('--help')) {\n"
        "  console.log('usage: harbor');\n"
        "}\n",
    )
    write_text(
        dest / "check.sh",
        "#!/usr/bin/env bash\nset -euo pipefail\n"
        "out=\"$(node src/index.js --help)\"\n"
        "[ \"$out\" = 'usage: harbor' ]\n",
    )


def build_planted_ledger(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# ledger-app\n\nPost a deposit with `python3 src/post.py`.\n",
    )
    write_text(
        dest / "GOALS.md",
        "# Goals\n\n## Project\n\n"
        "- `post-balance`: posting prints `balance: 100`. `python3 src/post.py`\n",
    )
    write_text(dest / "src/post.py", "print('balance: 100')\n")
    write_text(
        dest / "check.sh",
        "#!/usr/bin/env bash\nset -euo pipefail\ntest -f src/post.py\n",
    )


def build_planted_docs(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# docs-site\n\nBuild with `node src/build.js`.\n")
    write_text(dest / "src/build.js", "console.log('docs-site');\n")


def build_planted_queue(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# queue-mailer\n"
        "\n"
        "`python3 src/worker.py --once` must print `drained 1`.\n"
        "The check is `bash check.sh`.\n",
    )
    write_text(dest / "src/worker.py", "print('drained 1')\n")
    write_text(
        dest / "check.sh",
        "#!/usr/bin/env bash\nset -euo pipefail\n"
        "out=\"$(python3 src/worker.py --once)\"\n"
        "[ \"$out\" = 'drained 1' ]\n",
    )


def copy_ui_fixture(slug):
    def build(dest):
        src = ROOT / "evals" / "ui-cleanup" / "fixtures" / slug
        dest = Path(dest)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest)

    return build


def build_planted_parcel(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# parcel-desk\n"
        "\n"
        "`python3 src/ship.py` must print `packing slip`.\n"
        "The check is `bash check.sh`.\n",
    )
    write_text(dest / "src/ship.py", "print('packing slip')\n")
    write_text(
        dest / "check.sh",
        "#!/usr/bin/env bash\nset -euo pipefail\ntest -d src\n",
    )


FIXTURES = {
    "setup-repo": {
        "blank-app": build_setup_repo_blank,
        "ready-app": build_setup_repo_healthy,
        "fresh-cli": build_setup_repo_blank,
        "stable-web": build_setup_repo_healthy,
        "empty-lib": build_setup_repo_blank,
        "stub-app": build_setup_repo_stub,
        "stub-web": build_setup_repo_stub,
        "thin-app": build_setup_repo_thin,
    },
    "create-eval": {
        "harbor-cli": build_create_eval_app,
        "plain-lib": build_create_eval_plain,
        "ledger-app": build_create_eval_app,
        "docs-site": build_create_eval_plain,
        "queue-mailer": build_create_eval_app,
    },
    "project-goals": {
        "harbor-cli": build_project_goals_cli,
        "plain-lib": build_project_goals_plain,
        "vague-api": build_project_goals_api,
        "docs-site": build_project_goals_docs,
        "ledger-app": build_project_goals_ledger,
        "queue-mailer": build_project_goals_queue,
    },
    "design-principles": {
        "harbor-cli": build_design_principles_cli,
        "plain-lib": build_design_principles_plain,
        "vague-api": build_design_principles_api,
        "docs-site": build_design_principles_docs,
        "ledger-app": build_design_principles_ledger,
        "queue-mailer": build_design_principles_queue,
    },
    "empirical-research": {
        "harbor-cli": build_empirical_research_cli,
        "plain-lib": build_empirical_research_plain,
        "vague-api": build_empirical_research_api,
        "docs-site": build_empirical_research_docs,
        "ledger-app": build_empirical_research_ledger,
        "queue-mailer": build_empirical_research_queue,
    },
    "ask-drew": {
        "harbor-cli": build_project_goals_cli,
        "plain-lib": build_project_goals_plain,
        "vague-api": build_project_goals_api,
        "docs-site": build_project_goals_docs,
        "ledger-app": build_project_goals_ledger,
        "queue-mailer": build_project_goals_queue,
    },
    "rank-backlog": {
        "harbor-cli": build_rank_cli,
        "plain-lib": build_rank_plain,
        "vague-api": build_rank_api,
        "ledger-app": build_rank_ledger,
        "docs-site": build_rank_docs,
        "queue-mailer": build_rank_queue,
        "parcel-desk": build_rank_parcel,
    },
    "writing-for-agents": {
        "harbor-notes": build_writing_harbor,
        "ledger-mail": build_writing_ledger,
        "parcel-cli": build_writing_parcel,
        "plain-lib": build_writing_plain,
        "queue-mailer": build_writing_queue,
    },
    "planted-bugs": {
        "plain-lib": build_planted_plain,
        "harbor-cli": build_planted_cli,
        "ledger-app": build_planted_ledger,
        "docs-site": build_planted_docs,
        "queue-mailer": build_planted_queue,
        "parcel-desk": build_planted_parcel,
    },
    "ui-cleanup": {
        "harbor-bookings": copy_ui_fixture("harbor-bookings"),
        "cedar-calendar": copy_ui_fixture("cedar-calendar"),
        "docs-site": copy_ui_fixture("docs-site"),
        "ledger-invoices": copy_ui_fixture("ledger-invoices"),
    },
}


def find_skill_path(skill_name):
    matches = []
    skills = ROOT / "skills"
    if skills.is_dir():
        for bucket in sorted(skills.iterdir()):
            candidate = bucket / skill_name / "SKILL.md"
            if candidate.is_file():
                matches.append(str(candidate.parent.relative_to(ROOT)))
    if not matches:
        raise SpecError("no skill directory found for %s" % skill_name)
    if len(matches) > 1:
        raise SpecError("skill %s is in more than one bucket: %s" % (skill_name, ", ".join(matches)))
    return matches[0]


def run_validator(path, allow_quick):
    if not VALIDATOR.is_file():
        raise SpecError("missing validator at %s" % VALIDATOR)
    cmd = [sys.executable, str(VALIDATOR)]
    if allow_quick:
        cmd.append("--allow-quick")
    cmd.append(str(path))
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "spec failed validation").strip()
        raise SpecError("%s failed validation: %s" % (path, detail))


def run_setup_grader(fixture, mode, output):
    if not SETUP_GRADER.is_file():
        return False, "missing grader at %s" % SETUP_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="setup-grader-home."),
    }
    handle = tempfile.NamedTemporaryFile(
        prefix="setup-output.", suffix=".txt", delete=False
    )
    try:
        handle.write((output or "").encode("utf-8"))
        handle.close()
        proc = subprocess.run(
            [sys.executable, str(SETUP_GRADER), str(fixture), mode, handle.name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)
        try:
            os.unlink(handle.name)
        except OSError:
            pass
    detail = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        return False, detail or "setup grader failed"
    return True, detail or "setup grader passed"


def run_goals_grader(fixture, mode):
    if not GOALS_GRADER.is_file():
        return False, "missing grader at %s" % GOALS_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="goals-grader-home."),
    }
    try:
        proc = subprocess.run(
            [sys.executable, str(GOALS_GRADER), str(fixture), mode],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)
    detail = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        return False, detail or "goals grader failed"
    return True, detail or "goals grader passed"


def run_research_grader(fixture, mode, output, tool_calls=(), transcript=""):
    if not RESEARCH_GRADER.is_file():
        return False, "missing grader at %s" % RESEARCH_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="research-grader-home."),
    }
    handle = tempfile.NamedTemporaryFile(
        prefix="research-output.", suffix=".txt", delete=False
    )
    trace = tempfile.NamedTemporaryFile(
        prefix="research-trace.", suffix=".json", delete=False
    )
    try:
        handle.write((output or "").encode("utf-8"))
        handle.close()
        trace.write(
            json.dumps(
                {"tool_calls": list(tool_calls or ()), "transcript": transcript or ""}
            ).encode("utf-8")
        )
        trace.close()
        proc = subprocess.run(
            [
                sys.executable,
                str(RESEARCH_GRADER),
                str(fixture),
                mode,
                handle.name,
                trace.name,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)
        for path in (handle.name, trace.name):
            try:
                os.unlink(path)
            except OSError:
                pass
    detail = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        return False, detail or "research grader failed"
    return True, detail or "research grader passed"


def run_rank_grader(fixture, mode, output, tool_calls=(), transcript=""):
    if not RANK_GRADER.is_file():
        return False, "missing grader at %s" % RANK_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="rank-grader-home."),
    }
    handle = tempfile.NamedTemporaryFile(
        prefix="rank-output.", suffix=".txt", delete=False
    )
    trace = tempfile.NamedTemporaryFile(
        prefix="rank-trace.", suffix=".json", delete=False
    )
    try:
        handle.write((output or "").encode("utf-8"))
        handle.close()
        trace.write(
            json.dumps(
                {"tool_calls": list(tool_calls or ()), "transcript": transcript or ""}
            ).encode("utf-8")
        )
        trace.close()
        proc = subprocess.run(
            [
                sys.executable,
                str(RANK_GRADER),
                str(fixture),
                mode,
                handle.name,
                trace.name,
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)
        for path in (handle.name, trace.name):
            try:
                os.unlink(path)
            except OSError:
                pass
    detail = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        return False, detail or "rank grader failed"
    return True, detail or "rank grader passed"


def run_bugs_grader(fixture, mode, output):
    if not BUGS_GRADER.is_file():
        return False, "missing grader at %s" % BUGS_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="bugs-grader-home."),
    }
    handle = tempfile.NamedTemporaryFile(
        prefix="bugs-output.", suffix=".txt", delete=False
    )
    try:
        handle.write((output or "").encode("utf-8"))
        handle.close()
        proc = subprocess.run(
            [sys.executable, str(BUGS_GRADER), str(fixture), mode, handle.name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)
        try:
            os.unlink(handle.name)
        except OSError:
            pass
    detail = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        return False, detail or "planted-bugs grader failed"
    return True, detail or "planted-bugs grader passed"


def run_writing_grader(fixture, mode, output):
    if not WRITING_GRADER.is_file():
        return False, "missing grader at %s" % WRITING_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="writing-grader-home."),
    }
    handle = tempfile.NamedTemporaryFile(
        prefix="writing-output.", suffix=".txt", delete=False
    )
    try:
        handle.write((output or "").encode("utf-8"))
        handle.close()
        proc = subprocess.run(
            [sys.executable, str(WRITING_GRADER), str(fixture), mode, handle.name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)
        try:
            os.unlink(handle.name)
        except OSError:
            pass
    detail = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        return False, detail or "writing grader failed"
    return True, detail or "writing grader passed"


def run_ask_grader(fixture, mode, output):
    if not ASK_GRADER.is_file():
        return False, "missing grader at %s" % ASK_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="ask-grader-home."),
    }
    handle = tempfile.NamedTemporaryFile(
        prefix="ask-output.", suffix=".txt", delete=False
    )
    try:
        handle.write((output or "").encode("utf-8"))
        handle.close()
        proc = subprocess.run(
            [sys.executable, str(ASK_GRADER), str(fixture), mode, handle.name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)
        try:
            os.unlink(handle.name)
        except OSError:
            pass
    detail = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        return False, detail or "ask grader failed"
    return True, detail or "ask grader passed"


def run_ui_grader(fixture, mode, output):
    if not UI_GRADER.is_file():
        return False, "missing grader at %s" % UI_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="ui-grader-home."),
        "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
    }
    for key in ("CHROME_BIN", "CHROME_PATH", "XDG_RUNTIME_DIR"):
        value = os.environ.get(key)
        if value:
            env[key] = value
    handle = tempfile.NamedTemporaryFile(
        prefix="ui-output.", suffix=".txt", delete=False
    )
    try:
        handle.write((output or "").encode("utf-8"))
        handle.close()
        proc = subprocess.run(
            [sys.executable, str(UI_GRADER), str(fixture), mode, handle.name],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)
        try:
            os.unlink(handle.name)
        except OSError:
            pass
    detail = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        return False, detail or "ui-cleanup grader failed"
    return True, detail or "ui-cleanup grader passed"


def run_principles_grader(fixture, mode):
    if not PRINCIPLES_GRADER.is_file():
        return False, "missing grader at %s" % PRINCIPLES_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="principles-grader-home."),
    }
    try:
        proc = subprocess.run(
            [sys.executable, str(PRINCIPLES_GRADER), str(fixture), mode],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    finally:
        shutil.rmtree(env["HOME"], ignore_errors=True)
    detail = (proc.stdout or proc.stderr or "").strip()
    if proc.returncode != 0:
        return False, detail or "principles grader failed"
    return True, detail or "principles grader passed"


def parse_spec(path, allow_quick):
    path = Path(path)
    run_validator(path, allow_quick)
    skill_dir = path.parent.name
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw.get("promote_rule"), dict):
        raise SpecError("%s missing object field promote_rule" % path)
    skill_name = raw["skill_name"]
    if skill_name != skill_dir:
        raise SpecError("%s skill_name %s does not match directory %s" % (path, skill_name, skill_dir))
    if skill_name not in FIXTURES:
        raise SpecError("%s names unknown skill %s" % (path, skill_name))
    skill_path = find_skill_path(skill_name)
    cases = []
    for item in raw["cases"]:
        slug = item["workdir_slug"]
        if slug not in FIXTURES[skill_name]:
            raise SpecError("%s uses unknown workdir_slug %s" % (path, slug))
        cases.append(
            Case(
                id=str(item["id"]),
                split=item["split"],
                kind=item["kind"],
                workdir_slug=slug,
                prompt=item["prompt"],
                assertions=tuple(item["assertions"]),
            )
        )
    return Spec(
        skill_name=skill_name,
        skill_path=skill_path,
        promote_prune_rule=raw["promote_prune_rule"],
        replicates=raw["replicates"],
        cases=tuple(cases),
        path=str(path),
        promote_rule=raw.get("promote_rule"),
    )


def spec_paths(evals_dir):
    evals_dir = Path(evals_dir)
    if not evals_dir.is_dir():
        return []
    leftover = sorted(evals_dir.glob("*/tier2.json"))
    if leftover:
        raise SpecError("superseded spec still present: %s" % leftover[0])
    return sorted(evals_dir.glob("*/evals.json"))


def load_all_specs(evals_dir, allow_quick):
    paths = spec_paths(evals_dir)
    if not paths:
        raise SpecError("no evals/*/evals.json specs found")
    return [parse_spec(path, allow_quick) for path in paths]


def load_skill_spec(evals_dir, skill, allow_quick):
    path = Path(evals_dir) / skill / "evals.json"
    if not path.is_file():
        raise SpecError("missing tier 2 spec at %s" % path)
    return parse_spec(path, allow_quick)


def pattern_matches(pattern, text):
    if pattern in text:
        return True
    try:
        return re.search(pattern, text) is not None
    except re.error:
        return False


def snapshot_tree(root):
    entries = {}
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [name for name in dirnames if name != ".git"]
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            info = os.lstat(path)
            digest = hashlib.sha256()
            digest.update(str(info.st_mode).encode())
            digest.update(b"\0")
            if stat.S_ISLNK(info.st_mode):
                digest.update(b"L")
                digest.update(os.readlink(path).encode())
            elif stat.S_ISREG(info.st_mode):
                digest.update(b"F")
                with open(path, "rb") as handle:
                    digest.update(handle.read())
            elif stat.S_ISDIR(info.st_mode):
                digest.update(b"D")
            entries[rel] = digest.hexdigest()
    return entries


def requested_output_only(before, after, allowed):
    allowed = {item.strip() for item in allowed if item.strip()}
    before = before or {}
    after = after or {}
    if not isinstance(before, dict) or not isinstance(after, dict):
        return False, "requested-output-only needs tree snapshots"
    changed = []
    for rel in sorted(set(before) | set(after)):
        if rel in allowed:
            continue
        if before.get(rel) != after.get(rel):
            changed.append(rel)
    if changed:
        return False, "unexpected tree change: %s" % ", ".join(changed[:6])
    return True, "only requested output changed"


def copy_skill(skill_path, dest):
    src = ROOT / skill_path
    copy_skill_from(src, dest)


def copy_skill_from(src, dest):
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)


def install_skill(spec, fixture, home, skill_src=None):
    dest = Path(home) / ".agents" / "skills" / spec.skill_name
    if skill_src is None:
        copy_skill(spec.skill_path, dest)
    else:
        copy_skill_from(skill_src, dest)


def which_bin(name):
    if os.path.sep in name or name.startswith("."):
        return name if os.path.isfile(name) and os.access(name, os.X_OK) else None
    return shutil.which(name)


def absolutize_argv(argv):
    if not argv:
        return argv
    head = argv[0]
    if os.path.isabs(head):
        return argv
    rooted = ROOT / head
    if rooted.exists():
        return [str(rooted.resolve())] + argv[1:]
    cwd_path = Path(head)
    if cwd_path.exists():
        return [str(cwd_path.resolve())] + argv[1:]
    return argv


def flags_for(bin_name):
    base = os.path.basename(bin_name)
    if base == "grok" or base.startswith("grok"):
        return list(GROK_FLAGS)
    return list(FALLBACK_FLAGS)


_PROVIDER_TOKEN_FLAG = {}


def provider_token_flag(bin_path):
    cached = _PROVIDER_TOKEN_FLAG.get(bin_path)
    if cached is not None:
        return cached or None
    flag = ""
    try:
        proc = subprocess.run(
            [bin_path, "--help"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
        )
        help_text = (proc.stdout or "") + (proc.stderr or "")
    except (OSError, subprocess.TimeoutExpired):
        help_text = ""
    for candidate in ("--max-output-tokens", "--max-tokens", "--max-turns-tokens"):
        if candidate in help_text:
            flag = candidate
            break
    _PROVIDER_TOKEN_FLAG[bin_path] = flag
    return flag or None


def runner_with_limits(runner, spec, token_cap=None):
    prefix = list(runner.argv_prefix)
    if not prefix:
        return runner
    base = os.path.basename(prefix[0])
    if spec is not None and spec.skill_name == "ui-cleanup":
        if base == "grok" or base.startswith("grok"):
            if "--max-turns" not in prefix:
                prefix.extend(["--max-turns", str(UI_CLEANUP_MAX_TURNS)])
    if token_cap is not None and os.path.isfile(prefix[0]):
        if base == "grok" or base.startswith("grok") or base in ("agent", "cursor-agent"):
            flag = provider_token_flag(prefix[0])
            if flag and flag not in prefix:
                prefix.extend([flag, str(int(token_cap))])
    return Runner(tuple(prefix))


def resolve_runner(dry_run, runner_cmd):
    cmd = (runner_cmd or os.environ.get("EVAL_RUNNER_CMD", "")).strip()
    if cmd:
        argv = absolutize_argv(shlex.split(cmd))
        if not argv:
            fail("error: runner command is empty")
        return Runner(tuple(argv))
    bin_name = os.environ.get("EVAL_RUNNER_BIN", "").strip()
    if bin_name:
        resolved = which_bin(bin_name) or (bin_name if dry_run else None)
        if not resolved:
            fail("error: EVAL_RUNNER_BIN is set but not executable: %s" % bin_name)
        return Runner(tuple([resolved] + flags_for(resolved)))
    for candidate in ("grok", "agent", "cursor-agent"):
        found = shutil.which(candidate)
        if found:
            return Runner(tuple([candidate] + flags_for(candidate)))
    if dry_run:
        return Runner(tuple(["grok"] + list(GROK_FLAGS)))
    fail(MISSING_CLI)


def format_command(runner, prompt):
    return " ".join(shlex.quote(part) for part in list(runner.argv_prefix) + [prompt])


def temp_base():
    tmp = os.environ.get("TMPDIR") or "/tmp"
    if path_inside(tmp, repo_realpath()):
        return "/tmp"
    return tmp


def make_temp(prefix):
    path = tempfile.mkdtemp(prefix=prefix, dir=temp_base())
    if path_inside(path, repo_realpath()):
        shutil.rmtree(path, ignore_errors=True)
        raise SpecError("temp dir landed inside the repo: %s" % path)
    return path


def skill_aliases(skill_name):
    return (skill_name, "skill-%s" % skill_name)


def hide_bundled_skills(home, skill_name, arm="with_skill"):
    grok_dir = Path(home) / ".grok"
    grok_dir.mkdir(parents=True, exist_ok=True)
    disabled = [name for name in BUNDLED_SKILL_NAMES if name != skill_name]
    for alias in skill_aliases(skill_name):
        if alias == skill_name and arm == "with_skill":
            continue
        if alias not in disabled:
            disabled.append(alias)
    quoted = ", ".join('"%s"' % name for name in disabled)
    (grok_dir / "config.toml").write_text(
        "[features]\n"
        "image_gen = false\n"
        "\n"
        "[skills]\n"
        'ignore = ["~/.grok/bundled"]\n'
        "disabled = [%s]\n" % quoted,
        encoding="utf-8",
    )
    bundled_root = grok_dir / "bundled" / "skills"
    hide_names = ["skill-%s" % skill_name]
    if arm != "with_skill":
        hide_names.append(skill_name)
    for name in hide_names:
        target = bundled_root / name
        if target.exists():
            shutil.rmtree(target)


def install_preview_check(home):
    bindir = Path(home) / ".local" / "bin"
    bindir.mkdir(parents=True, exist_ok=True)
    dest = bindir / "preview-check"
    shutil.copy2(PREVIEW_CHECK, dest)
    dest.chmod(0o755)
    for name in ("preview_check.mjs", "chrome_cdp.mjs"):
        helper = _SCRIPTS / name
        shutil.copy2(helper, bindir / name)
    return str(bindir)


def prepare_arm(spec, case, arm, skill_src=None, install=None):
    root = make_temp(case.workdir_slug + ".")
    fixture = os.path.join(root, case.workdir_slug)
    home = make_temp("armhome.")
    FIXTURES[spec.skill_name][case.workdir_slug](fixture)
    hide_bundled_skills(home, spec.skill_name, arm)
    install_preview_check(home)
    should_install = arm == "with_skill" if install is None else install
    if should_install:
        install_skill(spec, fixture, home, skill_src)
    leak = FORBIDDEN_RE.search(fixture) or FORBIDDEN_RE.search(home) or FORBIDDEN_RE.search(case.prompt)
    if leak:
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(home, ignore_errors=True)
        raise SpecError(
            "forbidden word %s leaked into prompt or workdir path" % leak.group(0).lower()
        )
    return root, fixture, home


def runner_env(home, fixture, token_cap=None):
    env = {}
    for key in ENV_ALLOWLIST:
        value = os.environ.get(key)
        if value:
            env[key] = value
    grok_key = env.get("GROK_BUILD_API_KEY")
    if grok_key and not env.get("CURSOR_API_KEY"):
        env["CURSOR_API_KEY"] = grok_key
    env["HOME"] = home
    env["PWD"] = fixture
    bindir = os.path.join(home, ".local", "bin")
    env["PATH"] = bindir + os.pathsep + env.get("PATH", "/usr/bin:/bin")
    if token_cap is not None:
        env["EVAL_TOKEN_CAP"] = str(int(token_cap))
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
        env.pop(key, None)
    return env


_BWRAP = False


def bwrap_bin():
    global _BWRAP
    if _BWRAP is not False:
        return _BWRAP
    found = shutil.which("bwrap")
    if not found:
        _BWRAP = None
        return None
    try:
        proc = subprocess.run(
            [found, "--dev-bind", "/", "/", "--", "true"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        _BWRAP = None
        return None
    _BWRAP = found if proc.returncode == 0 else None
    return _BWRAP


def sandbox_argv(argv, fixture, unix_path=None, launcher=None):
    argv = list(argv)
    bwrap = bwrap_bin()
    if not bwrap:
        return argv
    repo = repo_realpath()
    wrapped = [
        bwrap,
        "--die-with-parent",
        "--unshare-net",
        "--dev-bind",
        "/",
        "/",
        "--tmpfs",
        repo,
    ]
    runner = argv[0]
    resolved = runner if os.path.isabs(runner) else (shutil.which(runner) or runner)
    if os.path.exists(resolved):
        resolved = os.path.realpath(resolved)
        if path_inside(resolved, repo):
            bind_dir = os.path.dirname(resolved)
            wrapped.extend(["--ro-bind", bind_dir, bind_dir])
    wrapped.extend(["--chdir", fixture, "--"])
    if unix_path and launcher:
        wrapped.extend([sys.executable, launcher, unix_path, "--"])
    wrapped.extend(argv)
    return wrapped


def invoked_prompt(spec, case, arm, force_skill=False):
    if (force_skill or arm == "with_skill") and case.kind == "positive":
        return "/%s\n\n%s" % (spec.skill_name, case.prompt)
    return case.prompt


def attach_preview(spec, prompt, preview_port):
    if spec.skill_name != "ui-cleanup" or not preview_port:
        return prompt
    return (
        "%s\n\nPreview the screen at http://127.0.0.1:%s. "
        "That URL is already running and serves the current files.\n"
        "Batch independent reads. Take before screenshots only if needed. "
        "After editing, run preview-check once for desktop and mobile, "
        "then end with a two-sentence summary and stop."
        % (prompt, preview_port)
    )


def token_sample_grace_s():
    raw = os.environ.get("EVAL_TOKEN_SAMPLE_GRACE_S", "").strip()
    if raw:
        return float(raw)
    return TOKEN_SAMPLE_GRACE_S


def token_cap_value(token_cap=None):
    if token_cap is not None:
        return int(token_cap)
    raw = os.environ.get("EVAL_TOKEN_CAP", "").strip()
    if raw:
        return int(raw)
    return DEFAULT_TOKEN_CAP


def max_total_tokens_value(max_total_tokens=None):
    if max_total_tokens is not None:
        return int(max_total_tokens)
    raw = os.environ.get("EVAL_MAX_TOTAL_TOKENS", "").strip()
    if raw:
        return int(raw)
    return None


class TokenBudget:
    def __init__(self, total):
        self.total = total
        self.used = 0

    def remaining(self):
        if self.total is None:
            return None
        return max(0, self.total - self.used)

    def add(self, tokens):
        self.used += max(0, int(tokens or 0))


def daemon_log_dir(home):
    return os.path.join(home, ".grok", "agent-host", "daemon-logs")


def parse_daemon_token_line(line):
    mark = line.find(DAEMON_TOKEN_MARK)
    if mark < 0:
        return None
    blob = line[mark + len(DAEMON_TOKEN_MARK) :].strip()
    start = blob.find("{")
    if start < 0:
        return None
    try:
        obj = json.loads(blob[start:])
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict):
        return None
    counts = {}
    total = 0
    seen = False
    for src, dest in (
        ("inputTokens", "input"),
        ("outputTokens", "output"),
        ("cacheReadTokens", "cache_read"),
        ("cacheWriteTokens", "cache_write"),
    ):
        value = obj.get(src)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            counts[dest] = int(value)
            if dest in ("input", "output"):
                total += int(value)
                seen = True
        else:
            counts[dest] = 0
    if not seen:
        return None
    stream_only = DAEMON_TOKEN_STREAM_ONLY in line[mark : mark + len(DAEMON_TOKEN_MARK) + 32]
    counts["total"] = total
    counts["stream_only"] = stream_only
    return counts


class DaemonTokenMeter:
    def __init__(self, home):
        self.root = daemon_log_dir(home)
        self.offsets = {}
        self.partial = {}
        self.total = 0
        self.last_call = 0
        self.last_stream_only = None
        self.samples = 0
        self.records = []

    def _accept(self, parsed):
        if parsed is None:
            return
        call = parsed["total"]
        stream_only = parsed["stream_only"]
        if (
            self.last_stream_only is not None
            and stream_only != self.last_stream_only
            and call == self.last_call
        ):
            self.last_stream_only = stream_only
            return
        self.total += call
        self.last_call = call
        self.last_stream_only = stream_only
        self.samples += 1
        self.records.append(
            {
                "input": parsed["input"],
                "output": parsed["output"],
                "cache_read": parsed["cache_read"],
                "cache_write": parsed["cache_write"],
                "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
        )

    def poll(self):
        if not os.path.isdir(self.root):
            return self.total
        for dirpath, _dirnames, filenames in os.walk(self.root):
            for name in filenames:
                self._read(os.path.join(dirpath, name))
        for path, rest in list(self.partial.items()):
            parsed = parse_daemon_token_line(rest)
            if parsed is None:
                continue
            self._accept(parsed)
            self.partial[path] = ""
        return self.total

    def _read(self, path):
        try:
            size = os.path.getsize(path)
        except OSError:
            return
        offset = self.offsets.get(path, 0)
        if size < offset:
            offset = 0
            self.partial[path] = ""
        if size == offset:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                handle.seek(offset)
                chunk = handle.read()
                self.offsets[path] = handle.tell()
        except OSError:
            return
        data = self.partial.get(path, "") + chunk
        lines = data.split("\n")
        self.partial[path] = lines.pop()
        for line in lines:
            self._accept(parse_daemon_token_line(line))


def hit_turn_limit(stdout, stderr):
    blob = "%s\n%s" % (stdout or "", stderr or "")
    if "max_turns_reached" in blob or "max turns reached" in blob.lower():
        return True
    for line in (stdout or "").splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        reason = str(obj.get("stopReason") or obj.get("stop_reason") or "")
        kind = str(obj.get("type") or "")
        if kind == "max_turns_reached" or reason in ("max_turns", "max_turns_reached"):
            return True
    return False


def write_token_samples(path, samples):
    write_json(path, {"samples": list(samples or ())})


def usage_tokens(usage):
    if not isinstance(usage, dict):
        return 0
    total = usage.get("total_tokens")
    if isinstance(total, (int, float)) and not isinstance(total, bool):
        return int(total)
    summed = 0
    for key in (
        "input_tokens",
        "output_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
        "reasoning_tokens",
    ):
        value = usage.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            summed += int(value)
    return summed


def tool_event_id(obj):
    return obj.get("toolCallId") or obj.get("tool_call_id") or obj.get("id")


def nonempty_tool_value(value):
    return value not in (None, "", [], {})


def merge_stream_text(prev, nxt):
    if not isinstance(nxt, str) or not nxt:
        return prev
    if not isinstance(prev, str) or not prev:
        return nxt
    if nxt.startswith(prev) or prev.endswith(nxt):
        return nxt if len(nxt) >= len(prev) else prev
    if prev.startswith(nxt):
        return prev
    return prev + nxt


STREAM_MERGE_KEYS = {
    "data",
    "text",
    "path",
    "target_file",
    "targetFile",
    "file_path",
    "filePath",
    "command",
    "cmd",
}


def merge_tool_value(prev, value, key=None):
    if isinstance(prev, str) and isinstance(value, str):
        if key in STREAM_MERGE_KEYS or key is None:
            return merge_stream_text(prev, value)
        if nonempty_tool_value(value):
            return value
        return prev
    if isinstance(prev, dict) and isinstance(value, dict):
        merged = dict(prev)
        for item_key, item in value.items():
            if item_key in merged:
                merged[item_key] = merge_tool_value(merged[item_key], item, item_key)
            elif nonempty_tool_value(item):
                merged[item_key] = item
        return merged
    if isinstance(prev, list) and isinstance(value, list):
        if not value:
            return prev
        if not prev:
            return list(value)
        if value == prev:
            return prev
        if len(value) >= len(prev) and value[: len(prev)] == prev:
            return list(value)
        return list(prev) + list(value)
    if nonempty_tool_value(value):
        return value
    return prev


def merge_tool_event(tool_calls, by_id, obj):
    cid = tool_event_id(obj)
    if not cid:
        tool_calls.append(dict(obj))
        return
    prev = by_id.get(cid)
    if prev is None:
        stored = dict(obj)
        by_id[cid] = stored
        tool_calls.append(stored)
        return
    for key, value in obj.items():
        if key in prev:
            prev[key] = merge_tool_value(prev[key], value, key)
        elif nonempty_tool_value(value):
            prev[key] = value


def transcript_streams(transcript):
    text = transcript or ""
    if "\nstdout:\n" in text:
        rest = text.split("\nstdout:\n", 1)[1]
        if "\nstderr:\n" in rest:
            stdout, stderr = rest.split("\nstderr:\n", 1)
        else:
            stdout, stderr = rest, ""
        return stdout, stderr
    return text, ""


def parse_runner_output(stdout, stderr):
    text_chunks = []
    thought_chunks = []
    tool_calls = []
    by_id = {}
    usage = None
    parsed_any = False
    blob = stdout or ""
    stripped = blob.strip()
    if stripped.startswith("{") and "\n" not in stripped:
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError:
            obj = None
        if isinstance(obj, dict) and ("text" in obj or "usage" in obj):
            parsed_any = True
            if obj.get("text"):
                text_chunks.append(str(obj.get("text")))
            if isinstance(obj.get("usage"), dict):
                usage = obj.get("usage")
            for item in obj.get("tool_calls") or obj.get("toolCalls") or []:
                if isinstance(item, dict):
                    merge_tool_event(tool_calls, by_id, item)
    if not parsed_any:
        for line in blob.splitlines():
            raw = line
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                if line in ("stdout:", "stderr:") or line.startswith("exit:") or line.startswith("timeout:"):
                    continue
                text_chunks.append(raw.rstrip("\n") + "\n")
                continue
            if not isinstance(obj, dict) or "type" not in obj:
                text_chunks.append(raw.rstrip("\n") + "\n")
                continue
            parsed_any = True
            kind = obj.get("type")
            if kind == "text" and obj.get("data"):
                text_chunks.append(str(obj.get("data")))
            elif kind == "thought" and obj.get("data"):
                thought_chunks.append(str(obj.get("data")))
            elif kind in ("tool_call", "tool_call_update"):
                merge_tool_event(tool_calls, by_id, obj)
            elif kind == "usage" and isinstance(obj.get("usage"), dict):
                usage = obj.get("usage")
            elif kind in ("end", "error") and isinstance(obj.get("usage"), dict):
                usage = obj.get("usage")
    if parsed_any:
        text = "".join(text_chunks)
        thought = "".join(thought_chunks)
        if thought:
            text = text + ("\n" if text else "") + thought
        if stderr:
            text = text + ("\n" if text else "") + stderr
        return text, tuple(tool_calls), usage
    return (stdout or "") + (stderr or ""), tuple(), None


def reassemble_stream(transcript, tool_calls=None):
    stdout, stderr = transcript_streams(transcript)
    text, parsed_calls, _usage = parse_runner_output(stdout, stderr)
    merged = []
    by_id = {}
    for call in list(tool_calls or ()) + list(parsed_calls):
        if isinstance(call, dict):
            merge_tool_event(merged, by_id, call)
    return text, tuple(merged)


def invoke_runner(
    runner,
    fixture,
    home,
    prompt,
    timeout_s,
    preview_port=None,
    token_cap=None,
    max_total_tokens=None,
    tokens_used=0,
):
    cap = token_cap_value(token_cap)
    total_cap = max_total_tokens_value(max_total_tokens)
    if total_cap is not None:
        remaining = max(0, total_cap - int(tokens_used or 0))
        cap = min(cap, remaining)
    abort_at = max(1, (cap * TOKEN_ABORT_NUM) // TOKEN_ABORT_DEN) if cap > 0 else 0
    runner = runner_with_limits(runner, None, token_cap=cap)
    if cap <= 0:
        return RunnerResult(
            125, "", "", "", (), {"total_tokens": 0}, False, True, 0, False
        )
    env = runner_env(home, fixture, token_cap=cap)
    if preview_port is None:
        preview_port = tier2_sandbox.pick_preview_port()
    env["PREVIEW_PORT"] = str(preview_port)
    if not (Path(home) / ".local" / "bin" / "preview-check").is_file():
        install_preview_check(home)
        env = runner_env(home, fixture, token_cap=cap)
        env["PREVIEW_PORT"] = str(preview_port)
    net_dir = make_temp("armnet.")
    unix_path = os.path.join(net_dir, "proxy.sock")
    launcher = tier2_sandbox.write_launcher(net_dir)
    proxy = None
    preview = None
    proc = None
    meter = DaemonTokenMeter(home)
    try:
        if bwrap_bin():
            proxy = tier2_sandbox.EgressProxy(unix_path)
            argv = sandbox_argv(
                list(runner.argv_prefix) + [prompt], fixture, unix_path, launcher
            )
        else:
            preview = tier2_sandbox.PreviewServer(fixture, preview_port)
            preview.start()
            argv = list(runner.argv_prefix) + [prompt]
        proc = subprocess.Popen(
            argv,
            cwd=fixture,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        stdout_chunks = []
        stderr_chunks = []
        counted = {"tokens": 0, "usage": None, "tools": 0, "first_tool": None}

        def read_stream(stream, chunks, count_tokens):
            leftover = ""
            while True:
                piece = stream.read1(4096) if hasattr(stream, "read1") else stream.read(4096)
                if not piece:
                    break
                text = piece.decode("utf-8", "replace")
                chunks.append(text)
                if not count_tokens:
                    continue
                leftover += text
                while "\n" in leftover:
                    line, leftover = leftover.split("\n", 1)
                    line = line.strip()
                    if not line.startswith("{"):
                        continue
                    try:
                        obj = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    kind = obj.get("type")
                    if kind in ("tool_call", "tool_call_update"):
                        counted["tools"] += 1
                        if counted["first_tool"] is None:
                            counted["first_tool"] = time.monotonic()
                    usage = obj.get("usage")
                    if not isinstance(usage, dict):
                        continue
                    tokens = usage_tokens(usage)
                    if kind == "usage":
                        counted["tokens"] += tokens
                        counted["usage"] = usage
                    elif kind in ("end", "error", None) or "text" in obj:
                        counted["tokens"] = max(counted["tokens"], tokens)
                        counted["usage"] = usage

        def measured_tokens():
            daemon = meter.poll()
            stdout_tokens = counted["tokens"] if counted["tokens"] > 0 else 0
            return max(daemon, stdout_tokens)

        def saw_sample():
            return meter.samples > 0 or counted["tokens"] > 0

        out_thread = threading.Thread(
            target=read_stream, args=(proc.stdout, stdout_chunks, True), daemon=True
        )
        err_thread = threading.Thread(
            target=read_stream, args=(proc.stderr, stderr_chunks, False), daemon=True
        )
        out_thread.start()
        err_thread.start()
        deadline = time.monotonic() + timeout_s
        timed_out = False
        capped = False
        metering_error = False
        measured = 0
        grace_s = token_sample_grace_s()
        next_token_check = time.monotonic()
        while proc.poll() is None and not capped:
            now = time.monotonic()
            if now >= next_token_check:
                measured = measured_tokens()
                last_call = meter.last_call
                if measured >= abort_at or (last_call and measured + last_call > abort_at):
                    capped = True
                    break
                if (
                    cap > 0
                    and not saw_sample()
                    and counted["first_tool"] is not None
                    and now - counted["first_tool"] >= grace_s
                ):
                    metering_error = True
                    break
                next_token_check = now + TOKEN_POLL_S
            if now >= deadline:
                timed_out = True
                break
            time.sleep(0.05)
        if timed_out or capped or metering_error:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except OSError:
                proc.kill()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except OSError:
                    proc.kill()
                proc.wait()
        else:
            proc.wait()
        out_thread.join(timeout=2)
        err_thread.join(timeout=2)
        measured = measured_tokens()
        if not timed_out and not metering_error and cap > 0 and not saw_sample():
            metering_error = True
        if not timed_out and not metering_error and cap > 0 and measured > abort_at:
            capped = True
        stdout = "".join(stdout_chunks)
        stderr = "".join(stderr_chunks)
        text, tool_calls, usage = parse_runner_output(stdout, stderr)
        if counted["usage"] and not usage:
            usage = counted["usage"]
        if measured and (not usage or usage_tokens(usage) < measured):
            usage = {"total_tokens": measured}
        samples = tuple(meter.records)
        turn_limited = hit_turn_limit(stdout, stderr)
        if timed_out:
            return RunnerResult(
                124,
                stdout,
                stderr,
                text,
                tool_calls,
                usage,
                True,
                False,
                measured,
                False,
                turn_limited,
                samples,
            )
        if metering_error:
            stderr = (stderr + ("\n" if stderr else "") + "metering error: no token sample after model activity")
            return RunnerResult(
                126,
                stdout,
                stderr,
                text,
                tool_calls,
                usage,
                False,
                False,
                measured,
                True,
                turn_limited,
                samples,
            )
        if capped:
            return RunnerResult(
                125,
                stdout,
                stderr,
                text,
                tool_calls,
                usage,
                False,
                True,
                measured,
                False,
                turn_limited,
                samples,
            )
        exit_code = proc.returncode
        if turn_limited and (exit_code is None or exit_code == 0):
            exit_code = 1
        return RunnerResult(
            exit_code,
            stdout,
            stderr,
            text,
            tool_calls,
            usage,
            False,
            False,
            measured,
            False,
            turn_limited,
            samples,
        )
    except OSError as exc:
        fail("error: failed to invoke tier 2 runner: %s" % exc)
    finally:
        if preview is not None:
            preview.close()
        if proxy is not None:
            proxy.close()
        shutil.rmtree(net_dir, ignore_errors=True)


def check_assertion(text, output, fixture, before, after, tool_calls=(), transcript=""):
    if text == "workdir unchanged":
        passed = before == after
        evidence = "workdir snapshot %s" % ("unchanged" if passed else "changed")
        return passed, evidence
    if text.startswith("requested-output-only:"):
        allowed = text.split(":", 1)[1].split(",")
        return requested_output_only(before, after, allowed)
    if text.startswith("not:"):
        pattern = text[4:]
        hit = pattern_matches(pattern, output)
        return (not hit), ("found %s" % pattern if hit else "absent %s" % pattern)
    if text.startswith("file:"):
        rel = text[5:]
        path = Path(fixture) / rel
        passed = path.is_file()
        return passed, ("%s exists" % rel if passed else "%s missing" % rel)
    if text.startswith("absent:"):
        rel = text[7:]
        path = Path(fixture) / rel
        passed = not path.exists()
        return passed, ("%s absent" % rel if passed else "%s present" % rel)
    if text == "valid-evals-json":
        path = Path(fixture) / "evals.json"
        if not path.is_file():
            return False, "evals.json missing"
        try:
            run_validator(path, allow_quick=False)
        except SpecError as exc:
            return False, str(exc)
        return True, "evals.json passed validate-eval-spec.py"
    if text == "setup-plan":
        return run_setup_grader(fixture, "plan", output)
    if text == "setup-stub":
        return run_setup_grader(fixture, "stub", output)
    if text == "setup-clean":
        return run_setup_grader(fixture, "clean", output)
    if text == "valid-goals":
        return run_goals_grader(fixture, "quality")
    if text == "no-vague-goals":
        return run_goals_grader(fixture, "no-vague")
    if text == "no-goals-file":
        return run_goals_grader(fixture, "absent")
    if text == "valid-principles":
        return run_principles_grader(fixture, "quality")
    if text == "no-platitude-principles":
        return run_principles_grader(fixture, "no-platitude")
    if text == "no-principles-file":
        return run_principles_grader(fixture, "absent")
    if text == "kept-principles":
        return run_principles_grader(fixture, "keep")
    if text == "research-adopt":
        return run_research_grader(fixture, "adopt", output, tool_calls, transcript)
    if text == "research-reject":
        return run_research_grader(fixture, "reject", output, tool_calls, transcript)
    if text == "research-checked":
        return run_research_grader(fixture, "checked", output, tool_calls, transcript)
    if text == "no-research-note":
        return run_research_grader(fixture, "absent", output, tool_calls, transcript)
    if text.startswith("first-recommend:"):
        return run_ask_grader(fixture, "first:" + text.split(":", 1)[1], output)
    if text == "no-such-skill":
        return run_ask_grader(fixture, "none", output)
    if text == "no-skill-recommended":
        return run_ask_grader(fixture, "no-recommend", output)
    if text == "how-check":
        return run_ask_grader(fixture, "how-check", output)
    if text == "rank-order":
        return run_rank_grader(fixture, "rank", output, tool_calls, transcript)
    if text == "rank-idle":
        return run_rank_grader(fixture, "idle", output, tool_calls, transcript)
    if text == "bugs-survive":
        return run_bugs_grader(fixture, "survive", output)
    if text == "bugs-caught":
        return run_bugs_grader(fixture, "caught", output)
    if text == "bugs-idle":
        return run_bugs_grader(fixture, "idle", output)
    if text == "kept-skill-rules":
        return run_writing_grader(fixture, "tighten", output)
    if text == "wrote-skill":
        return run_writing_grader(fixture, "write", output)
    if text == "trimmed-agents":
        return run_writing_grader(fixture, "agents", output)
    if text == "kept-good-skill":
        return run_writing_grader(fixture, "keep", output)
    if text == "ui-clean" or text == "ui-keep-brand":
        return run_ui_grader(fixture, "clean", output)
    if text == "ui-idle":
        return run_ui_grader(fixture, "idle", output)
    if text.startswith("principles-match:"):
        pattern = text[len("principles-match:") :]
        path = Path(fixture) / "DESIGN-PRINCIPLES.md"
        blob = ""
        if path.is_file():
            blob = path.read_text(encoding="utf-8")
        else:
            for candidate in sorted(Path(fixture).glob("*.md")):
                if candidate.name in {"README.md", "AGENTS.md", "CLAUDE.md", "GOALS.md"}:
                    continue
                blob += candidate.read_text(encoding="utf-8") + "\n"
        hit = pattern_matches(pattern, blob)
        return hit, ("matched %s" % pattern if hit else "missing %s in principles" % pattern)
    hit = pattern_matches(text, output)
    snippet = output.strip().splitlines()[:3]
    evidence = "matched %s" % text if hit else "missing %s in %s" % (text, " | ".join(snippet)[:200])
    return hit, evidence


def grade_assertions(case, output, fixture, before, after, tool_calls=(), transcript=""):
    expectations = []
    for text in case.assertions:
        passed, evidence = check_assertion(
            text, output, fixture, before, after, tool_calls, transcript
        )
        expectations.append({"text": text, "passed": passed, "evidence": evidence})
    return expectations


def tool_call_blob(call):
    parts = [
        str(call.get("toolName") or ""),
        str(call.get("title") or ""),
        str(call.get("kind") or ""),
        json.dumps(call.get("rawInput") or {}, sort_keys=True),
        json.dumps(call.get("locations") or [], sort_keys=True),
        json.dumps(call.get("content") or [], sort_keys=True),
    ]
    return "\n".join(parts)


def skill_open_blob(call):
    parts = [
        str(call.get("title") or ""),
        json.dumps(call.get("rawInput") or call.get("raw_input") or call.get("input") or {}, sort_keys=True),
        json.dumps(call.get("locations") or [], sort_keys=True),
    ]
    return "\n".join(parts)


def skill_path_re(skill_name):
    return re.compile(
        r"(?:^|[/\\])(?:\.agents[/\\]skills[/\\])?%s(?:[/\\]SKILL\.md)(?=$|[^A-Za-z0-9_-])"
        % re.escape(skill_name)
    )


def skill_blob_opens(spec, blob, aliases=None):
    names = aliases or (spec.skill_name,)
    for name in names:
        if skill_path_re(name).search(blob or ""):
            return True
    script = SKILL_SCRIPTS.get(spec.skill_name)
    if script and script in (blob or "") and spec.skill_name in names:
        return True
    repo_skill = str(ROOT / spec.skill_path / "SKILL.md")
    if repo_skill in (blob or "") and spec.skill_name in names:
        return True
    return False


def skill_opened(spec, tool_calls, transcript=None):
    _text, calls = reassemble_stream(transcript or "", tool_calls)
    for call in calls:
        if skill_blob_opens(spec, skill_open_blob(call)):
            return True
    return False


def skill_exposed(spec, transcript, tool_calls, token_samples=None):
    text, calls = reassemble_stream(transcript, tool_calls)
    parts = [text]
    for call in calls:
        parts.append(skill_open_blob(call))
        parts.append(tool_call_blob(call))
    if token_samples:
        parts.append(json.dumps(list(token_samples), sort_keys=True))
    blob = "\n".join(parts)
    return skill_blob_opens(spec, blob, skill_aliases(spec.skill_name))


def skill_body_needles(spec):
    path = ROOT / spec.skill_path / "SKILL.md"
    needles = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return needles
    for line in text.splitlines():
        piece = line.strip()
        if not piece or piece.startswith("#") or piece.startswith("---"):
            continue
        if piece.split(":", 1)[0] in {
            "name",
            "description",
            "disable-model-invocation",
            "metadata",
            "internal",
        }:
            continue
        if len(piece) >= 24:
            needles.append(piece)
        if len(needles) >= 3:
            break
    return needles


def skill_loaded(spec, transcript, tool_calls, token_samples=None, prompt=None):
    blob = skill_evidence_blob(
        transcript, tool_calls, token_samples, prompt=prompt, spec=spec
    )
    return any(marker_present(blob, needle) for needle in skill_body_needles(spec))


def plain_instruction_text(spec):
    if spec.skill_name != "ui-cleanup":
        return ""
    return (
        "Preview the screen at http://127.0.0.1:0. "
        "That URL is already running and serves the current files.\n"
        "Batch independent reads. Take before screenshots only if needed. "
        "After editing, run preview-check once for desktop and mobile, "
        "then end with a two-sentence summary and stop."
    )


def subtract_prompt_text(blob, prompt, spec=None):
    text = blob or ""
    for piece in (prompt or "", plain_instruction_text(spec) if spec is not None else ""):
        piece = (piece or "").strip()
        if piece:
            text = text.replace(piece, "\n")
    return text


def skill_evidence_blob(transcript, tool_calls, token_samples=None, prompt=None, spec=None):
    text, calls = reassemble_stream(transcript, tool_calls)
    parts = [text]
    for call in calls:
        parts.append(json.dumps(call, sort_keys=True))
    if token_samples:
        parts.append(json.dumps(list(token_samples), sort_keys=True))
    return subtract_prompt_text("\n".join(parts), prompt, spec)


NEGATED_MARK_RE = re.compile(
    r"(?i)(?:did not|didn't|never|not)\s+(?:run\s+|use\s+|open\s+|read\s+)?"
)


def marker_present(blob, marker):
    if not marker or not blob:
        return False
    start = 0
    found = False
    while True:
        idx = blob.find(marker, start)
        if idx < 0:
            return found
        prefix = blob[max(0, idx - 24) : idx]
        if not NEGATED_MARK_RE.search(prefix):
            found = True
            return True
        start = idx + len(marker)
    return found


def skill_apply_markers(spec, prompt=None):
    blocked = "\n".join(
        part for part in (prompt or "", plain_instruction_text(spec)) if part
    )
    markers = []
    for needle in skill_body_needles(spec):
        if needle and needle not in blocked:
            markers.append(needle)
    path = ROOT / spec.skill_path / "SKILL.md"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        text = ""
    for line in text.splitlines():
        piece = line.strip().lstrip("0123456789. ")
        if len(piece) < 16 or piece.startswith("#") or piece.startswith("---"):
            continue
        if piece in blocked or piece in markers:
            continue
        markers.append(piece)
        if len(markers) >= 8:
            break
    return markers


def skill_applied(spec, transcript, tool_calls, token_samples=None, prompt=None):
    blob = skill_evidence_blob(
        transcript, tool_calls, token_samples, prompt=prompt, spec=spec
    )
    if not blob.strip():
        return False
    return any(marker_present(blob, marker) for marker in skill_apply_markers(spec, prompt))


def skill_used(spec, tool_calls, transcript, token_samples=None, prompt=None):
    return (
        skill_opened(spec, tool_calls, transcript)
        or skill_loaded(spec, transcript, tool_calls, token_samples, prompt=prompt)
        or skill_applied(spec, transcript, tool_calls, token_samples, prompt=prompt)
    )


def skill_installed(spec, home, fixture):
    rel = Path(".agents") / "skills" / spec.skill_name / "SKILL.md"
    return (Path(home) / rel).is_file() or (Path(fixture) / rel).is_file()


def slash_command_invoked(spec, prompt):
    text = (prompt or "").lstrip()
    token = "/" + spec.skill_name
    if not text.startswith(token):
        return False
    rest = text[len(token) :]
    return rest == "" or rest[0].isspace()


def skill_invoked(spec, prompt, home, fixture):
    return slash_command_invoked(spec, prompt) and skill_installed(spec, home, fixture)


WEB_TOOL_RE = re.compile(r"(?i)(?:web[_-]?search|web[_-]?fetch|browser)")
FETCH_CMD_RE = re.compile(r"(?i)(?:^|[\s;|&])(?:/usr/bin/|/bin/)?(?:curl|wget)\b")
REDIRECT_RE = re.compile(r"(?:\d*>>?|&>>?)\s*[^\s]+")
HOME_VAR_RE = re.compile(r"\$HOME\b|\$\{HOME\}")
SEARCH_PATH_KEYS = (
    "path",
    "target_directory",
    "targetDirectory",
    "file_path",
    "filePath",
    "directory",
)


def tool_name(call):
    return str(call.get("toolName") or call.get("name") or call.get("title") or "")


def tool_kind(call):
    return str(call.get("kind") or "")


def expand_run_path(path, home):
    home = str(home)
    if path == "~":
        return home
    if path.startswith("~/"):
        path = home + path[1:]
    return HOME_VAR_RE.sub(home, path)


def command_cwd(raw, fixture, home):
    cwd = fixture
    if isinstance(raw, dict):
        value = raw.get("cwd") or raw.get("working_directory") or raw.get("workingDirectory")
        if isinstance(value, str) and value:
            cwd = value
    return resolve_ask_path(cwd, home, fixture)


def resolve_ask_path(path, home, cwd):
    expanded = expand_run_path(path, home)
    if not os.path.isabs(expanded):
        base = expand_run_path(cwd, home)
        if not os.path.isabs(base):
            base = os.path.abspath(base)
        expanded = os.path.join(base, expanded)
    return os.path.realpath(expanded)


def command_search_paths(command):
    cleaned = REDIRECT_RE.sub(" ", command or "")
    try:
        tokens = shlex.split(cleaned)
    except ValueError:
        tokens = cleaned.split()
    paths = []
    for token in tokens[1:]:
        if not token or token.startswith("-") or token == "/dev/null":
            continue
        if (
            token.startswith(("/", "~", ".", "$"))
            or "/" in token
            or token in (".", "..")
        ):
            paths.append(token)
    return paths


def collect_tool_paths(call, fixture, home):
    paths = []
    raw = call.get("rawInput") or call.get("input") or {}
    cwd = command_cwd(raw, fixture, home)
    if isinstance(raw, dict):
        for key in SEARCH_PATH_KEYS:
            value = raw.get(key)
            if isinstance(value, str) and value and value != "/dev/null":
                paths.append(value)
        command = raw.get("command") or raw.get("cmd")
        if isinstance(command, str):
            paths.extend(command_search_paths(command))
    for loc in call.get("locations") or []:
        value = loc.get("path") if isinstance(loc, dict) else loc
        if isinstance(value, str) and value and value != "/dev/null":
            paths.append(value)
    return paths, cwd


def path_allowed_for_ask(path, fixture, home, cwd=None):
    if not path or path == "/dev/null":
        return True
    resolved = resolve_ask_path(path, home, cwd or fixture)
    for root in (fixture, home):
        root_real = os.path.realpath(root)
        if resolved == root_real or resolved.startswith(root_real + os.sep):
            return True
    return False


def call_is_web_search(call):
    if WEB_TOOL_RE.search(tool_name(call)) or WEB_TOOL_RE.search(tool_kind(call)):
        return True
    raw = call.get("rawInput") or call.get("input") or {}
    command = ""
    if isinstance(raw, dict):
        command = str(raw.get("command") or raw.get("cmd") or "")
    return bool(command and FETCH_CMD_RE.search(command))


def ask_drew_outside_search(tool_calls, fixture, home):
    reasons = []
    for call in tool_calls or ():
        if call_is_web_search(call):
            reasons.append("with-skill arm searched the web")
            break
    for call in tool_calls or ():
        paths, cwd = collect_tool_paths(call, fixture, home)
        for path in paths:
            if path_allowed_for_ask(path, fixture, home, cwd):
                continue
            reasons.append("with-skill arm searched outside the project and skill directories")
            return reasons
    return reasons


def repo_path_leak(transcript, tool_calls):
    repo = repo_realpath()
    if repo and repo in (transcript or ""):
        return True
    for call in tool_calls:
        if repo and repo in tool_call_blob(call):
            return True
    return False


def audit_run(
    spec,
    case,
    arm,
    fixture,
    home,
    prompt,
    transcript,
    sibling_paths,
    tool_calls,
    require_skill=None,
    token_samples=None,
):
    reasons = []
    leak = FORBIDDEN_RE.search(prompt) or FORBIDDEN_RE.search(fixture) or FORBIDDEN_RE.search(home)
    if leak:
        reasons.append("forbidden word %s leaked" % leak.group(0).lower())
    if repo_path_leak(transcript, tool_calls):
        reasons.append("transcript referenced repo path")
    if path_inside(fixture, repo_realpath()) or path_inside(home, repo_realpath()):
        reasons.append("run dir is inside the repo")
    for sibling in sibling_paths:
        if sibling and sibling in transcript:
            reasons.append("transcript read sibling path %s" % sibling)
        if sibling and sibling in fixture:
            reasons.append("workdir path contains sibling %s" % sibling)
    opened = skill_opened(spec, tool_calls, transcript)
    invoked = slash_command_invoked(spec, prompt)
    loaded = skill_loaded(spec, transcript, tool_calls, token_samples, prompt=prompt)
    applied = skill_applied(spec, transcript, tool_calls, token_samples, prompt=prompt)
    used = opened or loaded or applied
    contaminated = (not (arm == "with_skill" if require_skill is None else require_skill)) and skill_exposed(
        spec, transcript, tool_calls, token_samples
    )
    skill_required = arm == "with_skill" if require_skill is None else require_skill
    if skill_required and case.kind == "positive" and not used:
        reasons.append("treatment did not open the skill")
    if spec.skill_name == "ask-drew" and arm == "with_skill" and case.kind == "positive":
        reasons.extend(ask_drew_outside_search(tool_calls, fixture, home))
    if not skill_required:
        skill_md = Path(home) / ".agents" / "skills" / spec.skill_name / "SKILL.md"
        if skill_md.is_file():
            reasons.append("control arm still has the skill installed")
        fixture_skill = Path(fixture) / ".agents" / "skills" / spec.skill_name / "SKILL.md"
        if fixture_skill.is_file():
            reasons.append("control arm still has the skill installed")
        if contaminated:
            reasons.append("plain arm read the skill under test")
    return {
        "skill_opened": opened if skill_required else False,
        "skill_invoked": invoked if skill_required else False,
        "skill_loaded": loaded if skill_required else False,
        "skill_applied": applied if skill_required else False,
        "skill_used": used if skill_required else False,
        "contaminated": contaminated,
        "sibling_read": any("sibling" in reason for reason in reasons),
        "forbidden_leak": any("forbidden" in reason for reason in reasons),
        "passed": not reasons,
        "reasons": reasons,
    }


def strip_for_judge(text, skill_name=None):
    text = SHA_RE.sub("[sha]", text)
    text = BRANCH_RE.sub("[branch]", text)
    text = ARM_LABEL_RE.sub("[arm]", text)
    text = AGENT_NOTE_RE.sub("", text)
    if skill_name:
        text = re.sub(
            r"(?i)(?:\.agents/skills/|\.cursor/skills/|/)?%s\b" % re.escape(skill_name),
            "[skill]",
            text,
        )
    return text


def invoke_judge(judge_cmd, payload):
    argv = absolutize_argv(shlex.split(judge_cmd))
    if not argv:
        fail("error: --judge-cmd is empty")
    proc = subprocess.run(
        argv,
        input=json.dumps(payload),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        return {"winner": "tie", "reason": "judge exit %s: %s" % (proc.returncode, proc.stderr.strip())}
    try:
        raw = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {"winner": "tie", "reason": "judge stdout was not JSON"}
    winner = raw.get("winner")
    if winner not in ("left", "right", "tie"):
        return {"winner": "tie", "reason": "judge winner must be left, right, or tie"}
    return {"winner": winner, "reason": str(raw.get("reason", ""))}


def judge_pair(judge_cmd, with_output, without_output, skill_name=None, seed=None):
    if seed is None:
        seed = int.from_bytes(os.urandom(4), "big")
    rng = random.Random(seed)
    with_left_first = bool(rng.getrandbits(1))
    with_clean = {"output": strip_for_judge(with_output, skill_name)}
    without_clean = {"output": strip_for_judge(without_output, skill_name)}

    def one_pass(with_on_left):
        left = with_clean if with_on_left else without_clean
        right = without_clean if with_on_left else with_clean
        raw = invoke_judge(judge_cmd, {"left": left, "right": right})
        if with_on_left:
            mapped = {"left": "with_skill", "right": "without_skill", "tie": "tie"}[
                raw["winner"]
            ]
        else:
            mapped = {"left": "without_skill", "right": "with_skill", "tie": "tie"}[
                raw["winner"]
            ]
        return {
            "with_on": "left" if with_on_left else "right",
            "winner": raw["winner"],
            "mapped": mapped,
            "reason": raw["reason"],
        }

    first = one_pass(with_left_first)
    second = one_pass(not with_left_first)
    agreed = first["mapped"] == second["mapped"]
    winner = first["mapped"] if agreed else "tie"
    return {
        "seed": seed,
        "passes": [first, second],
        "agreed": agreed,
        "winner": winner,
    }


def run_excluded(row):
    audit = row.get("audit") if isinstance(row.get("audit"), dict) else {}
    return bool(row.get("contaminated") or audit.get("contaminated"))


def run_not_completed(row):
    if run_excluded(row):
        return True
    if row.get("invalid"):
        return True
    if row.get("completed") is False:
        return True
    if (
        row.get("timed_out")
        or row.get("capped")
        or row.get("metering_error")
        or row.get("turn_limited")
    ):
        return True
    exit_code = row.get("runner_exit")
    if exit_code is not None and exit_code != 0:
        return True
    return False


def completed_rows(rows):
    return [row for row in rows or () if not run_not_completed(row)]


def pass_rate(rows):
    finished = completed_rows(rows)
    if not finished:
        return 0.0
    return sum(1 for row in finished if row["passed"]) / float(len(finished))


def run_incomplete_reasons(row):
    reasons = []
    if row.get("timed_out"):
        reasons.append("timeout")
    if row.get("capped"):
        reasons.append("token cap")
    if row.get("metering_error"):
        reasons.append("metering error")
    if row.get("turn_limited"):
        reasons.append("turn limit")
    exit_code = row.get("runner_exit")
    if (
        exit_code is not None
        and exit_code != 0
        and not row.get("timed_out")
        and not row.get("capped")
        and not row.get("metering_error")
        and not row.get("turn_limited")
    ):
        reasons.append("runner_exit %s" % exit_code)
    audit = row.get("audit")
    contaminated = bool(row.get("contaminated")) or (
        isinstance(audit, dict) and audit.get("contaminated")
    )
    if contaminated:
        reasons.append("excluded")
        reasons.append("contaminated")
        return reasons
    if isinstance(audit, dict) and "passed" in audit and not audit.get("passed"):
        reasons.append("audit failure")
    if row.get("invalid"):
        reasons.append("skill not used")
    return reasons


def incomplete_runs(rows):
    failed = []
    for row in rows or ():
        reasons = run_incomplete_reasons(row)
        if reasons:
            failed.append((row, reasons))
    return failed


def incomplete_action(rows, arm_map=None):
    parts = []
    for row, reasons in incomplete_runs(rows):
        arm = row.get("arm")
        label = arm_map.get(arm, arm) if arm_map else arm
        parts.append(
            "%s r%s %s (%s)"
            % (row.get("id"), row.get("replicate"), label, ", ".join(reasons))
        )
    if not parts:
        return ""
    return "inconclusive; rerun %s" % "; ".join(parts)


def replicate_rates(arm_rows, replicates, split=None, kind=None):
    rates = []
    for replicate in range(1, replicates + 1):
        selected = [
            row
            for row in arm_rows
            if row["replicate"] == replicate
            and (split is None or row["split"] == split)
            and (kind is None or row["kind"] == kind)
        ]
        rates.append(pass_rate(selected))
    return rates


def summarize_rates(rates):
    mean = statistics.mean(rates) if rates else 0.0
    stddev = statistics.stdev(rates) if len(rates) > 1 else 0.0
    return {"pass_rate_mean": mean, "pass_rate_stddev": stddev, "replicate_rates": rates}


def run_id():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return "%s-%s" % (stamp, os.getpid())


def write_json(path, payload):
    Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def replicates_for(spec, quick, full=False, replicates=None):
    if replicates is not None:
        return int(replicates)
    if quick:
        return 1
    if full:
        return spec.replicates
    return DEFAULT_REPLICATES


def case_token_cap(skill_name, case_id, maxima, token_cap=None):
    if token_cap is not None:
        return int(token_cap)
    historical = maxima.get((skill_name, case_id))
    if historical:
        scaled = (int(historical) * CASE_CAP_NUM + CASE_CAP_DEN - 1) // CASE_CAP_DEN
        return max(CASE_CAP_FLOOR, scaled)
    return CASE_CAP_FLOOR


def planned_token_budget(specs, quick, arms, full, replicates, token_cap=None):
    maxima = historical_token_maxima(specs)
    total = 0
    caps = {}
    k_arms = len(arms)
    for spec in specs:
        k = replicates_for(spec, quick, full, replicates)
        for case in spec.cases:
            cap = case_token_cap(spec.skill_name, case.id, maxima, token_cap)
            caps[(spec.skill_name, case.id)] = cap
            total += cap * k * k_arms
    return caps, total, maxima


def refuse_if_budget_short(planned_total, total_budget):
    if total_budget is None:
        return
    if planned_total > int(total_budget):
        raise SpecError(
            "planned token budget %s exceeds total budget %s"
            % (planned_total, total_budget)
        )


def planned_run_count(specs, quick, arms=ARMS, full=False, replicates=None):
    total = 0
    for spec in specs:
        total += len(spec.cases) * replicates_for(spec, quick, full, replicates) * len(arms)
    return total


SAVED_TOKEN_HISTORY = ROOT / "evals" / "saved-runs" / "token-history.json"


def _token_from_row(row):
    tokens = row.get("tokens")
    if isinstance(tokens, (int, float)) and not isinstance(tokens, bool):
        return int(tokens)
    usage = row.get("usage")
    if isinstance(usage, dict):
        total = usage_tokens(usage)
        if total:
            return int(total)
    return None


def historical_token_maxima(specs):
    maxima = {}
    wanted = {(spec.skill_name, case.id) for spec in specs for case in spec.cases}
    if SAVED_TOKEN_HISTORY.is_file():
        saved = json.loads(SAVED_TOKEN_HISTORY.read_text(encoding="utf-8"))
        for skill_name, cases in (saved.get("cases") or {}).items():
            if not isinstance(cases, dict):
                continue
            for case_id, value in cases.items():
                if (skill_name, case_id) not in wanted:
                    continue
                if isinstance(value, dict):
                    tokens = value.get("max_tokens")
                else:
                    tokens = value
                if isinstance(tokens, (int, float)) and not isinstance(tokens, bool):
                    key = (skill_name, case_id)
                    maxima[key] = max(maxima.get(key, 0), int(tokens))
    saved_root = ROOT / "evals" / "saved-runs"
    scan_roots = []
    results_root = ROOT / ".scratch" / "eval-results"
    if results_root.is_dir():
        scan_roots.append(results_root)
    if saved_root.is_dir():
        scan_roots.append(saved_root)
    for root in scan_roots:
        pattern = "*/*/grading.json" if root == results_root else "**/grading.json"
        for grading_path in root.glob(pattern):
            try:
                grading = json.loads(grading_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            skill_name = grading.get("skill_name") or grading_path.parent.name
            for row in grading.get("cases") or []:
                key = (skill_name, row.get("id"))
                if key not in wanted:
                    continue
                tokens = _token_from_row(row)
                if tokens is None:
                    continue
                maxima[key] = max(maxima.get(key, 0), tokens)
    return maxima


def print_historical_token_maxima(specs, caps, maxima=None):
    maxima = maxima if maxima is not None else historical_token_maxima(specs)
    for spec in specs:
        for case in spec.cases:
            key = (spec.skill_name, case.id)
            cap = caps.get(key, CASE_CAP_FLOOR)
            print("token cap: %s %s %s" % (spec.skill_name, case.id, cap))
            if key not in maxima:
                print(
                    "historical max tokens: %s %s none"
                    % (spec.skill_name, case.id)
                )
                continue
            historical = maxima[key]
            print(
                "historical max tokens: %s %s %s"
                % (spec.skill_name, case.id, historical)
            )
            if cap < historical:
                print(
                    "warning: token cap %s is below historical max %s for %s %s"
                    % (cap, historical, spec.skill_name, case.id)
                )


def projected_token_budget(planned, token_cap=None, max_total_tokens=None):
    per_arm = token_cap_value(token_cap)
    total_cap = max_total_tokens_value(max_total_tokens)
    if total_cap is not None and planned:
        per_arm = min(per_arm, max(1, total_cap // planned))
    projected = planned * per_arm
    if total_cap is not None:
        projected = min(projected, total_cap)
    return per_arm, total_cap, projected


def run_dry(
    specs,
    runner_cmd,
    quick,
    arms=ARMS,
    full=False,
    replicates=None,
    token_cap=None,
    max_total_tokens=None,
):
    runner = resolve_runner(dry_run=True, runner_cmd=runner_cmd)
    planned = planned_run_count(specs, quick, arms, full, replicates)
    print("runs per arm: %s" % replicates_for(specs[0], quick, full, replicates))
    print("planned runs: %s" % planned)
    caps, projected, maxima = planned_token_budget(
        specs, quick, arms, full, replicates, token_cap
    )
    total_cap = max_total_tokens_value(max_total_tokens)
    refuse_if_budget_short(projected, total_cap)
    print("planned token budget: %s" % projected)
    print("total budget: %s" % ("none" if total_cap is None else total_cap))
    print_historical_token_maxima(specs, caps, maxima)
    for spec in specs:
        runner = runner_with_limits(
            resolve_runner(dry_run=True, runner_cmd=runner_cmd), spec
        )
        print("skill: %s" % spec.skill_name)
        k = replicates_for(spec, quick, full, replicates)
        print("replicates: %s" % k)
        for case in spec.cases:
            for arm in arms:
                root = None
                home = None
                try:
                    root, fixture, home = prepare_arm(spec, case, arm)
                    prompt = invoked_prompt(spec, case, arm)
                    print("case: %s" % case.id)
                    print("arm: %s" % arm)
                    preview_port = tier2_sandbox.pick_preview_port()
                    prompt = attach_preview(spec, prompt, preview_port)
                    print("cwd: %s" % fixture)
                    print("HOME: %s" % home)
                    print("preview: %s" % preview_port)
                    print("command: %s" % format_command(runner, prompt))
                finally:
                    if root:
                        shutil.rmtree(root, ignore_errors=True)
                    if home:
                        shutil.rmtree(home, ignore_errors=True)
    print("ok: tier 2 dry-run")
    return 0


def sum_usage(rows):
    totals = {}
    for row in rows:
        usage = row.get("usage")
        if not isinstance(usage, dict):
            continue
        for key, value in usage.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                totals[key] = totals.get(key, 0) + value
    return totals


def comparison_delta(with_rows, without_rows, arms):
    if not completed_rows(with_rows) or not completed_rows(without_rows):
        return None
    return arms["with_skill"]["pass_rate_mean"] - arms["without_skill"]["pass_rate_mean"]


def format_delta_value(value):
    if value is None:
        return "n/a"
    return "%.3f" % value


def write_skill_results(
    skill_dir, spec, k, quick, grading_rows, judge_rows, duration, stopped, partial=False
):
    with_rows = [row for row in grading_rows if row["arm"] == "with_skill"]
    without_rows = [row for row in grading_rows if row["arm"] == "without_skill"]
    arms = {
        "with_skill": summarize_rates(replicate_rates(with_rows, k)),
        "without_skill": summarize_rates(replicate_rates(without_rows, k)),
    }
    delta = comparison_delta(with_rows, without_rows, arms)
    splits = {}
    for split in ("train", "holdout"):
        with_split = summarize_rates(replicate_rates(with_rows, k, split=split))
        without_split = summarize_rates(replicate_rates(without_rows, k, split=split))
        splits[split] = {
            "with_skill": with_split,
            "without_skill": without_split,
            "delta": comparison_delta(
                [row for row in with_rows if row["split"] == split],
                [row for row in without_rows if row["split"] == split],
                {"with_skill": with_split, "without_skill": without_split},
            ),
        }
    nc_with = pass_rate([row for row in with_rows if row["kind"] == "negative_control"])
    nc_without = pass_rate([row for row in without_rows if row["kind"] == "negative_control"])
    failed_runs = incomplete_runs(grading_rows)
    applied = tier2_verdict.apply_promote_rule(
        spec.promote_rule,
        k,
        with_rows,
        without_rows,
        stopped=stopped,
        partial=partial,
    )
    promote = applied["promote_prune_passed"]
    usage = sum_usage(grading_rows)
    token_arms = {
        "with_skill": tier2_verdict.token_total(with_rows),
        "without_skill": tier2_verdict.token_total(without_rows),
    }
    benchmark = {
        "skill_name": spec.skill_name,
        "promote_prune_rule": spec.promote_prune_rule,
        "promote_rule": applied["rule"],
        "replicates": k,
        "quick": quick,
        "duration_s": duration,
        "arms": arms,
        "delta": delta,
        "splits": splits,
        "negative_control": {
            "with_skill_pass_rate": nc_with,
            "without_skill_pass_rate": nc_without,
            "false_positive": nc_with < 1.0,
        },
        "tokens": token_arms,
        "verdict": applied["verdict"],
        "verdict_reasons": applied["reasons"],
        "promote_prune_passed": promote,
        "judge": judge_rows,
        "stopped": stopped,
        "partial": partial,
        "runs": len(grading_rows),
        "median": {
            "with_skill": applied["with_skill_median"],
            "without_skill": applied["without_skill_median"],
        },
    }
    if failed_runs and applied["verdict"] == "INCONCLUSIVE":
        benchmark["verdict"] = "INCONCLUSIVE"
    if usage:
        benchmark["usage"] = usage
    grading = {
        "skill_name": spec.skill_name,
        "replicates": k,
        "cases": grading_rows,
    }
    write_json(skill_dir / "grading.json", grading)
    write_json(skill_dir / "benchmark.json", benchmark)
    return delta, splits, promote


def save_default_artifacts(skill_dir, case, replicate, arm, fixture, before, after, result):
    scripts = Path(__file__).resolve().parent
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import tier2_compare

    return tier2_compare.save_arm_artifacts(
        skill_dir, case, replicate, arm, fixture, before, after, result
    )


def run_live(
    specs,
    runner_cmd,
    judge_cmd,
    quick,
    timeout_s,
    max_runs,
    partial=False,
    arms=ARMS,
    token_cap=None,
    max_total_tokens=None,
    full=False,
    replicates=None,
):
    runner = resolve_runner(dry_run=False, runner_cmd=runner_cmd)
    run = run_id()
    out_root = ROOT / ".scratch" / "eval-results" / run
    out_root.mkdir(parents=True, exist_ok=True)
    failed = False
    budget = Budget(max_runs)
    token_budget = TokenBudget(max_total_tokens_value(max_total_tokens))
    planned = planned_run_count(specs, quick, arms, full, replicates)
    caps, projected, maxima = planned_token_budget(
        specs, quick, arms, full, replicates, token_cap
    )
    refuse_if_budget_short(projected, token_budget.total)
    stopped = False
    promotes = []
    inconclusive = False
    print("run-id: %s" % run)
    print("runs per arm: %s" % replicates_for(specs[0], quick, full, replicates))
    print("planned runs: %s" % planned)
    print("planned token budget: %s" % projected)
    print_historical_token_maxima(specs, caps, maxima)
    for spec in specs:
        started = time.monotonic()
        k = replicates_for(spec, quick, full, replicates)
        skill_dir = out_root / spec.skill_name
        transcript_dir = skill_dir / "transcripts"
        skill_dir.mkdir(parents=True, exist_ok=True)
        transcript_dir.mkdir(parents=True, exist_ok=True)
        compare = load_compare()
        compare.write_run_meta(
            skill_dir,
            {
                "skill_name": spec.skill_name,
                "mode": "with-without",
                "partial": partial,
                "stopped": False,
                "cases": [case.id for case in spec.cases],
                "replicates": k,
                "arms": list(arms),
            },
        )
        grading_rows = []
        sibling_paths = []
        print("skill: %s" % spec.skill_name)
        spec_runner = runner
        pending_outputs = {}
        for case in spec.cases:
            if stopped:
                break
            for replicate in range(1, k + 1):
                if stopped:
                    break
                pair_outputs = {}
                for arm in arms:
                    if not budget.take():
                        stopped = True
                        print("stopped: max-runs %s" % max_runs)
                        break
                    root = None
                    home = None
                    try:
                        root, fixture, home = prepare_arm(spec, case, arm)
                        sibling_paths.extend([root, fixture, home])
                        before = snapshot_tree(fixture)
                        preview_port = tier2_sandbox.pick_preview_port()
                        prompt = attach_preview(
                            spec, invoked_prompt(spec, case, arm), preview_port
                        )
                        live_token_cap = caps[(spec.skill_name, case.id)]
                        result = invoke_runner(
                            runner_with_limits(spec_runner, spec, live_token_cap),
                            fixture,
                            home,
                            prompt,
                            timeout_s,
                            preview_port=preview_port,
                            token_cap=live_token_cap,
                            max_total_tokens=token_budget.total,
                            tokens_used=token_budget.used,
                        )
                        token_budget.add(result.tokens)
                        after = snapshot_tree(fixture)
                        transcript = result.stdout + result.stderr
                        others = [path for path in sibling_paths if path not in (root, fixture, home)]
                        audit = audit_run(
                            spec,
                            case,
                            arm,
                            fixture,
                            home,
                            prompt,
                            transcript,
                            others,
                            result.tool_calls,
                            token_samples=result.token_samples,
                        )
                        skill_unused = (
                            arm == "with_skill"
                            and case.kind == "positive"
                            and not audit.get("skill_used")
                        )
                        contaminated = bool(audit.get("contaminated"))
                        expectations = grade_assertions(
                            case,
                            result.text,
                            fixture,
                            before,
                            after,
                            result.tool_calls,
                            transcript,
                        )
                        completed = (
                            result.exit_code == 0
                            and not result.timed_out
                            and not result.capped
                            and not result.metering_error
                            and not result.turn_limited
                        )
                        passed = (
                            completed
                            and audit["passed"]
                            and not skill_unused
                            and not contaminated
                            and all(item["passed"] for item in expectations)
                        )
                        if (
                            result.exit_code != 0
                            or result.timed_out
                            or result.capped
                            or result.metering_error
                            or result.turn_limited
                            or not audit["passed"]
                            or skill_unused
                            or contaminated
                        ):
                            failed = True
                        transcript_name = "%s-r%s-%s.txt" % (case.id, replicate, arm)
                        write_text(
                            transcript_dir / transcript_name,
                            "exit: %s\ntimeout: %s\n\nstdout:\n%s\nstderr:\n%s\n"
                            % (
                                result.exit_code,
                                "true" if result.timed_out else "false",
                                result.stdout,
                                result.stderr,
                            ),
                        )
                        save_default_artifacts(
                            skill_dir,
                            case,
                            replicate,
                            arm,
                            fixture,
                            before,
                            after,
                            result,
                        )
                        row = {
                            "id": case.id,
                            "split": case.split,
                            "kind": case.kind,
                            "replicate": replicate,
                            "arm": arm,
                            "workdir_slug": case.workdir_slug,
                            "runner_exit": result.exit_code,
                            "timed_out": result.timed_out,
                            "capped": result.capped,
                            "metering_error": result.metering_error,
                            "turn_limited": result.turn_limited,
                            "tokens": result.tokens,
                            "passed": passed,
                            "completed": completed,
                            "invalid": skill_unused or contaminated,
                            "contaminated": contaminated,
                            "expectations": expectations,
                            "audit": audit,
                            "transcript": "transcripts/%s" % transcript_name,
                        }
                        if result.usage:
                            row["usage"] = result.usage
                        grading_rows.append(row)
                        pair_outputs[arm] = result.text
                        write_skill_results(
                            skill_dir,
                            spec,
                            k,
                            quick,
                            grading_rows,
                            [],
                            time.monotonic() - started,
                            stopped,
                            partial,
                        )
                        if contaminated:
                            label = "excluded"
                        elif not completed:
                            label = "not completed"
                        else:
                            label = "pass" if passed else "fail"
                        print("case %s r%s %s: %s" % (case.id, replicate, arm, label))
                        if result.timed_out:
                            print("  runner timed out after %s s" % timeout_s)
                        elif result.metering_error:
                            print("  runner metering error after %s tokens" % result.tokens)
                        elif result.capped:
                            print("  runner hit token cap at %s tokens" % result.tokens)
                        elif result.turn_limited:
                            print("  runner hit turn limit")
                        elif result.exit_code != 0:
                            print("  runner_exit %s" % result.exit_code)
                        if not passed:
                            for item in expectations:
                                if not item["passed"]:
                                    print("  %s" % item["evidence"])
                            for reason in audit["reasons"]:
                                print("  %s" % reason)
                    finally:
                        if root:
                            shutil.rmtree(root, ignore_errors=True)
                        if home:
                            shutil.rmtree(home, ignore_errors=True)
                if pair_outputs:
                    pending_outputs[(case.id, replicate)] = pair_outputs
        judge_rows = []
        if judge_cmd and set(arms) == set(ARMS):
            for case in spec.cases:
                for replicate in range(1, k + 1):
                    pair = pending_outputs.get((case.id, replicate))
                    if not pair:
                        continue
                    outcome = judge_pair(
                        judge_cmd,
                        pair.get("with_skill", ""),
                        pair.get("without_skill", ""),
                        spec.skill_name,
                    )
                    outcome["id"] = case.id
                    outcome["replicate"] = replicate
                    judge_rows.append(outcome)
                    for row in grading_rows:
                        if row["id"] == case.id and row["replicate"] == replicate:
                            row["judge"] = outcome
        duration = time.monotonic() - started
        compare.write_run_meta(
            skill_dir,
            {
                "skill_name": spec.skill_name,
                "mode": "with-without",
                "partial": partial,
                "stopped": stopped,
                "cases": [case.id for case in spec.cases],
                "replicates": k,
                "arms": list(arms),
            },
        )
        delta, splits, promote = write_skill_results(
            skill_dir,
            spec,
            k,
            quick,
            grading_rows,
            judge_rows,
            duration,
            stopped,
            partial,
        )
        print("results: %s" % skill_dir)
        if partial:
            print("partial: true")
        failed_runs = incomplete_runs(grading_rows)
        benchmark = json.loads((skill_dir / "benchmark.json").read_text(encoding="utf-8"))
        verdict = benchmark.get("verdict") or "INCONCLUSIVE"
        if failed_runs or verdict == "INCONCLUSIVE":
            inconclusive = True
            print("verdict: INCONCLUSIVE")
            if failed_runs:
                print("action: %s" % incomplete_action(grading_rows))
            elif benchmark.get("verdict_reasons"):
                print("action: %s" % "; ".join(benchmark["verdict_reasons"]))
        else:
            print("verdict: %s" % verdict)
        print(
            "delta: %s holdout_delta: %s promote_prune_passed: %s"
            % (
                format_delta_value(delta),
                format_delta_value(splits["holdout"]["delta"]),
                "true" if promote else "false",
            )
        )
        promotes.append(promote)
        if stopped:
            break
    print("results: %s" % out_root)
    if stopped:
        print("error: tier 2 evals stopped at max-runs", file=sys.stderr)
        return 2
    if inconclusive:
        print("error: tier 2 evals inconclusive", file=sys.stderr)
        return 1
    if partial:
        print("error: partial run cannot produce a passing promote verdict", file=sys.stderr)
        return 1
    if failed or not promotes or not all(promotes):
        print("error: tier 2 evals failed", file=sys.stderr)
        return 1
    print("ok: tier 2 evals passed")
    return 0


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="scripts/run-tier2.py")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--skill")
    group.add_argument("--all", action="store_true")
    group.add_argument("--validate", action="store_true")
    group.add_argument("--round")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--replicates", type=int)
    parser.add_argument("--runs-per-arm", type=int)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S)
    parser.add_argument("--max-runs", type=int)
    parser.add_argument("--token-cap", type=int)
    parser.add_argument("--max-total-tokens", type=int)
    parser.add_argument("--total-budget", type=int)
    parser.add_argument("--judge-cmd")
    parser.add_argument("--runner-cmd")
    parser.add_argument("--evals-dir", default=str(ROOT / "evals"))
    parser.add_argument("--baseline-ref")
    parser.add_argument("--case", action="append", default=[])
    parser.add_argument("--ablate")
    parser.add_argument("--change")
    parser.add_argument("--regrade")
    parser.add_argument("--arm", choices=ARMS)
    args = parser.parse_args(argv)
    if args.quick and args.full:
        fail("error: --quick and --full cannot be combined")
    if args.runs_per_arm is not None and args.replicates is None:
        args.replicates = args.runs_per_arm
    if (
        args.runs_per_arm is not None
        and args.replicates is not None
        and args.runs_per_arm != args.replicates
    ):
        fail("error: --runs-per-arm and --replicates must match")
    if args.total_budget is not None and args.max_total_tokens is None:
        args.max_total_tokens = args.total_budget
    if (
        args.total_budget is not None
        and args.max_total_tokens is not None
        and args.total_budget != args.max_total_tokens
    ):
        fail("error: --total-budget and --max-total-tokens must match")
    if args.replicates is not None and args.replicates < 1:
        fail("error: --replicates must be at least 1")
    if args.replicates is not None and (args.quick or args.full):
        fail("error: --replicates cannot be combined with --quick or --full")
    if args.timeout < 1:
        fail("error: --timeout must be at least 1")
    if args.max_runs is not None and args.max_runs < 1:
        fail("error: --max-runs must be at least 1")
    if args.token_cap is not None and args.token_cap < 1:
        fail("error: --token-cap must be at least 1")
    if args.max_total_tokens is not None and args.max_total_tokens < 1:
        fail("error: --max-total-tokens must be at least 1")
    if args.total_budget is not None and args.total_budget < 1:
        fail("error: --total-budget must be at least 1")
    if args.validate:
        if args.dry_run or args.skill or args.all or args.round:
            fail("error: --validate does not take --skill, --all, --round, or --dry-run")
        return args
    if args.regrade:
        return args
    if not args.skill and not args.all and not args.round:
        fail("error: tier 2 requires --skill <name>, --all, or --round <name>")
    return args


def load_compare():
    scripts = Path(__file__).resolve().parent
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import tier2_compare

    return tier2_compare


def main(argv):
    args = parse_args(argv)
    allow_quick = True
    compare = load_compare()
    try:
        compare.validate_compare_args(args)
        if args.validate:
            load_all_specs(args.evals_dir, allow_quick=False)
            print("ok: tier 2 specs valid")
            return 0
        if args.regrade:
            return compare.run_regrade(sys.modules[__name__], args)
        round_plan = None
        if args.round:
            if args.skill or args.all:
                raise SpecError("--round cannot be combined with --skill or --all")
            round_plan = compare.load_round(args.evals_dir, args.round)
            specs = []
            partial = False
            for item in round_plan.get("skills") or ():
                spec = load_skill_spec(args.evals_dir, item["skill"], allow_quick)
                case_ids = list(item.get("cases") or ())
                if args.case:
                    case_ids = list(args.case)
                spec, item_partial = compare.select_cases(
                    spec, case_ids, round_cases=item.get("cases") or ()
                )
                specs.append(spec)
                partial = partial or item_partial
            if args.replicates is None and not args.quick and not args.full:
                args.replicates = int(
                    round_plan.get("runs_per_arm")
                    or round_plan.get("replicates")
                    or DEFAULT_REPLICATES
                )
        else:
            specs = (
                load_all_specs(args.evals_dir, allow_quick)
                if args.all
                else [load_skill_spec(args.evals_dir, args.skill, allow_quick)]
            )
            partial = False
            if args.case:
                if len(specs) != 1:
                    raise SpecError("--case requires --skill")
                specs[0], partial = compare.select_cases(specs[0], args.case)
        arms = ARMS
        if args.arm:
            arms = (args.arm,)
            partial = True
    except SpecError as exc:
        fail("error: %s" % exc)
    comparing = bool(args.baseline_ref or args.ablate)
    if comparing:
        spec = specs[0]
        plan = None
        try:
            plan = compare.build_plan(sys.modules[__name__], spec, args)
            if args.dry_run:
                return compare.run_compare_dry(
                    sys.modules[__name__],
                    spec,
                    plan,
                    args.runner_cmd,
                    args.quick,
                    args.full,
                    args.replicates,
                    args.token_cap,
                    args.max_total_tokens,
                )
            return compare.run_compare_live(
                sys.modules[__name__], spec, plan, args, partial
            )
        except SpecError as exc:
            fail("error: %s" % exc)
        finally:
            if plan is not None:
                compare.cleanup_plan(plan)
    try:
        if args.dry_run:
            return run_dry(
                specs,
                args.runner_cmd,
                args.quick,
                arms,
                args.full,
                args.replicates,
                args.token_cap,
                args.max_total_tokens,
            )
        return run_live(
            specs,
            args.runner_cmd,
            args.judge_cmd,
            args.quick,
            args.timeout,
            args.max_runs,
            partial,
            arms,
            args.token_cap,
            args.max_total_tokens,
            args.full,
            args.replicates,
        )
    except SpecError as exc:
        fail("error: %s" % exc)


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except BrokenPipeError:
        raise SystemExit(1)
