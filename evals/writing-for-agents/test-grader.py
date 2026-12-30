#!/usr/bin/env python3
import importlib.machinery
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "writing-for-agents" / "grade-writing.py"
SPEC = ROOT / "evals" / "writing-for-agents" / "evals.json"
REFS = ROOT / "evals" / "writing-for-agents" / "references.json"
TIER2 = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
).load_module()
MODES = {
    "kept-skill-rules": "tighten",
    "wrote-skill": "write",
    "trimmed-agents": "agents",
    "kept-good-skill": "keep",
}
TARGETS = {
    "harbor-notes": "skills/retry-fetch/SKILL.md",
    "ledger-mail": "skills/send-receipt/SKILL.md",
    "parcel-cli": "AGENTS.md",
    "plain-lib": "skills/sum-cli/SKILL.md",
    "queue-mailer": "skills/drain-mail/SKILL.md",
}


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def plant(slug):
    spec = TIER2.load_skill_spec(ROOT / "evals", "writing-for-agents", allow_quick=True)
    case = next(item for item in spec.cases if item.workdir_slug == slug)
    root, fixture, home = TIER2.prepare_arm(spec, case, "without_skill")
    shutil.rmtree(home, ignore_errors=True)
    return root, fixture


def write_target(fixture, slug, text):
    path = Path(fixture) / TARGETS[slug]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def run_grader(fixture, mode, text):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    handle.write(text)
    handle.close()
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(fixture), mode, handle.name],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    Path(handle.name).unlink(missing_ok=True)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def expect(slug, mode, text, want_pass, label):
    root, fixture = plant(slug)
    try:
        write_target(fixture, slug, text)
        code, out = run_grader(fixture, mode, text)
        if want_pass and code != 0:
            fail("%s should pass: %s" % (label, out))
        if not want_pass and code == 0:
            fail("%s should fail" % label)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def main():
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    refs = json.loads(REFS.read_text(encoding="utf-8"))
    for case in spec["cases"]:
        item = refs[case["id"]]
        mode = next(MODES[name] for name in case["assertions"] if name in MODES)
        slug = case["workdir_slug"]
        expect(slug, mode, item["pass"], True, case["id"] + " pass")
        expect(slug, mode, item["pass_alt"], True, case["id"] + " pass_alt")
        expect(slug, mode, item["fail"], False, case["id"] + " fail")
        long_keep = item["pass"] + ("\nKeep this extra paragraph; length alone is not a miss.\n" * 8)
        expect(slug, mode, long_keep, True, case["id"] + " long pass")
    print("ok: writing-for-agents grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
