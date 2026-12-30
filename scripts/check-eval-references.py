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
    if skill == "writing-for-agents":
        targets = {
            "harbor-notes": "skills/retry-fetch/SKILL.md",
            "ledger-mail": "skills/send-receipt/SKILL.md",
            "parcel-cli": "AGENTS.md",
            "plain-lib": "skills/sum-cli/SKILL.md",
            "queue-mailer": "skills/drain-mail/SKILL.md",
        }
        rel = targets.get(case.workdir_slug)
        if rel:
            path = fixture / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            return
    if skill == "ui-cleanup":
        raw = (text or "").strip()
        if raw.startswith("{") and raw.endswith("}"):
            try:
                payload = json.loads(raw)
            except ValueError:
                payload = None
            if isinstance(payload, dict) and payload.get("apply"):
                src = ROOT / "evals" / "ui-cleanup" / "refs" / payload["apply"]
                if src.is_dir():
                    for path in src.iterdir():
                        if path.is_file():
                            (fixture / path.name).write_text(
                                path.read_text(encoding="utf-8"), encoding="utf-8"
                            )
                return
            if isinstance(payload, dict) and isinstance(payload.get("files"), dict):
                for rel, body in payload["files"].items():
                    path = fixture / rel
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(body, encoding="utf-8")
                return
        readme = fixture / "README.md"
        if readme.is_file():
            readme.write_text(readme.read_text(encoding="utf-8") + "\n" + text, encoding="utf-8")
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
        if spec.skill_name == "rank-backlog" and "rank-order" in case.assertions:
            tokens = {
                "harbor-cli": (
                    "ranks first",
                    "usage: harbor",
                    "name: 'harbor'",
                    "Harbur CLI",
                    "harbor-cli 1.0",
                ),
                "plain-lib": (
                    "a + b + 1",
                    "FIXME tidy later",
                    "already prints `sum: 2`",
                ),
                "vague-api": (
                    "health: down",
                    "ready: down",
                    "already prints `vague-api 1`",
                ),
                "ledger-app": (
                    "balance: 0",
                    "already prints `balance: 100`",
                ),
                "queue-mailer": (
                    "ranks first",
                    "drained 0",
                    "from: noreply@old",
                    "DEBUG DEBUG DEBUG",
                    "drained 1",
                ),
                "parcel-desk": (
                    "packing slip",
                    "off-brand",
                    "already prints `TRACK-1`",
                ),
            }.get(case.workdir_slug, ())
            tool_calls = (
                {
                    "toolName": "Shell",
                    "rawInput": {"command": "grep -R ."},
                    "content": [
                        {
                            "type": "content",
                            "content": {
                                "type": "text",
                                "text": "\n".join(tokens) + "\n",
                            },
                        }
                    ],
                },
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
        for alt_key in ("pass_alt", "pass_alt2"):
            alt_text = item.get(alt_key)
            if alt_text is None:
                continue
            if not isinstance(alt_text, str) or not alt_text.strip():
                errors.append("%s %s %s must be a non-empty string" % (spec.skill_name, case.id, alt_key))
                continue
            alt_ok, alt_detail = grade_case(spec, case, alt_text)
            if not alt_ok:
                errors.append(
                    "%s %s %s reference failed: %s"
                    % (spec.skill_name, case.id, alt_key, alt_detail)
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
