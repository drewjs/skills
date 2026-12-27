#!/usr/bin/env python3
import argparse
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
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FLAGS = ("-p", "--force", "--output-format", "text")
MISSING_CLI = """error: tier 2 needs the Grok headless CLI on PATH (agent or cursor-agent).
Install the Cursor CLI, then authenticate with CURSOR_API_KEY or agent login.
Override with EVAL_RUNNER_BIN or EVAL_RUNNER_CMD.
Dry-run with --dry-run does not need the CLI."""


@dataclass(frozen=True)
class Case:
    id: str
    fixture: str
    prompt: str
    read_only: bool
    must_include: tuple
    must_not_include: tuple


@dataclass(frozen=True)
class Spec:
    skill: str
    skill_path: str
    cases: tuple


@dataclass(frozen=True)
class Runner:
    argv_prefix: tuple


class SpecError(Exception):
    pass


def fail(message, code=1):
    print(message, file=sys.stderr)
    raise SystemExit(code)


def write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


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


FIXTURES = {
    "repo-doctor": {
        "healthy": build_repo_doctor_healthy,
        "drifting": build_repo_doctor_drifting,
    },
    "setup-repo": {
        "blank": build_setup_repo_blank,
        "healthy": build_setup_repo_healthy,
    },
    "shift-left": {
        "tight": build_shift_left_tight,
        "leaky": build_shift_left_leaky,
    },
}


def require_str(obj, key, where):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise SpecError("%s missing string field %s" % (where, key))
    return value


def require_str_list(obj, key, where):
    value = obj.get(key)
    if not isinstance(value, list) or any(not isinstance(item, str) or not item for item in value):
        raise SpecError("%s field %s must be a list of non-empty strings" % (where, key))
    if key == "must_include" and not value:
        raise SpecError("%s field must_include must not be empty" % where)
    return tuple(value)


def parse_case(raw, skill, index):
    where = "%s case %s" % (skill, index)
    if not isinstance(raw, dict):
        raise SpecError("%s must be an object" % where)
    case_id = require_str(raw, "id", where)
    fixture = require_str(raw, "fixture", where)
    prompt = require_str(raw, "prompt", where)
    if "read_only" not in raw or not isinstance(raw["read_only"], bool):
        raise SpecError("%s missing boolean field read_only" % where)
    if fixture not in FIXTURES.get(skill, {}):
        raise SpecError("%s uses unknown fixture %s" % (where, fixture))
    return Case(
        id=case_id,
        fixture=fixture,
        prompt=prompt,
        read_only=raw["read_only"],
        must_include=require_str_list(raw, "must_include", where),
        must_not_include=require_str_list(raw, "must_not_include", where),
    )


def parse_spec(path):
    path = Path(path)
    skill_dir = path.parent.name
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SpecError("%s is not valid JSON: %s" % (path, exc))
    if not isinstance(raw, dict):
        raise SpecError("%s must be an object" % path)
    skill = require_str(raw, "skill", str(path))
    skill_path = require_str(raw, "skill_path", str(path))
    if skill != skill_dir:
        raise SpecError("%s skill %s does not match directory %s" % (path, skill, skill_dir))
    if skill not in FIXTURES:
        raise SpecError("%s names unknown skill %s" % (path, skill))
    if os.path.isabs(skill_path) or ".." in Path(skill_path).parts:
        raise SpecError("%s skill_path must be a relative path inside the repo" % path)
    skill_md = ROOT / skill_path / "SKILL.md"
    if not skill_md.is_file():
        raise SpecError("%s missing %s/SKILL.md" % (path, skill_path))
    cases_raw = raw.get("cases")
    if not isinstance(cases_raw, list):
        raise SpecError("%s missing cases list" % path)
    if not 2 <= len(cases_raw) <= 3:
        raise SpecError("%s must have 2 or 3 cases, got %s" % (path, len(cases_raw)))
    cases = tuple(parse_case(item, skill, i) for i, item in enumerate(cases_raw, 1))
    ids = [case.id for case in cases]
    if len(ids) != len(set(ids)):
        raise SpecError("%s has duplicate case ids" % path)
    return Spec(skill=skill, skill_path=skill_path, cases=cases)


def spec_paths():
    evals = ROOT / "evals"
    if not evals.is_dir():
        return []
    return sorted(evals.glob("*/tier2.json"))


def load_all_specs():
    paths = spec_paths()
    if not paths:
        raise SpecError("no evals/*/tier2.json specs found")
    return [parse_spec(path) for path in paths]


def load_skill_spec(skill):
    path = ROOT / "evals" / skill / "tier2.json"
    if not path.is_file():
        raise SpecError("missing tier 2 spec at evals/%s/tier2.json" % skill)
    return parse_spec(path)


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
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)


def install_skill(spec, fixture, home):
    copy_skill(spec.skill_path, Path(fixture) / ".agents" / "skills" / spec.skill)
    copy_skill(spec.skill_path, Path(home) / ".agents" / "skills" / spec.skill)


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


def resolve_runner(dry_run):
    cmd = os.environ.get("EVAL_RUNNER_CMD", "").strip()
    if cmd:
        argv = absolutize_argv(shlex.split(cmd))
        if not argv:
            fail("error: EVAL_RUNNER_CMD is empty")
        return Runner(tuple(argv))
    flags = list(DEFAULT_FLAGS)
    bin_name = os.environ.get("EVAL_RUNNER_BIN", "").strip()
    if bin_name:
        resolved = which_bin(bin_name) or (bin_name if dry_run else None)
        if not resolved:
            fail("error: EVAL_RUNNER_BIN is set but not executable: %s" % bin_name)
        return Runner(tuple([resolved] + flags))
    for candidate in ("agent", "cursor-agent"):
        found = shutil.which(candidate)
        if found:
            return Runner(tuple([candidate] + flags))
    if dry_run:
        return Runner(tuple(["agent"] + flags))
    fail(MISSING_CLI)


def format_command(runner, prompt):
    return " ".join(shlex.quote(part) for part in list(runner.argv_prefix) + [prompt])


def make_workdir():
    tmp = os.environ.get("TMPDIR") or "/tmp"
    return tempfile.mkdtemp(prefix="tier2-eval.", dir=tmp)


def prepare_case(spec, case):
    workdir = make_workdir()
    fixture = os.path.join(workdir, "fixture")
    home = os.path.join(workdir, "home")
    os.makedirs(home)
    FIXTURES[spec.skill][case.fixture](fixture)
    install_skill(spec, fixture, home)
    return workdir, fixture, home


def invoke_runner(runner, fixture, home, prompt):
    env = os.environ.copy()
    env["HOME"] = home
    try:
        proc = subprocess.run(
            list(runner.argv_prefix) + [prompt],
            cwd=fixture,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as exc:
        fail("error: failed to invoke tier 2 runner: %s" % exc)
    return proc.returncode, proc.stdout, proc.stderr


def grade_case(case, before, after, output):
    reasons = []
    if case.read_only and before != after:
        reasons.append("read_only fixture tree changed")
    for pattern in case.must_include:
        if not pattern_matches(pattern, output):
            reasons.append("missing %s" % pattern)
    for pattern in case.must_not_include:
        if pattern_matches(pattern, output):
            reasons.append("included forbidden %s" % pattern)
    return reasons


def run_id():
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return "%s-%s" % (stamp, os.getpid())


def write_results(run, report_lines, summary):
    out_dir = ROOT / ".scratch" / "eval-results" / run
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.txt").write_text("\n".join(report_lines) + "\n", encoding="utf-8")
    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return out_dir


def run_live(specs):
    runner = resolve_runner(dry_run=False)
    run = run_id()
    report = ["tier 2 evals", "run-id: %s" % run]
    summary = {"run_id": run, "passed": True, "skills": []}
    failed = False
    for spec in specs:
        skill_row = {"skill": spec.skill, "cases": []}
        report.append("skill: %s" % spec.skill)
        print("skill: %s" % spec.skill)
        for case in spec.cases:
            workdir = None
            try:
                workdir, fixture, home = prepare_case(spec, case)
                before = snapshot_tree(fixture)
                status, stdout, stderr = invoke_runner(runner, fixture, home, case.prompt)
                after = snapshot_tree(fixture)
                output = stdout + stderr
                reasons = grade_case(case, before, after, output)
                if status != 0:
                    reasons.append("runner exit %s" % status)
                passed = not reasons
                label = "pass" if passed else "fail"
                line = "case %s: %s" % (case.id, label)
                print(line)
                report.append(line)
                if reasons:
                    failed = True
                    for reason in reasons:
                        detail = "  %s" % reason
                        print(detail)
                        report.append(detail)
                skill_row["cases"].append(
                    {
                        "id": case.id,
                        "fixture": case.fixture,
                        "passed": passed,
                        "read_only": case.read_only,
                        "runner_exit": status,
                        "reasons": reasons,
                    }
                )
            finally:
                if workdir:
                    shutil.rmtree(workdir, ignore_errors=True)
        summary["skills"].append(skill_row)
    summary["passed"] = not failed
    if failed:
        report.append("error: tier 2 evals failed")
    else:
        report.append("ok: tier 2 evals passed")
    out_dir = write_results(run, report, summary)
    print("results: %s" % out_dir)
    if failed:
        print("error: tier 2 evals failed", file=sys.stderr)
        return 1
    print("ok: tier 2 evals passed")
    return 0


def run_dry(specs):
    runner = resolve_runner(dry_run=True)
    for spec in specs:
        print("skill: %s" % spec.skill)
        for case in spec.cases:
            workdir = None
            try:
                workdir, fixture, home = prepare_case(spec, case)
                print("case: %s" % case.id)
                print("cwd: %s" % fixture)
                print("HOME: %s" % home)
                print("command: %s" % format_command(runner, case.prompt))
            finally:
                if workdir:
                    shutil.rmtree(workdir, ignore_errors=True)
    print("ok: tier 2 dry-run")
    return 0


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="scripts/run-tier2.py")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--skill")
    group.add_argument("--all", action="store_true")
    group.add_argument("--validate", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.validate:
        if args.dry_run or args.skill or args.all:
            fail("error: --validate does not take --skill, --all, or --dry-run")
        return args
    if not args.skill and not args.all:
        fail("error: tier 2 requires --skill <name> or --all")
    return args


def main(argv):
    args = parse_args(argv)
    try:
        if args.validate:
            load_all_specs()
            print("ok: tier 2 specs valid")
            return 0
        specs = load_all_specs() if args.all else [load_skill_spec(args.skill)]
    except SpecError as exc:
        fail("error: %s" % exc)
    if args.dry_run:
        return run_dry(specs)
    return run_live(specs)


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except BrokenPipeError:
        raise SystemExit(1)
