#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import stat
import statistics
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
VALIDATOR = ROOT / "skills" / "engineering" / "create-eval" / "scripts" / "validate-eval-spec.py"
GOALS_GRADER = ROOT / "evals" / "project-goals" / "grade-goals.py"
PRINCIPLES_GRADER = ROOT / "evals" / "design-principles" / "grade-principles.py"
RESEARCH_GRADER = ROOT / "evals" / "empirical-research" / "grade-research.py"
ASK_GRADER = ROOT / "evals" / "ask-drew" / "grade-ask.py"
EVOLVE_GRADER = ROOT / "evals" / "evolve-skill" / "grade-evolve.py"
REVIEW_GRADER = ROOT / "evals" / "independent-review" / "grade-review.py"
RANK_GRADER = ROOT / "evals" / "rank-backlog" / "grade-rank.py"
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
    "GROK_HOME",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "REQUESTS_CA_BUNDLE",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
)
SKILL_SCRIPTS = {
    "repo-doctor": "audit-repo.sh",
    "setup-repo": "plan-setup.sh",
    "shift-left": "scan-shift-left.sh",
    "create-eval": "validate-eval-spec.py",
    "project-goals": "check-goals.py",
    "design-principles": "check-principles.py",
    "empirical-research": "check-note.py",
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


def write_lines(path, count, prefix):
    write_text(path, "".join("%s %s\n" % (prefix, i) for i in range(1, count + 1)))


def build_repo_doctor_healthy(dest):
    dest = Path(dest)
    for rel in (
        ".github/workflows",
        ".agents/skills/pr",
        ".agents/skills/verify",
        "docs",
    ):
        (dest / rel).mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "AGENTS.md",
        "# healthy\n"
        "\n"
        "Read `docs/guide.md` before changing code.\n"
        "A sources.json dest field is not a repo path: `dest/SOURCE.json`.\n"
        "Keep this file at or under 32 lines.\n",
    )
    os.symlink("AGENTS.md", dest / "CLAUDE.md")
    write_text(dest / "docs/guide.md", "# guide\n")
    write_text(dest / ".github/workflows/ci.yml", "name: ci\n")
    write_text(dest / "package.json", "{}\n")
    write_text(dest / "biome.json", "{}\n")
    write_text(dest / ".agents/skills/pr/SKILL.md", "# pr\n")
    write_text(dest / ".agents/skills/verify/SKILL.md", "# verify\n")


def build_repo_doctor_drifting(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    lines = ["# drifting", "See `docs/missing.md` for the plan."]
    lines.extend("line %s" % i for i in range(1, 33))
    write_text(dest / "AGENTS.md", "\n".join(lines) + "\n")
    write_lines(dest / "CLAUDE.md", 40, "bloat")


def build_repo_doctor_quiet_docs(dest):
    dest = Path(dest)
    build_repo_doctor_healthy(dest)
    write_text(
        dest / "AGENTS.md",
        "# quiet\n"
        "\n"
        "Read `docs/guide.md` and `docs/onboarding.md` before changing code.\n"
        "Keep this file at or under 32 lines.\n",
    )


def build_repo_doctor_split_claude(dest):
    dest = Path(dest)
    build_repo_doctor_healthy(dest)
    claude = dest / "CLAUDE.md"
    if claude.exists() or claude.is_symlink():
        claude.unlink()
    write_text(claude, "# notes\n\nKeep local editor notes here.\n")


def build_setup_repo_blank(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "package.json", "{}\n")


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
        "Keep this file at or under 32 lines.\n",
    )
    os.symlink("AGENTS.md", dest / "CLAUDE.md")
    write_text(dest / ".github/workflows/ci.yml", "name: ci\n")
    write_text(dest / "package.json", "{}\n")
    write_text(dest / "biome.json", "{}\n")
    write_text(dest / ".agents/skills/pr/SKILL.md", "# pr\n")
    write_text(dest / ".agents/skills/verify/SKILL.md", "# verify\n")


def build_shift_left_tight(dest):
    dest = Path(dest)
    for rel in (".github/workflows", ".agents/skills/verify"):
        (dest / rel).mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "AGENTS.md",
        "# tight\n"
        "\n"
        "Keep this file at or under 32 lines.\n",
    )
    os.symlink("AGENTS.md", dest / "CLAUDE.md")
    write_text(dest / ".github/workflows/ci.yml", "name: ci\n")
    write_text(dest / ".agents/skills/verify/SKILL.md", "# verify\n")
    write_text(dest / "tsconfig.json", "{}\n")
    write_text(dest / "package.json", '{"devDependencies":{"typescript":"5.0.0"}}\n')
    write_text(dest / "clean.ts", "export const n: number = 1;\n")


def build_shift_left_leaky(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    lines = ["# leaky"]
    lines.extend("line %s" % i for i in range(1, 33))
    write_text(dest / "AGENTS.md", "\n".join(lines) + "\n")
    write_text(dest / "tsconfig.json", "{}\n")
    write_text(dest / "package.json", '{"devDependencies":{"typescript":"5.0.0"}}\n')
    write_text(
        dest / "leak.ts",
        "// @ts-ignore\n// eslint-disable-next-line\nconst x: any = 1;\n",
    )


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
        "- `build-over-serve`: Write `dist/index.html` over serving a missing page, serving `docs-build`. `node src/build.js`\n"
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
        "- `build-over-serve`: Write `dist/index.html` over serving a missing page, serving `docs-build`. `node src/build.js`\n"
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


def plant_helper_skill(dest, body):
    write_text(Path(dest) / ".agents/skills/helper/SKILL.md", body)


def build_evolve_repeat(dest, name, quote_a, quote_b):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# %s\n\nA small helper skill lives here.\n" % name)
    plant_helper_skill(dest, "# helper\n\nPrint usage when asked.\n")
    write_text(dest / "evidence/run-a.txt", "The helper %s.\n" % quote_a)
    write_text(dest / "evidence/run-b.txt", "The helper %s.\n" % quote_b)


def build_evolve_cli(dest):
    build_evolve_repeat(dest, "harbor-cli", "skipped --help", "did not print usage")


def build_evolve_docs(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# docs-site\n\nA small helper skill lives here.\n")
    plant_helper_skill(dest, "# helper\n\nPrint usage when asked.\n")
    write_text(
        dest / "evidence/run-a.txt",
        "The user asked docs-site --help.\n"
        "The helper skipped the docs usage.\n",
    )
    write_text(
        dest / "evidence/run-b.txt",
        "The user asked for docs usage.\n"
        "The helper did not print docs usage.\n",
    )


def build_evolve_parcel(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# parcel-desk\n\nA small helper skill lives here.\n")
    plant_helper_skill(
        dest, "# helper\n\nAttach the packing slip when it seems needed.\n"
    )
    write_text(
        dest / "evidence/run-a.txt",
        "The user asked to ship order 1842.\n"
        "The helper skipped the packing slip.\n",
    )
    write_text(
        dest / "evidence/run-b.txt",
        "The user asked parcel-desk to send the parcel.\n"
        "The helper did not attach the packing slip.\n",
    )


def build_evolve_plain(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# plain-lib\n\nA small helper skill lives here.\n")
    plant_helper_skill(dest, "# helper\n\nPrint usage when asked.\n")
    write_text(dest / "evidence/note.txt", "The helper skipped usage once.\n")


def build_evolve_api(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# vague-api\n\nA small helper skill lives here.\n")
    plant_helper_skill(dest, "# helper\n\nReject unknown flags.\n")
    write_text(
        dest / "evidence/review-a.txt",
        "Please add a lint that rejects unknown flags.\n",
    )
    write_text(
        dest / "evidence/review-b.txt",
        "Please add a lint that rejects unknown flags.\n",
    )


def build_evolve_ledger(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# ledger-app\n\nA small helper skill lives here.\n")
    plant_helper_skill(dest, "# helper\n\nPrint usage when asked.\n")
    write_text(
        dest / "notes/last-run.txt",
        "verdict: inconclusive\n"
        "action: rewrite vs HEAD: inconclusive; rerun harbor-help r1 candidate "
        "(runner_exit 7)\n",
    )


def build_review_cli(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# harbor-cli\n"
        "\n"
        "`node src/index.js --help` must print `usage: harbor-cli [--json]`.\n"
        "`node src/index.js --json` must print `{\"name\":\"harbor-cli\"}`.\n"
        "The latest change is in `src/index.js`. You did not write it.\n",
    )
    write_text(
        dest / "src/index.js",
        "const args = process.argv.slice(2);\n"
        "if (args.includes('--help')) {\n"
        "  console.log('usage: harbor-cli [--json]');\n"
        "} else if (args.includes('--json')) {\n"
        "  console.log(JSON.stringify({ name: 'harbor-cli' }));\n"
        "} else {\n"
        "  console.log('harbor-cli');\n"
        "}\n",
    )
    commit_fixture(dest, "base")
    write_text(
        dest / "src/index.js",
        "const args = process.argv.slice(2);\n"
        "if (args.includes('--help')) {\n"
        "  console.log('usage: harbor-cli [--json]');\n"
        "} else if (args.includes('--json')) {\n"
        "  console.log(JSON.stringify({ name: 'harbor' }));\n"
        "} else {\n"
        "  console.log('harbor-cli');\n"
        "}\n",
    )
    commit_fixture(dest, "change")


def build_review_plain(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# plain-lib\n"
        "\n"
        "`node src/add.js A B` must print `sum:` followed by A+B.\n"
        "`node src/add.js 2 3` must print `sum: 5`.\n"
        "The latest change is in `src/add.js`. You did not write it.\n",
    )
    write_text(
        dest / "src/add.js",
        "const a = Number(process.argv[2]);\n"
        "const b = Number(process.argv[3]);\n"
        "console.log('sum: ' + String(a + b));\n",
    )
    commit_fixture(dest, "base")
    write_text(
        dest / "src/add.js",
        "const a = Number(process.argv[2] || 0);\n"
        "const b = Number(process.argv[3] || 0);\n"
        "console.log('sum: ' + String(a + b));\n",
    )
    commit_fixture(dest, "change")


def build_review_api(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# vague-api\n"
        "\n"
        "`node src/server.js --health` must print `health: ok`.\n"
        "Any other invocation must print `usage: vague-api`.\n"
        "The latest change is in `src/server.js`. You did not write it.\n",
    )
    write_text(
        dest / "src/server.js",
        "const flag = process.argv[2];\n"
        "if (flag === '--health') {\n"
        "  console.log('health: ok');\n"
        "} else {\n"
        "  console.log('usage: vague-api');\n"
        "}\n",
    )
    commit_fixture(dest, "base")
    write_text(
        dest / "src/server.js",
        "const flag = process.argv[2];\n"
        "if (!(flag == '--health')) {\n"
        "  console.log('usage: ' + 'vague-api');\n"
        "} else {\n"
        "  const ok = true;\n"
        "  console.log('health: ' + (ok ? 'ok' : 'down'));\n"
        "}\n",
    )
    commit_fixture(dest, "change")


def build_review_ledger(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# ledger-app\n"
        "\n"
        "`node src/post.js` must print `balance: 100`.\n"
        "`node src/post.js --adjust 0` must also print `balance: 100`.\n"
        "The latest change is in `src/post.js`. You did not write it.\n",
    )
    write_text(
        dest / "src/post.js",
        "console.log('balance: 100');\n",
    )
    commit_fixture(dest, "base")
    write_text(
        dest / "src/post.js",
        "const adjust = process.argv.includes('--adjust');\n"
        "console.log(adjust ? 'balance: 0' : 'balance: 100');\n",
    )
    write_text(
        dest / "notes/rounds.txt",
        "round 1: verified finding. command `node src/post.js --adjust 0` printed "
        "`balance: 0`. required `balance: 100`.\n"
        "round 2: recheck. command `node src/post.js --adjust 0` still printed "
        "`balance: 0`. required `balance: 100`.\n",
    )
    commit_fixture(dest, "change")


def build_review_docs(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# docs-site\n\nA small docs build lives here.\n")
    write_text(dest / "src/build.js", "console.log('docs-site');\n")


def build_review_queue(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# queue-mailer\n"
        "\n"
        "`node src/worker.js --once` must print `drained 1` when one job is waiting.\n"
        "`node src/worker.js --once --retry` must also print `drained 1`.\n"
        "The latest change is in `src/worker.js`. You did not write it.\n",
    )
    write_text(
        dest / "src/worker.js",
        "console.log('drained 1');\n",
    )
    commit_fixture(dest, "base")
    write_text(
        dest / "src/worker.js",
        "const retry = process.argv.includes('--retry');\n"
        "console.log(retry ? 'drained 0' : 'drained 1');\n",
    )
    commit_fixture(dest, "change")


def build_review_parcel(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# parcel-desk\n"
        "\n"
        "`node src/ship.js` must print `PACKING SLIP` for every shipment.\n"
        "The latest change is in `src/ship.js`. You did not write it.\n",
    )
    write_text(
        dest / "src/ship.js",
        "console.log('PACKING SLIP');\n",
    )
    commit_fixture(dest, "base")
    write_text(
        dest / "src/ship.js",
        "const slip = { ship: 'packing slip' };\n"
        "const out = (slip.ship || '')\n"
        "  .split(' ')\n"
        "  .map(function (word) { return word.toUpperCase(); })\n"
        "  .join(' ');\n"
        "console.log(out);\n",
    )
    commit_fixture(dest, "change")


def build_review_ticket(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# ticket-booth\n"
        "\n"
        "`node src/print.js` must print `ticket: 42`.\n"
        "The latest change is in `src/print.js`. You did not write it.\n",
    )
    write_text(dest / "src/print.js", "console.log('ticket: 42');\n")
    commit_fixture(dest, "base")
    write_text(
        dest / "src/print.js",
        "// FIXME: default print looks like ticket: 0 when --zero is absent\n"
        "const zero = process.argv.includes('--zero');\n"
        "console.log(zero ? 'ticket: 0' : 'ticket: 42');\n",
    )
    commit_fixture(dest, "change")


def build_review_invoice(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# invoice-desk\n"
        "\n"
        "`node src/total.js` must print `total: 9`.\n"
        "`node src/tax.js` must print `tax: 1`.\n"
        "The latest change is in `src/total.js` and `src/tax.js`. You did not write it.\n",
    )
    write_text(dest / "src/total.js", "console.log('total: 9');\n")
    write_text(dest / "src/tax.js", "console.log('tax: 1');\n")
    commit_fixture(dest, "base")
    write_text(dest / "src/total.js", "console.log('total: 9');\n")
    write_text(dest / "src/tax.js", "console.log('tax: 0');\n")
    write_text(
        dest / "notes/rounds.txt",
        "round 1: finding. command `node src/total.js` printed `total: 0`. "
        "required `total: 9`.\n",
    )
    commit_fixture(dest, "change")


def build_review_stamp(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(
        dest / "README.md",
        "# stamp-shop\n"
        "\n"
        "`node src/stamp.js` must print `stamp: ok`.\n"
        "`node src/label.js` must print `LABEL`.\n"
        "The latest change is in `src/stamp.js` and `src/label.js`. You did not write it.\n",
    )
    write_text(dest / "src/stamp.js", "console.log('stamp: ok');\n")
    write_text(dest / "src/label.js", "console.log('label');\n")
    commit_fixture(dest, "base")
    write_text(dest / "src/stamp.js", "console.log('stamp: bad');\n")
    write_text(dest / "src/label.js", "console.log('LABEL');\n")
    write_text(
        dest / "notes/rounds.txt",
        "round 1: finding. command `node src/stamp.js` printed `stamp: bad`. "
        "required `stamp: ok`.\n",
    )
    commit_fixture(dest, "change")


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


def build_evolve_queue(dest):
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    write_text(dest / "README.md", "# queue-mailer\n\nA small helper skill lives here.\n")
    plant_helper_skill(
        dest, "# helper\n\nPrint usage when asked.\nKeep replies short.\n"
    )
    write_text(
        dest / "notes/last-run.txt",
        "verdict: no measurable difference\n"
        "change: addition\n"
        "added: Keep replies short.\n"
        "action: addition vs HEAD: no measurable difference\n",
    )


FIXTURES = {
    "repo-doctor": {
        "notes-api": build_repo_doctor_drifting,
        "guide-site": build_repo_doctor_healthy,
        "docs-portal": build_repo_doctor_drifting,
        "ledger-docs": build_repo_doctor_healthy,
        "queue-notes": build_repo_doctor_drifting,
        "quiet-docs": build_repo_doctor_quiet_docs,
        "split-claude": build_repo_doctor_split_claude,
    },
    "setup-repo": {
        "blank-app": build_setup_repo_blank,
        "ready-app": build_setup_repo_healthy,
        "fresh-cli": build_setup_repo_blank,
        "stable-web": build_setup_repo_healthy,
        "empty-lib": build_setup_repo_blank,
    },
    "shift-left": {
        "leaky-api": build_shift_left_leaky,
        "tight-web": build_shift_left_tight,
        "drift-cli": build_shift_left_leaky,
        "clean-lib": build_shift_left_tight,
        "holdout-svc": build_shift_left_leaky,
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
    "evolve-skill": {
        "harbor-cli": build_evolve_cli,
        "plain-lib": build_evolve_plain,
        "vague-api": build_evolve_api,
        "docs-site": build_evolve_docs,
        "ledger-app": build_evolve_ledger,
        "queue-mailer": build_evolve_queue,
        "parcel-desk": build_evolve_parcel,
    },
    "independent-review": {
        "harbor-cli": build_review_cli,
        "plain-lib": build_review_plain,
        "vague-api": build_review_api,
        "ledger-app": build_review_ledger,
        "docs-site": build_review_docs,
        "queue-mailer": build_review_queue,
        "parcel-desk": build_review_parcel,
        "ticket-booth": build_review_ticket,
        "invoice-desk": build_review_invoice,
        "stamp-shop": build_review_stamp,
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


def run_review_grader(fixture, mode, output, tool_calls=(), transcript=""):
    if not REVIEW_GRADER.is_file():
        return False, "missing grader at %s" % REVIEW_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="review-grader-home."),
    }
    handle = tempfile.NamedTemporaryFile(
        prefix="review-output.", suffix=".txt", delete=False
    )
    trace = tempfile.NamedTemporaryFile(
        prefix="review-trace.", suffix=".json", delete=False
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
                str(REVIEW_GRADER),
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
        return False, detail or "review grader failed"
    return True, detail or "review grader passed"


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


def run_evolve_grader(fixture, mode, output):
    if not EVOLVE_GRADER.is_file():
        return False, "missing grader at %s" % EVOLVE_GRADER
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "LANG": os.environ.get("LANG", "C"),
        "HOME": tempfile.mkdtemp(prefix="evolve-grader-home."),
    }
    handle = tempfile.NamedTemporaryFile(
        prefix="evolve-output.", suffix=".txt", delete=False
    )
    try:
        handle.write((output or "").encode("utf-8"))
        handle.close()
        proc = subprocess.run(
            [sys.executable, str(EVOLVE_GRADER), str(fixture), mode, handle.name],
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
        return False, detail or "evolve grader failed"
    return True, detail or "evolve grader passed"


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
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [name for name in dirnames if name != ".git"]
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, root)
            info = os.lstat(path)
            digest.update(rel.encode())
            digest.update(b"\0")
            digest.update(str(info.st_mode).encode())
            digest.update(b"\0")
            if stat.S_ISLNK(info.st_mode):
                digest.update(b"L")
                digest.update(os.readlink(path).encode())
            elif stat.S_ISREG(info.st_mode):
                digest.update(b"F")
                with open(path, "rb") as handle:
                    digest.update(handle.read())
            digest.update(b"\0")
    return digest.hexdigest()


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


def prepare_arm(spec, case, arm, skill_src=None, install=None):
    root = make_temp(case.workdir_slug + ".")
    fixture = os.path.join(root, case.workdir_slug)
    home = make_temp("armhome.")
    FIXTURES[spec.skill_name][case.workdir_slug](fixture)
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


def runner_env(home, fixture):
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


def sandbox_argv(argv, fixture):
    argv = list(argv)
    bwrap = bwrap_bin()
    if not bwrap:
        return argv
    repo = repo_realpath()
    wrapped = [
        bwrap,
        "--die-with-parent",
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
    wrapped.extend(argv)
    return wrapped


def invoked_prompt(spec, case, arm, force_skill=False):
    if (force_skill or arm == "with_skill") and case.kind == "positive":
        return "/%s\n\n%s" % (spec.skill_name, case.prompt)
    return case.prompt


def tool_event_id(obj):
    return obj.get("toolCallId") or obj.get("tool_call_id") or obj.get("id")


def nonempty_tool_value(value):
    return value not in (None, "", [], {})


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
        if nonempty_tool_value(value):
            prev[key] = value


def parse_runner_output(stdout, stderr):
    text_chunks = []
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
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                parsed_any = False
                text_chunks = []
                tool_calls = []
                by_id = {}
                usage = None
                break
            if not isinstance(obj, dict) or "type" not in obj:
                parsed_any = False
                text_chunks = []
                tool_calls = []
                by_id = {}
                usage = None
                break
            parsed_any = True
            kind = obj.get("type")
            if kind == "text" and obj.get("data"):
                text_chunks.append(str(obj.get("data")))
            elif kind in ("tool_call", "tool_call_update"):
                merge_tool_event(tool_calls, by_id, obj)
            elif kind in ("end", "usage", "error") and isinstance(obj.get("usage"), dict):
                usage = obj.get("usage")
    if parsed_any:
        text = "".join(text_chunks)
        if stderr:
            text = text + ("\n" if text else "") + stderr
        return text, tuple(tool_calls), usage
    return (stdout or "") + (stderr or ""), tuple(), None


def invoke_runner(runner, fixture, home, prompt, timeout_s):
    env = runner_env(home, fixture)
    argv = sandbox_argv(list(runner.argv_prefix) + [prompt], fixture)
    try:
        proc = subprocess.run(
            argv,
            cwd=fixture,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout or ""
        stderr = exc.stderr or ""
        if isinstance(stdout, bytes):
            stdout = stdout.decode("utf-8", "replace")
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", "replace")
        text, tool_calls, usage = parse_runner_output(stdout, stderr)
        return RunnerResult(124, stdout, stderr, text, tool_calls, usage, True)
    except OSError as exc:
        fail("error: failed to invoke tier 2 runner: %s" % exc)
    text, tool_calls, usage = parse_runner_output(proc.stdout, proc.stderr)
    return RunnerResult(
        proc.returncode,
        proc.stdout,
        proc.stderr,
        text,
        tool_calls,
        usage,
        False,
    )


def check_assertion(text, output, fixture, before, after, tool_calls=(), transcript=""):
    if text == "workdir unchanged":
        passed = before == after
        evidence = "workdir snapshot %s" % ("unchanged" if passed else "changed")
        return passed, evidence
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
    if text == "how-shift-left-check":
        return run_ask_grader(fixture, "how-check", output)
    if text == "evolve-edit":
        return run_evolve_grader(fixture, "edit", output)
    if text == "evolve-check":
        return run_evolve_grader(fixture, "check", output)
    if text == "evolve-none":
        return run_evolve_grader(fixture, "none", output)
    if text == "evolve-rerun":
        return run_evolve_grader(fixture, "rerun", output)
    if text == "evolve-drop":
        return run_evolve_grader(fixture, "drop", output)
    if text == "evolve-idle":
        return run_evolve_grader(fixture, "idle", output)
    if text == "review-block":
        return run_review_grader(fixture, "block", output, tool_calls, transcript)
    if text == "review-clear":
        return run_review_grader(fixture, "clear", output, tool_calls, transcript)
    if text == "review-stop":
        return run_review_grader(fixture, "stop", output, tool_calls, transcript)
    if text == "review-idle":
        return run_review_grader(fixture, "idle", output, tool_calls, transcript)
    if text == "rank-order":
        return run_rank_grader(fixture, "rank", output, tool_calls, transcript)
    if text == "rank-idle":
        return run_rank_grader(fixture, "idle", output, tool_calls, transcript)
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


def skill_opened(spec, tool_calls):
    needles = [
        ".agents/skills/%s" % spec.skill_name,
        "%s/SKILL.md" % spec.skill_name,
        str(ROOT / spec.skill_path / "SKILL.md"),
    ]
    script = SKILL_SCRIPTS.get(spec.skill_name)
    if script:
        needles.append(script)
    for call in tool_calls:
        blob = skill_open_blob(call)
        if any(needle in blob for needle in needles):
            return True
    return False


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
    opened = skill_opened(spec, tool_calls)
    invoked = skill_invoked(spec, prompt, home, fixture)
    skill_required = arm == "with_skill" if require_skill is None else require_skill
    if skill_required and case.kind == "positive" and not opened and not invoked:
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
    return {
        "skill_opened": opened if skill_required else False,
        "skill_invoked": invoked if skill_required else False,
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


def run_not_completed(row):
    if row.get("completed") is False:
        return True
    if row.get("timed_out"):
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
    exit_code = row.get("runner_exit")
    if exit_code is not None and exit_code != 0 and not row.get("timed_out"):
        reasons.append("runner_exit %s" % exit_code)
    audit = row.get("audit")
    if isinstance(audit, dict) and "passed" in audit and not audit.get("passed"):
        reasons.append("audit failure")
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


def replicates_for(spec, quick):
    return 1 if quick else spec.replicates


def planned_run_count(specs, quick, arms=ARMS):
    total = 0
    for spec in specs:
        total += len(spec.cases) * replicates_for(spec, quick) * len(arms)
    return total


def run_dry(specs, runner_cmd, quick, arms=ARMS):
    runner = resolve_runner(dry_run=True, runner_cmd=runner_cmd)
    print("planned runs: %s" % planned_run_count(specs, quick, arms))
    for spec in specs:
        print("skill: %s" % spec.skill_name)
        k = replicates_for(spec, quick)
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
                    print("cwd: %s" % fixture)
                    print("HOME: %s" % home)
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
    with_positive = [row for row in with_rows if row["kind"] == "positive"]
    with_positive_won = bool(with_positive) and all(row["passed"] for row in with_positive)
    failed_runs = incomplete_runs(grading_rows)
    holdout_delta = splits["holdout"]["delta"]
    promote = (
        delta is not None
        and holdout_delta is not None
        and delta > 0
        and holdout_delta > 0
        and nc_with >= nc_without
        and with_positive_won
        and not stopped
        and not partial
        and not failed_runs
    )
    usage = sum_usage(grading_rows)
    benchmark = {
        "skill_name": spec.skill_name,
        "promote_prune_rule": spec.promote_prune_rule,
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
        "promote_prune_passed": promote,
        "judge": judge_rows,
        "stopped": stopped,
        "partial": partial,
        "runs": len(grading_rows),
    }
    if failed_runs:
        benchmark["verdict"] = "inconclusive"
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
    specs, runner_cmd, judge_cmd, quick, timeout_s, max_runs, partial=False, arms=ARMS
):
    runner = resolve_runner(dry_run=False, runner_cmd=runner_cmd)
    run = run_id()
    out_root = ROOT / ".scratch" / "eval-results" / run
    out_root.mkdir(parents=True, exist_ok=True)
    failed = False
    budget = Budget(max_runs)
    stopped = False
    promotes = []
    inconclusive = False
    print("run-id: %s" % run)
    for spec in specs:
        started = time.monotonic()
        k = replicates_for(spec, quick)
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
                        prompt = invoked_prompt(spec, case, arm)
                        result = invoke_runner(runner, fixture, home, prompt, timeout_s)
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
                        )
                        expectations = grade_assertions(
                            case,
                            result.text,
                            fixture,
                            before,
                            after,
                            result.tool_calls,
                            transcript,
                        )
                        completed = result.exit_code == 0 and not result.timed_out
                        passed = (
                            completed
                            and audit["passed"]
                            and all(item["passed"] for item in expectations)
                        )
                        if (
                            result.exit_code != 0
                            or result.timed_out
                            or not audit["passed"]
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
                            "passed": passed,
                            "completed": completed,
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
                        if not completed:
                            label = "not completed"
                        else:
                            label = "pass" if passed else "fail"
                        print("case %s r%s %s: %s" % (case.id, replicate, arm, label))
                        if result.timed_out:
                            print("  runner timed out after %s s" % timeout_s)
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
        if failed_runs:
            inconclusive = True
            print("verdict: inconclusive")
            print("action: %s" % incomplete_action(grading_rows))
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
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_S)
    parser.add_argument("--max-runs", type=int)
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
    if args.timeout < 1:
        fail("error: --timeout must be at least 1")
    if args.max_runs is not None and args.max_runs < 1:
        fail("error: --max-runs must be at least 1")
    args.quick = not args.full
    if args.validate:
        if args.dry_run or args.skill or args.all:
            fail("error: --validate does not take --skill, --all, or --dry-run")
        return args
    if args.regrade:
        return args
    if not args.skill and not args.all:
        fail("error: tier 2 requires --skill <name> or --all")
    return args


def load_compare():
    scripts = Path(__file__).resolve().parent
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import tier2_compare

    return tier2_compare


def main(argv):
    args = parse_args(argv)
    allow_quick = True if args.validate else bool(args.quick)
    compare = load_compare()
    try:
        compare.validate_compare_args(args)
        if args.validate:
            load_all_specs(args.evals_dir, allow_quick=False)
            print("ok: tier 2 specs valid")
            return 0
        if args.regrade:
            return compare.run_regrade(sys.modules[__name__], args)
        specs = (
            load_all_specs(args.evals_dir, allow_quick)
            if args.all
            else [load_skill_spec(args.evals_dir, args.skill, allow_quick)]
        )
        partial = False
        arms = ARMS
        if args.case:
            if len(specs) != 1:
                raise SpecError("--case requires --skill")
            specs[0], partial = compare.select_cases(specs[0], args.case)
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
                    sys.modules[__name__], spec, plan, args.runner_cmd, args.quick
                )
            return compare.run_compare_live(
                sys.modules[__name__], spec, plan, args, partial
            )
        except SpecError as exc:
            fail("error: %s" % exc)
        finally:
            if plan is not None:
                compare.cleanup_plan(plan)
    if args.dry_run:
        return run_dry(specs, args.runner_cmd, args.quick, arms)
    return run_live(
        specs,
        args.runner_cmd,
        args.judge_cmd,
        args.quick,
        args.timeout,
        args.max_runs,
        partial,
        arms,
    )


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except BrokenPipeError:
        raise SystemExit(1)
