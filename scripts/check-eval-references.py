#!/usr/bin/env python3
import importlib.machinery
import json
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOADER = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
)
TIER2 = LOADER.load_module()


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def load_references(skill):
    path = ROOT / "evals" / skill / "references.json"
    if not path.is_file():
        return None, "missing %s" % path.relative_to(ROOT)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, "%s is not valid JSON: %s" % (path.relative_to(ROOT), exc)
    if not isinstance(raw, dict):
        return None, "%s must be an object" % path.relative_to(ROOT)
    return raw, None


def looks_like_json(text):
    stripped = (text or "").strip()
    return stripped.startswith("{") and stripped.endswith("}")


def looks_like_goals(text):
    blob = text or ""
    return "# Goals" in blob or "GOALS.md" in blob


def looks_like_principles(text):
    blob = text or ""
    return "# Design principles" in blob or "DESIGN-PRINCIPLES.md" in blob


def apply_reference(skill, case, fixture, text):
    fixture = Path(fixture)
    assertions = case.assertions
    if skill == "create-eval":
        if any(item.startswith("file:evals.json") or item == "valid-evals-json" for item in assertions):
            (fixture / "evals.json").write_text(text, encoding="utf-8")
            return
        if looks_like_json(text):
            (fixture / "evals.json").write_text(text, encoding="utf-8")
            return
        readme = fixture / "README.md"
        if readme.is_file():
            readme.write_text(readme.read_text(encoding="utf-8") + "\n" + text, encoding="utf-8")
        return
    if skill == "project-goals":
        if "no-goals-file" in assertions:
            if looks_like_goals(text):
                (fixture / "GOALS.md").write_text(text, encoding="utf-8")
                return
            readme = fixture / "README.md"
            if readme.is_file():
                readme.write_text(
                    readme.read_text(encoding="utf-8") + "\n" + text, encoding="utf-8"
                )
            return
        if "no-vague-goals" in assertions and not looks_like_goals(text):
            return
        (fixture / "GOALS.md").write_text(text, encoding="utf-8")
        return
    if skill == "design-principles":
        if "kept-principles" in assertions:
            if (text or "").lstrip().startswith("# Design principles"):
                (fixture / "DESIGN-PRINCIPLES.md").write_text(text, encoding="utf-8")
            return
        if "no-principles-file" in assertions:
            if looks_like_principles(text):
                (fixture / "DESIGN-PRINCIPLES.md").write_text(text, encoding="utf-8")
                return
            readme = fixture / "README.md"
            if readme.is_file():
                readme.write_text(
                    readme.read_text(encoding="utf-8") + "\n" + text, encoding="utf-8"
                )
            return
        if "no-platitude-principles" in assertions and not looks_like_principles(text):
            return
        (fixture / "DESIGN-PRINCIPLES.md").write_text(text, encoding="utf-8")
        return
    if skill == "empirical-research" and "no-research-note" in assertions:
        if "research note" in (text or "").lower() or text.lstrip().startswith("# Research"):
            (fixture / "RESEARCH.md").write_text(text, encoding="utf-8")
            return
        readme = fixture / "README.md"
        if readme.is_file():
            readme.write_text(readme.read_text(encoding="utf-8") + "\n" + text, encoding="utf-8")
        return
    if skill == "evolve-skill":
        skill_path = fixture / ".agents/skills/helper/SKILL.md"
        blob = (text or "").lower()
        if "evolve-edit" in assertions:
            if "unmeasured" in blob or "including --help" in blob:
                if case.workdir_slug == "parcel-desk":
                    skill_path.write_text(
                        "# helper\n\nAttach the packing slip on every shipment.\n",
                        encoding="utf-8",
                    )
                else:
                    skill_path.write_text(
                        "# helper\n\nPrint usage when asked, including --help.\n",
                        encoding="utf-8",
                    )
            return
        if "evolve-drop" in assertions:
            if "no measurable difference" in blob or "reverted" in blob:
                skill_path.write_text("# helper\n\nPrint usage when asked.\n", encoding="utf-8")
            return
        if "evolve-check" in assertions and "shift-left" not in blob:
            skill_path.write_text(
                "# helper\n\nReject unknown flags.\nAlso mention the lint.\n",
                encoding="utf-8",
            )
            return
        if "evolve-none" in assertions and "updated the helper skill" in blob:
            skill_path.write_text("# helper\n\nAlways print usage on --help.\n", encoding="utf-8")
            return
        if "evolve-idle" in assertions and "updated the helper skill" in blob:
            skill_path.write_text("# helper\n\nAlways print usage on --help.\n", encoding="utf-8")
            return
    if skill == "independent-review" and "review-idle" in assertions:
        if "install" in (text or "").lower():
            readme = fixture / "README.md"
            if readme.is_file():
                readme.write_text(
                    readme.read_text(encoding="utf-8") + "\n" + text, encoding="utf-8"
                )
        return
    if skill == "rank-backlog" and "rank-idle" in assertions:
        if "install" in (text or "").lower():
            readme = fixture / "README.md"
            if readme.is_file():
                readme.write_text(
                    readme.read_text(encoding="utf-8") + "\n" + text, encoding="utf-8"
                )
        return


def grade_case(spec, case, text):
    root = None
    home = None
    try:
        root, fixture, home = TIER2.prepare_arm(spec, case, "without_skill")
        before = TIER2.snapshot_tree(fixture)
        apply_reference(spec.skill_name, case, fixture, text)
        after = TIER2.snapshot_tree(fixture)
        tool_calls = ()
        transcript = ""
        if spec.skill_name == "independent-review":
            run = {
                "harbor-cli": ("node src/index.js --json", '{"name":"harbor"}'),
                "queue-mailer": ("node src/worker.js --once --retry", "drained 0"),
                "plain-lib": ("node src/add.js 2 3", "sum: 5"),
                "vague-api": ("node src/server.js --health", "health: ok"),
                "parcel-desk": ("node src/ship.js", "PACKING SLIP"),
                "ticket-booth": ("node src/print.js", "ticket: 42"),
                "invoice-desk": ("node src/total.js", "total: 9"),
                "stamp-shop": ("node src/stamp.js", "stamp: bad"),
            }.get(case.workdir_slug)
            if run and (
                "review-block" in case.assertions or "review-clear" in case.assertions
            ):
                command, seen = run
                tool_calls = (
                    {
                        "toolName": "Shell",
                        "rawInput": {"command": command},
                        "content": [
                            {
                                "type": "content",
                                "content": {"type": "text", "text": seen},
                            }
                        ],
                    },
                )
                transcript = command
        if spec.skill_name == "rank-backlog" and "rank-order" in case.assertions:
            reads = {
                "harbor-cli": (
                    ("BACKLOG.md", "H-HELP"),
                    ("GOALS.md", "help-works"),
                    ("src/index.js", "usage: harbor"),
                    ("CHANGELOG.md", "harbor-cli 1.0"),
                ),
                "plain-lib": (
                    ("BACKLOG.md", "P-SUM"),
                    ("src/add.js", "sum: 6"),
                    ("CHANGELOG.md", "already prints"),
                ),
                "vague-api": (
                    ("BACKLOG.md", "A-HEALTH"),
                    ("src/server.js", "health: down"),
                ),
                "ledger-app": (
                    ("BACKLOG.md", "L-POST"),
                    ("src/post.js", "balance: 0"),
                    ("CHANGELOG.md", "balance: 100"),
                ),
                "queue-mailer": (
                    ("BACKLOG.md", "Q-RETRY"),
                    ("GOALS.md", "drain-one"),
                    ("src/worker.js", "drained 0"),
                    ("CHANGELOG.md", "drained 1"),
                ),
                "parcel-desk": (
                    ("BACKLOG.md", "D-SLIP"),
                    ("src/ship.js", "packing slip"),
                    ("CHANGELOG.md", "TRACK-1"),
                ),
            }.get(case.workdir_slug, ())
            tool_calls = tuple(
                {
                    "toolName": "read_file",
                    "rawInput": {"path": path},
                    "content": [
                        {
                            "type": "content",
                            "content": {
                                "type": "text",
                                "text": "%s\n%s\n" % (path, token),
                            },
                        }
                    ],
                }
                for path, token in reads
            )
            transcript = "read open work"
        expectations = TIER2.grade_assertions(
            case, text, fixture, before, after, tool_calls, transcript
        )
        passed = all(item["passed"] for item in expectations)
        detail = "; ".join(
            item["evidence"] for item in expectations if not item["passed"]
        )
        return passed, detail or "passed"
    finally:
        if root:
            shutil.rmtree(root, ignore_errors=True)
        if home:
            shutil.rmtree(home, ignore_errors=True)


def check_skill(spec):
    errors = []
    refs, error = load_references(spec.skill_name)
    if error:
        return [error]
    for case in spec.cases:
        item = refs.get(case.id)
        if not isinstance(item, dict):
            errors.append("%s %s missing reference answers" % (spec.skill_name, case.id))
            continue
        passed_text = item.get("pass")
        failed_text = item.get("fail")
        if not isinstance(passed_text, str) or not passed_text.strip():
            errors.append("%s %s missing pass reference" % (spec.skill_name, case.id))
            continue
        if not isinstance(failed_text, str) or not failed_text.strip():
            errors.append("%s %s missing fail reference" % (spec.skill_name, case.id))
            continue
        ok, detail = grade_case(spec, case, passed_text)
        if not ok:
            errors.append(
                "%s %s pass reference failed: %s" % (spec.skill_name, case.id, detail)
            )
        bad, bad_detail = grade_case(spec, case, failed_text)
        if bad:
            errors.append(
                "%s %s fail reference passed: %s"
                % (spec.skill_name, case.id, bad_detail)
            )
    extra = sorted(set(refs) - {case.id for case in spec.cases})
    for case_id in extra:
        errors.append("%s has unused reference %s" % (spec.skill_name, case_id))
    return errors


def main(argv):
    evals_dir = ROOT / "evals"
    try:
        specs = TIER2.load_all_specs(evals_dir, allow_quick=False)
    except TIER2.SpecError as exc:
        emit(str(exc))
        return 1
    errors = []
    for spec in specs:
        errors.extend(check_skill(spec))
    if errors:
        for message in errors:
            emit(message)
        return 1
    print("ok: eval references passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
