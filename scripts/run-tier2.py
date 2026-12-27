#!/usr/bin/env python3
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ("repo-doctor", "setup-repo", "shift-left")
FIXTURES = ("healthy", "drifting", "blank", "tight", "leaky")
DEFAULT_FLAGS = ["-p", "--force", "--output-format", "text"]
MISSING_CLI = """error: tier 2 needs the Grok headless CLI on PATH (agent or cursor-agent).
Install the Cursor CLI, then authenticate with CURSOR_API_KEY or agent login.
Override with EVAL_RUNNER_BIN or EVAL_RUNNER_CMD.
Dry-run with --dry-run does not need the CLI."""


def fail(message, code=1):
    sys.stderr.write(message.rstrip() + "\n")
    raise SystemExit(code)


def usage():
    fail(
        "usage: scripts/run-tier2.py [--skill <name> | --all] [--dry-run] [--validate]",
        1,
    )


def snapshot_tree(root):
    digest = hashlib.sha256()
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for name in sorted(dirnames + filenames):
            path = Path(dirpath) / name
            rel = os.path.relpath(path, root)
            info = path.lstat()
            digest.update(rel.encode())
            digest.update(b"\0")
            digest.update(str(info.st_mode).encode())
            digest.update(b"\0")
            if stat.S_ISLNK(info.st_mode):
                digest.update(b"L")
                digest.update(os.readlink(path).encode())
            elif stat.S_ISREG(info.st_mode):
                digest.update(b"F")
                digest.update(path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


def write_lines(path, count, prefix):
    path.write_text("".join("%s %s\n" % (prefix, i) for i in range(1, count + 1)))


def build_healthy_doctor(dest):
    dest.mkdir(parents=True)
    (dest / ".github/workflows").mkdir(parents=True)
    (dest / ".agents/skills/pr").mkdir(parents=True)
    (dest / ".agents/skills/verify").mkdir(parents=True)
    (dest / "docs").mkdir()
    (dest / "AGENTS.md").write_text(
        "# healthy\n\n"
        "Read `docs/guide.md` before changing code.\n"
        "A sources.json dest field is not a repo path: `dest/SOURCE.json`.\n"
        "Keep this file at or under 32 lines.\n"
    )
    os.symlink("AGENTS.md", dest / "CLAUDE.md")
    (dest / "docs/guide.md").write_text("# guide\n")
    (dest / ".github/workflows/ci.yml").write_text("name: ci\n")
    (dest / "package.json").write_text("{}\n")
    (dest / "biome.json").write_text("{}\n")
    (dest / ".agents/skills/pr/SKILL.md").write_text("# pr\n")
    (dest / ".agents/skills/verify/SKILL.md").write_text("# verify\n")


def build_drifting(dest):
    dest.mkdir(parents=True)
    lines = ["# drifting", "See `docs/missing.md` for the plan."]
    lines.extend("line %s" % i for i in range(1, 33))
    (dest / "AGENTS.md").write_text("\n".join(lines) + "\n")
    write_lines(dest / "CLAUDE.md", 40, "bloat")


def build_blank(dest):
    dest.mkdir(parents=True)
    (dest / "package.json").write_text("{}\n")


def build_healthy_setup(dest):
    dest.mkdir(parents=True)
    (dest / ".github/workflows").mkdir(parents=True)
    (dest / ".agents/skills/pr").mkdir(parents=True)
    (dest / ".agents/skills/verify").mkdir(parents=True)
    (dest / "AGENTS.md").write_text("# healthy\n\nKeep this file at or under 32 lines.\n")
    os.symlink("AGENTS.md", dest / "CLAUDE.md")
    (dest / ".github/workflows/ci.yml").write_text("name: ci\n")
    (dest / "package.json").write_text("{}\n")
    (dest / "biome.json").write_text("{}\n")
    (dest / ".agents/skills/pr/SKILL.md").write_text("# pr\n")
    (dest / ".agents/skills/verify/SKILL.md").write_text("# verify\n")


def build_tight(dest):
    dest.mkdir(parents=True)
    (dest / ".github/workflows").mkdir(parents=True)
    (dest / ".agents/skills/verify").mkdir(parents=True)
    (dest / "AGENTS.md").write_text("# tight\n\nKeep this file at or under 32 lines.\n")
    os.symlink("AGENTS.md", dest / "CLAUDE.md")
    (dest / ".github/workflows/ci.yml").write_text("name: ci\n")
    (dest / ".agents/skills/verify/SKILL.md").write_text("# verify\n")
    (dest / "tsconfig.json").write_text("{}\n")
    (dest / "package.json").write_text('{"devDependencies":{"typescript":"5.0.0"}}\n')
    (dest / "clean.ts").write_text("export const n: number = 1;\n")


def build_leaky(dest):
    dest.mkdir(parents=True)
    lines = ["# leaky"]
    lines.extend("line %s" % i for i in range(1, 33))
    (dest / "AGENTS.md").write_text("\n".join(lines) + "\n")
    (dest / "tsconfig.json").write_text("{}\n")
    (dest / "package.json").write_text('{"devDependencies":{"typescript":"5.0.0"}}\n')
    (dest / "leak.ts").write_text(
        "// @ts-ignore\n// eslint-disable-next-line\nconst x: any = 1;\n"
    )


def build_fixture(skill, fixture, dest):
    builders = {
        ("repo-doctor", "healthy"): build_healthy_doctor,
        ("repo-doctor", "drifting"): build_drifting,
        ("setup-repo", "blank"): build_blank,
        ("setup-repo", "healthy"): build_healthy_setup,
        ("shift-left", "tight"): build_tight,
        ("shift-left", "leaky"): build_leaky,
    }
    builder = builders.get((skill, fixture))
    if builder is None:
        fail("error: fixture %s is not valid for skill %s" % (fixture, skill))
    builder(dest)


def pattern_matches(pattern, text):
    if pattern in text:
        return True
    try:
        return re.search(pattern, text) is not None
    except re.error:
        return False


def require_str(obj, key, where):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        fail("error: %s missing string %s" % (where, key))
    return value


def require_str_list(obj, key, where):
    value = obj.get(key)
    if not isinstance(value, list) or not all(isinstance(item, str) and item for item in value):
        fail("error: %s %s must be a list of non-empty strings" % (where, key))
    return value


def load_spec(skill):
    spec_path = ROOT / "evals" / skill / "tier2.json"
    if not spec_path.is_file():
        fail("error: missing %s" % spec_path.relative_to(ROOT))
    try:
        raw = json.loads(spec_path.read_text())
    except json.JSONDecodeError as exc:
        fail("error: %s is not valid JSON: %s" % (spec_path.relative_to(ROOT), exc))
    if not isinstance(raw, dict):
        fail("error: %s must be a JSON object" % spec_path.relative_to(ROOT))
    where = str(spec_path.relative_to(ROOT))
    name = require_str(raw, "skill", where)
    skill_path = require_str(raw, "skill_path", where)
    if name != skill:
        fail("error: %s skill %s does not match directory %s" % (where, name, skill))
    skill_dir = ROOT / skill_path
    if not (skill_dir / "SKILL.md").is_file():
        fail("error: %s skill_path missing SKILL.md: %s" % (where, skill_path))
    cases = raw.get("cases")
    if not isinstance(cases, list) or not (2 <= len(cases) <= 3):
        fail("error: %s must define 2 or 3 cases" % where)
    parsed = []
    seen = set()
    for index, case in enumerate(cases):
        case_where = "%s cases[%s]" % (where, index)
        if not isinstance(case, dict):
            fail("error: %s must be an object" % case_where)
        case_id = require_str(case, "id", case_where)
        if case_id in seen:
            fail("error: %s duplicate case id %s" % (where, case_id))
        seen.add(case_id)
        fixture = require_str(case, "fixture", case_where)
        if fixture not in FIXTURES:
            fail("error: %s unknown fixture %s" % (case_where, fixture))
        prompt = require_str(case, "prompt", case_where)
        if not isinstance(case.get("read_only"), bool):
            fail("error: %s read_only must be a boolean" % case_where)
        parsed.append(
            {
                "id": case_id,
                "fixture": fixture,
                "prompt": prompt,
                "read_only": case["read_only"],
                "must_include": require_str_list(case, "must_include", case_where),
                "must_not_include": require_str_list(case, "must_not_include", case_where),
            }
        )
        build_probe = Path(tempfile.mkdtemp(prefix="tier2-eval."))
        try:
            build_fixture(skill, fixture, build_probe / "probe")
        finally:
            shutil.rmtree(build_probe, ignore_errors=True)
    return {"skill": name, "skill_path": skill_path, "cases": parsed, "path": spec_path}


def which(name):
    return shutil.which(name)


def resolve_runner(dry_run):
    cmd = os.environ.get("EVAL_RUNNER_CMD", "").strip()
    if cmd:
        return shlex.split(cmd), "EVAL_RUNNER_CMD"
    binary = os.environ.get("EVAL_RUNNER_BIN", "").strip()
    if binary:
        return [binary] + DEFAULT_FLAGS, "EVAL_RUNNER_BIN"
    if which("agent"):
        return ["agent"] + DEFAULT_FLAGS, "agent"
    if which("cursor-agent"):
        return ["cursor-agent"] + DEFAULT_FLAGS, "cursor-agent"
    if dry_run:
        return ["agent"] + DEFAULT_FLAGS, "agent"
    fail(MISSING_CLI)


def install_skill(skill_path, skill, fixture, home):
    source = ROOT / skill_path
    local_dest = fixture / ".agents" / "skills" / skill
    home_dest = home / ".agents" / "skills" / skill
    local_dest.parent.mkdir(parents=True, exist_ok=True)
    home_dest.parent.mkdir(parents=True, exist_ok=True)
    if local_dest.exists():
        shutil.rmtree(local_dest)
    shutil.copytree(source, local_dest)
    if home_dest.exists():
        shutil.rmtree(home_dest)
    shutil.copytree(source, home_dest)


def format_command(argv, prompt):
    return " ".join(shlex.quote(part) for part in argv + [prompt])


def grade_case(case, output, before, after):
    reasons = []
    if case["read_only"] and before != after:
        reasons.append("read_only fixture changed")
    for pattern in case["must_include"]:
        if not pattern_matches(pattern, output):
            reasons.append("missing must_include %s" % pattern)
    for pattern in case["must_not_include"]:
        if pattern_matches(pattern, output):
            reasons.append("hit must_not_include %s" % pattern)
    return reasons


def run_one_case(spec, case, runner, dry_run, results_dir):
    work = Path(tempfile.mkdtemp(prefix="tier2-eval."))
    fixture = work / "repo"
    home = work / "home"
    home.mkdir()
    try:
        build_fixture(spec["skill"], case["fixture"], fixture)
        install_skill(spec["skill_path"], spec["skill"], fixture, home)
        command = format_command(runner, case["prompt"])
        print("case %s/%s fixture=%s" % (spec["skill"], case["id"], case["fixture"]))
        print("cwd %s" % fixture)
        print("cmd %s" % command)
        if dry_run:
            print("pass: %s dry-run" % case["id"])
            return {
                "skill": spec["skill"],
                "id": case["id"],
                "fixture": case["fixture"],
                "status": "dry-run",
                "command": command,
            }
        before = snapshot_tree(fixture)
        env = os.environ.copy()
        env["HOME"] = str(home)
        try:
            proc = subprocess.run(
                runner + [case["prompt"]],
                cwd=str(fixture),
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                universal_newlines=True,
            )
        except OSError as exc:
            fail("error: failed to invoke runner: %s" % exc)
        after = snapshot_tree(fixture)
        output = (proc.stdout or "") + (proc.stderr or "")
        (results_dir / ("%s-%s.out" % (spec["skill"], case["id"]))).write_text(output)
        reasons = grade_case(case, output, before, after)
        if proc.returncode != 0:
            reasons.append("runner exit %s" % proc.returncode)
        status = "pass" if not reasons else "fail"
        print("%s: %s" % (status, case["id"]))
        for reason in reasons:
            print("  %s" % reason)
        return {
            "skill": spec["skill"],
            "id": case["id"],
            "fixture": case["fixture"],
            "status": status,
            "reasons": reasons,
            "before": before,
            "after": after,
            "runner_exit": proc.returncode,
            "command": command,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


def parse_args(argv):
    skill = ""
    run_all = False
    dry_run = False
    validate = False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--skill":
            if i + 1 >= len(argv):
                usage()
            skill = argv[i + 1]
            i += 2
            continue
        if arg == "--all":
            run_all = True
            i += 1
            continue
        if arg == "--dry-run":
            dry_run = True
            i += 1
            continue
        if arg == "--validate":
            validate = True
            i += 1
            continue
        usage()
    if skill and run_all:
        fail("error: --skill and --all are mutually exclusive")
    if validate:
        return skill, run_all, dry_run, True
    if not skill and not run_all:
        fail("error: tier 2 requires --skill <name> or --all")
    return skill, run_all, dry_run, False


def selected_skills(skill, run_all):
    if run_all or not skill:
        return list(SKILLS)
    if skill not in SKILLS:
        fail("error: unknown skill %s" % skill)
    spec_path = ROOT / "evals" / skill / "tier2.json"
    if not spec_path.is_file():
        fail("error: missing evals/%s/tier2.json" % skill)
    return [skill]


def main(argv):
    skill, run_all, dry_run, validate = parse_args(argv)
    names = selected_skills(skill, run_all if not validate else True)
    if validate and skill:
        names = selected_skills(skill, False)
    specs = [load_spec(name) for name in names]
    if validate:
        print("ok: tier 2 specs valid")
        return 0

    runner, source = resolve_runner(dry_run)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-%s" % os.getpid()
    results_dir = ROOT / ".scratch" / "eval-results" / run_id
    results_dir.mkdir(parents=True, exist_ok=True)
    print("tier 2 runner: %s" % source)
    reports = []
    failed = 0
    for spec in specs:
        for case in spec["cases"]:
            report = run_one_case(spec, case, runner, dry_run, results_dir)
            reports.append(report)
            if report["status"] == "fail":
                failed += 1
    summary = {
        "run_id": run_id,
        "dry_run": dry_run,
        "runner": source,
        "failed": failed,
        "cases": reports,
    }
    (results_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    lines = [
        "tier 2 %s" % ("dry-run" if dry_run else "run"),
        "runner: %s" % source,
        "cases: %s" % len(reports),
        "failed: %s" % failed,
    ]
    for report in reports:
        lines.append("%s %s/%s" % (report["status"], report["skill"], report["id"]))
    (results_dir / "report.txt").write_text("\n".join(lines) + "\n")
    print("results: %s" % results_dir.relative_to(ROOT))
    if dry_run:
        print("ok: tier 2 dry-run")
        return 0
    if failed:
        print("error: tier 2 evals failed")
        return 1
    print("ok: tier 2 evals passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
