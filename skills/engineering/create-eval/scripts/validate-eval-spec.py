#!/usr/bin/env python3
import argparse
import json
import re
import sys
from pathlib import Path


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
SPLITS = ("train", "holdout")
KINDS = ("positive", "negative_control")


def emit(message):
    print("error: %s" % message, file=sys.stderr)


def is_nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="validate-eval-spec.py",
        description="Validate an evals.json spec. Read-only.",
    )
    parser.add_argument("spec", help="path to evals.json")
    parser.add_argument(
        "--allow-quick",
        action="store_true",
        help="allow replicates == 1 for a local smoke check",
    )
    return parser.parse_args(argv)


def load_spec(path):
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        return None, ["cannot read %s: %s" % (path, exc)]
    except json.JSONDecodeError as exc:
        return None, ["%s is not valid JSON: %s" % (path, exc)]
    if not isinstance(raw, dict):
        return None, ["%s must be a JSON object" % path]
    return raw, []


def check_schema(raw):
    errors = []
    if not is_nonempty_str(raw.get("skill_name")):
        errors.append("missing string field skill_name")
    if not is_nonempty_str(raw.get("promote_prune_rule")):
        errors.append("missing string field promote_prune_rule")
    if "promote_rule" in raw:
        errors.extend(check_promote_rule(raw.get("promote_rule")))
    if not is_int(raw.get("replicates")):
        errors.append("replicates must be an integer")
    cases = raw.get("cases")
    if not isinstance(cases, list) or not cases:
        errors.append("cases must be a non-empty array")
        return errors
    seen_ids = set()
    for index, case in enumerate(cases):
        where = "cases[%s]" % index
        if not isinstance(case, dict):
            errors.append("%s must be an object" % where)
            continue
        case_id = case.get("id")
        if is_int(case_id):
            case_key = str(case_id)
        elif is_nonempty_str(case_id):
            case_key = case_id.strip()
        else:
            errors.append("%s missing id" % where)
            case_key = None
        if case_key is not None:
            if case_key in seen_ids:
                errors.append("%s duplicate id %s" % (where, case_key))
            seen_ids.add(case_key)
        split = case.get("split")
        if split not in SPLITS:
            errors.append("%s split must be train or holdout" % where)
        kind = case.get("kind")
        if kind not in KINDS:
            errors.append("%s kind must be positive or negative_control" % where)
        if not is_nonempty_str(case.get("workdir_slug")):
            errors.append("%s missing string field workdir_slug" % where)
        if not is_nonempty_str(case.get("prompt")):
            errors.append("%s missing string field prompt" % where)
        assertions = case.get("assertions")
        if (
            not isinstance(assertions, list)
            or not assertions
            or any(not is_nonempty_str(item) for item in assertions)
        ):
            errors.append("%s assertions must be a non-empty array of strings" % where)
    return errors


def check_blinding(raw):
    errors = []
    cases = raw.get("cases")
    if not isinstance(cases, list):
        return errors
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            continue
        where = "cases[%s]" % index
        for field in ("prompt", "workdir_slug"):
            value = case.get(field)
            if not isinstance(value, str):
                continue
            match = FORBIDDEN_RE.search(value)
            if match:
                errors.append(
                    "%s %s contains forbidden word %s"
                    % (where, field, match.group(0).lower())
                )
    return errors


def check_holdout(raw):
    cases = raw.get("cases")
    if not isinstance(cases, list) or not cases:
        return []
    total = 0
    holdout = 0
    for case in cases:
        if not isinstance(case, dict):
            continue
        total += 1
        if case.get("split") == "holdout":
            holdout += 1
    if total == 0:
        return ["holdout cases are 0"]
    if holdout == 0 or holdout * 5 < total:
        return [
            "holdout cases are %s of %s; need at least 20%% and at least 1"
            % (holdout, total)
        ]
    return []


def check_negative_control(raw):
    cases = raw.get("cases")
    if not isinstance(cases, list):
        return ["missing negative_control case"]
    for case in cases:
        if isinstance(case, dict) and case.get("kind") == "negative_control":
            return []
    return ["missing negative_control case"]


def check_promote_rule(rule):
    if not isinstance(rule, dict):
        return ["missing object field promote_rule"]
    errors = []
    min_replicates = rule.get("min_replicates")
    if not is_int(min_replicates) or min_replicates < 2:
        errors.append("promote_rule.min_replicates must be an integer >= 2")
    if rule.get("require_median_better") is not True:
        errors.append("promote_rule.require_median_better must be true")
    max_regressions = rule.get("max_check_regressions")
    if not is_int(max_regressions) or max_regressions < 0:
        errors.append("promote_rule.max_check_regressions must be an integer >= 0")
    ratio = rule.get("max_token_ratio")
    if not isinstance(ratio, (int, float)) or isinstance(ratio, bool) or ratio < 1:
        errors.append("promote_rule.max_token_ratio must be a number >= 1")
    if "require_holdout_not_worse" in rule and not isinstance(
        rule.get("require_holdout_not_worse"), bool
    ):
        errors.append("promote_rule.require_holdout_not_worse must be a boolean")
    if "cases" in rule:
        cases = rule.get("cases")
        if not isinstance(cases, list) or not cases or not all(
            is_nonempty_str(item) for item in cases
        ):
            errors.append("promote_rule.cases must be a non-empty list of case ids")
    return errors


def check_replicates(raw, allow_quick):
    replicates = raw.get("replicates")
    if not is_int(replicates):
        return []
    minimum = 1 if allow_quick else 3
    if replicates < minimum:
        if allow_quick:
            return ["replicates is %s; --allow-quick still needs at least 1" % replicates]
        return ["replicates is %s; need at least 3 unless --allow-quick" % replicates]
    return []


def validate(raw, allow_quick):
    errors = []
    errors.extend(check_schema(raw))
    errors.extend(check_blinding(raw))
    errors.extend(check_holdout(raw))
    errors.extend(check_negative_control(raw))
    errors.extend(check_replicates(raw, allow_quick))
    return errors


def main(argv):
    args = parse_args(argv)
    path = Path(args.spec)
    raw, errors = load_spec(path)
    if raw is not None:
        errors = validate(raw, args.allow_quick)
    if errors:
        for message in errors:
            emit(message)
        return 1
    print("ok: eval spec valid")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
