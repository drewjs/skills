#!/usr/bin/env python3
import json
import statistics
import sys
from pathlib import Path


DEFAULT_PROMOTE_RULE = {
    "min_replicates": 2,
    "require_median_better": True,
    "max_check_regressions": 0,
    "max_token_ratio": 1.25,
    "require_holdout_not_worse": True,
}


def resolve_rule(raw):
    rule = dict(DEFAULT_PROMOTE_RULE)
    if isinstance(raw, dict):
        for key in DEFAULT_PROMOTE_RULE:
            if key in raw:
                rule[key] = raw[key]
    return rule


def scored_rows(rows):
    scored = []
    for row in rows or ():
        if row.get("invalid"):
            continue
        if row.get("completed") is False:
            continue
        if (
            row.get("timed_out")
            or row.get("capped")
            or row.get("metering_error")
            or row.get("turn_limited")
        ):
            continue
        exit_code = row.get("runner_exit")
        if exit_code is not None and exit_code != 0:
            continue
        scored.append(row)
    return scored


def replicate_pass_rates(rows, replicates):
    rates = []
    for replicate in range(1, replicates + 1):
        selected = [row for row in scored_rows(rows) if row.get("replicate") == replicate]
        if not selected:
            rates.append(0.0)
            continue
        rates.append(sum(1 for row in selected if row.get("passed")) / float(len(selected)))
    return rates


def median_rate(rates):
    if not rates:
        return 0.0
    return float(statistics.median(rates))


def token_total(rows):
    total = 0
    seen = False
    for row in scored_rows(rows):
        tokens = row.get("tokens")
        if isinstance(tokens, (int, float)) and not isinstance(tokens, bool):
            total += int(tokens)
            seen = True
    return total if seen else None


def check_regressions(with_rows, without_rows):
    without_index = {}
    for row in scored_rows(without_rows):
        without_index[(row.get("id"), row.get("replicate"))] = row
    regressions = []
    for row in scored_rows(with_rows):
        key = (row.get("id"), row.get("replicate"))
        control = without_index.get(key)
        if control is None:
            continue
        with_checks = {
            item.get("text"): item.get("passed")
            for item in row.get("expectations") or ()
            if isinstance(item, dict)
        }
        without_checks = {
            item.get("text"): item.get("passed")
            for item in control.get("expectations") or ()
            if isinstance(item, dict)
        }
        if with_checks and without_checks:
            for text, passed in without_checks.items():
                if passed and with_checks.get(text) is False:
                    regressions.append(
                        {
                            "id": row.get("id"),
                            "replicate": row.get("replicate"),
                            "check": text,
                        }
                    )
            continue
        if control.get("passed") and not row.get("passed"):
            regressions.append(
                {
                    "id": row.get("id"),
                    "replicate": row.get("replicate"),
                    "check": "case",
                }
            )
    return regressions


def invalid_skill_runs(rows):
    return [
        row
        for row in rows or ()
        if row.get("invalid")
        or (
            row.get("arm") == "with_skill"
            and row.get("kind") == "positive"
            and isinstance(row.get("audit"), dict)
            and row["audit"].get("skill_used") is False
        )
        or (
            isinstance(row.get("audit"), dict)
            and row["audit"].get("contaminated")
        )
    ]


def failed_audits(rows):
    failed = []
    for row in rows or ():
        audit = row.get("audit")
        if isinstance(audit, dict) and "passed" in audit and not audit.get("passed"):
            failed.append(row)
    return failed


def pass_count(rows):
    return sum(1 for row in scored_rows(rows) if row.get("passed"))


def per_case_losses(with_rows, without_rows):
    losses = []
    without_index = {}
    for row in scored_rows(without_rows):
        without_index.setdefault(row.get("id"), []).append(row)
    with_index = {}
    for row in scored_rows(with_rows):
        with_index.setdefault(row.get("id"), []).append(row)
    for case_id, controls in without_index.items():
        treated = with_index.get(case_id) or []
        if not treated:
            continue
        with_passes = sum(1 for row in treated if row.get("passed"))
        without_passes = sum(1 for row in controls if row.get("passed"))
        if with_passes < without_passes:
            losses.append(case_id)
    return losses


def with_positive_won(rows):
    positives = [
        row
        for row in scored_rows(rows)
        if row.get("kind") == "positive"
    ]
    return bool(positives) and all(row.get("passed") for row in positives)


def negative_control_ok(with_rows, without_rows):
    def rate(rows):
        selected = [row for row in scored_rows(rows) if row.get("kind") == "negative_control"]
        if not selected:
            return 1.0
        return sum(1 for row in selected if row.get("passed")) / float(len(selected))

    return rate(with_rows) >= rate(without_rows)


def apply_promote_rule(
    rule,
    replicates,
    with_rows,
    without_rows,
    stopped=False,
    partial=False,
):
    rule = resolve_rule(rule)
    reasons = []
    with_rates = replicate_pass_rates(with_rows, replicates)
    without_rates = replicate_pass_rates(without_rows, replicates)
    with_median = median_rate(with_rates)
    without_median = median_rate(without_rates)
    holdout_with = median_rate(
        replicate_pass_rates(
            [row for row in with_rows or () if row.get("split") == "holdout"],
            replicates,
        )
    )
    holdout_without = median_rate(
        replicate_pass_rates(
            [row for row in without_rows or () if row.get("split") == "holdout"],
            replicates,
        )
    )
    regressions = check_regressions(with_rows, without_rows)
    with_tokens = token_total(with_rows)
    without_tokens = token_total(without_rows)
    token_ratio = None
    if with_tokens is not None and without_tokens:
        token_ratio = with_tokens / float(without_tokens)
    counted = list(with_rows or ()) + list(without_rows or ())
    invalid = invalid_skill_runs(counted)
    audits_failed = failed_audits(counted)
    incomplete = [
        row
        for row in counted
        if row not in scored_rows([row]) and not row.get("invalid")
    ]
    with_passes = pass_count(with_rows)
    without_passes = pass_count(without_rows)
    case_losses = per_case_losses(with_rows, without_rows)
    verdict = "INCONCLUSIVE"
    if replicates < int(rule["min_replicates"]):
        reasons.append(
            "k=%s is below min_replicates %s" % (replicates, rule["min_replicates"])
        )
    elif stopped or partial:
        reasons.append("run is partial or stopped")
    elif invalid:
        reasons.append("a counted run is invalid")
    elif audits_failed:
        reasons.append("one or more counted audits failed")
    elif incomplete:
        reasons.append("one or more runs did not complete")
    elif with_tokens is None or without_tokens is None:
        reasons.append("token cost is missing")
    else:
        median_better = with_median > without_median
        holdout_ok = (not rule["require_holdout_not_worse"]) or (
            holdout_with > holdout_without
        )
        checks_ok = len(regressions) <= int(rule["max_check_regressions"])
        tokens_ok = token_ratio is None or token_ratio <= float(rule["max_token_ratio"])
        totals_ok = with_passes >= without_passes
        cases_ok = not case_losses
        positives_ok = with_positive_won(with_rows)
        controls_ok = negative_control_ok(with_rows, without_rows)
        if (
            (not rule["require_median_better"] or median_better)
            and holdout_ok
            and checks_ok
            and tokens_ok
            and totals_ok
            and cases_ok
            and positives_ok
            and controls_ok
        ):
            verdict = "PROMOTE"
        elif (
            with_median < without_median
            or not holdout_ok
            or not checks_ok
            or not tokens_ok
            or not totals_ok
            or not cases_ok
            or not positives_ok
            or not controls_ok
        ):
            verdict = "PRUNE"
            if with_median < without_median:
                reasons.append("skill median is worse than the plain arm")
            if not holdout_ok:
                reasons.append("holdout median is worse than the plain arm")
            if not checks_ok:
                reasons.append("deterministic-check regressions: %s" % len(regressions))
            if not tokens_ok:
                reasons.append("token cost is materially worse")
            if not totals_ok:
                reasons.append("skill has fewer total passes than the plain arm")
            if not cases_ok:
                reasons.append("per-case loss: %s" % ", ".join(case_losses))
            if not positives_ok:
                reasons.append("a with-skill positive case did not pass")
            if not controls_ok:
                reasons.append("negative control is worse than the plain arm")
        else:
            reasons.append("median is not better than the plain arm")
    return {
        "verdict": verdict,
        "promote_prune_passed": verdict == "PROMOTE",
        "reasons": reasons,
        "replicates": replicates,
        "rule": rule,
        "with_skill_median": with_median,
        "without_skill_median": without_median,
        "holdout_with_median": holdout_with,
        "holdout_without_median": holdout_without,
        "with_skill_rates": with_rates,
        "without_skill_rates": without_rates,
        "check_regressions": regressions,
        "with_skill_tokens": with_tokens,
        "without_skill_tokens": without_tokens,
        "token_ratio": token_ratio,
        "invalid_runs": len(invalid),
    }


def load_fixture(path):
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return apply_promote_rule(
        raw.get("promote_rule"),
        int(raw.get("replicates") or 0),
        raw.get("with_skill") or [],
        raw.get("without_skill") or [],
        stopped=bool(raw.get("stopped")),
        partial=bool(raw.get("partial")),
    )


def main(argv):
    if len(argv) != 2:
        print("usage: scripts/tier2_verdict.py <fixture.json>", file=sys.stderr)
        return 1
    result = load_fixture(argv[1])
    print("verdict: %s" % result["verdict"])
    print("promote_prune_passed: %s" % ("true" if result["promote_prune_passed"] else "false"))
    if result["reasons"]:
        print("reasons: %s" % "; ".join(result["reasons"]))
    print(
        "median: with_skill %.3f without_skill %.3f"
        % (result["with_skill_median"], result["without_skill_median"])
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
