#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path


HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
FENCE_RE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
CHANGE_KINDS = ("addition", "rewrite", "removal")
COMPARE_ARMS = ("arm_a", "arm_b")


@dataclass(frozen=True)
class SkillTree:
    label: str
    path: str


@dataclass(frozen=True)
class ComparePlan:
    mode: str
    change: str
    candidate: SkillTree
    baseline: SkillTree
    scratch: tuple
    baseline_ref: str
    ablate: str


def hmod():
    loaded = sys.modules.get("run_tier2")
    if loaded is not None:
        return loaded
    main = sys.modules.get("__main__")
    if main is not None and hasattr(main, "SpecError") and hasattr(main, "ROOT"):
        return main
    import run_tier2

    return run_tier2


def git(args, cwd, check=True):
    proc = subprocess.run(
        ["git", "-C", str(cwd)] + list(args),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise hmod().SpecError(detail or "git %s failed" % " ".join(args))
    return proc


def resolve_commit(root, ref):
    proc = git(["rev-parse", "--verify", "--quiet", "%s^{commit}" % ref], root, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise hmod().SpecError("git ref does not exist: %s" % ref)
    return proc.stdout.strip()


def skill_path_at_ref(root, ref, skill_name):
    matches = []
    proc = git(["ls-tree", "-d", "--name-only", "%s:skills" % ref], root, check=False)
    if proc.returncode != 0:
        raise hmod().SpecError("skill %s does not exist at %s" % (skill_name, ref))
    for bucket in proc.stdout.splitlines():
        bucket = bucket.strip()
        if not bucket:
            continue
        listed = git(
            ["ls-tree", "--name-only", "%s:skills/%s/%s" % (ref, bucket, skill_name)],
            root,
            check=False,
        )
        if listed.returncode == 0 and "SKILL.md" in listed.stdout.splitlines():
            matches.append("skills/%s/%s" % (bucket, skill_name))
    if not matches:
        raise hmod().SpecError("skill %s does not exist at %s" % (skill_name, ref))
    if len(matches) > 1:
        raise hmod().SpecError(
            "skill %s is in more than one bucket at %s: %s"
            % (skill_name, ref, ", ".join(matches))
        )
    return matches[0]


def extract_skill_at_ref(root, ref, skill_name, dest):
    commit = resolve_commit(root, ref)
    skill_path = skill_path_at_ref(root, commit, skill_name)
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(
        ["git", "-C", str(root), "archive", "--format=tar", commit, skill_path],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or b"").decode("utf-8", "replace").strip()
        raise hmod().SpecError(detail or "could not read skill %s at %s" % (skill_name, ref))
    with tarfile.open(fileobj=BytesIO(proc.stdout), mode="r:") as archive:
        try:
            archive.extractall(dest.parent, filter="data")
        except TypeError:
            archive.extractall(dest.parent)
    extracted = dest.parent / skill_path
    if extracted.resolve() != dest.resolve():
        if dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(extracted), str(dest))
        leftover = dest.parent / "skills"
        if leftover.exists():
            shutil.rmtree(leftover, ignore_errors=True)
    if not (dest / "SKILL.md").is_file():
        raise hmod().SpecError("skill %s does not exist at %s" % (skill_name, ref))
    return dest


def copy_working_skill(root, skill_path, dest):
    src = Path(root) / skill_path
    dest = Path(dest)
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dest)
    return dest


def text_files(skill_dir):
    skill_dir = Path(skill_dir)
    files = []
    for path in sorted(skill_dir.rglob("*")):
        if path.is_file() and not path.is_symlink():
            files.append(path)
    return files


def fenced_lines(lines):
    fenced = [False] * len(lines)
    fence = None
    for index, line in enumerate(lines):
        raw = line.rstrip("\n")
        match = FENCE_RE.match(raw)
        if fence is None:
            if match:
                fence = (match.group(2)[0], len(match.group(2)))
                fenced[index] = True
            continue
        fenced[index] = True
        if (
            match
            and match.group(2)[0] == fence[0]
            and len(match.group(2)) >= fence[1]
            and not match.group(3).strip()
        ):
            fence = None
    return fenced


def heading_matches(skill_dir, needle):
    title = needle.lstrip("#").strip()
    hits = []
    for path in text_files(skill_dir):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError):
            continue
        fenced = fenced_lines(lines)
        for index, line in enumerate(lines):
            if fenced[index]:
                continue
            match = HEADING_RE.match(line)
            if match and match.group(2).strip() == title:
                hits.append((path, index, len(match.group(1))))
            elif line.strip() == needle.strip() and needle.strip().startswith("#"):
                hashes = len(line) - len(line.lstrip("#"))
                hits.append((path, index, hashes))
    return hits


def exact_matches(skill_dir, needle):
    hits = []
    for path in text_files(skill_dir):
        try:
            blob = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        start = 0
        while True:
            found = blob.find(needle, start)
            if found < 0:
                break
            hits.append((path, found))
            start = found + max(len(needle), 1)
    return hits


def drop_heading_section(path, line_index, level):
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    fenced = fenced_lines(lines)
    end = len(lines)
    for index in range(line_index + 1, len(lines)):
        if fenced[index]:
            continue
        match = HEADING_RE.match(lines[index].rstrip("\n"))
        if match and len(match.group(1)) <= level:
            end = index
            break
    kept = lines[:line_index] + lines[end:]
    path.write_text("".join(kept), encoding="utf-8")


def ablate_skill(skill_dir, needle):
    if not needle or not needle.strip():
        raise hmod().SpecError("--ablate needs a heading or exact text")
    headings = heading_matches(skill_dir, needle)
    if len(headings) > 1:
        raise hmod().SpecError("ablate match is ambiguous: %s" % needle)
    if len(headings) == 1:
        path, index, level = headings[0]
        drop_heading_section(path, index, level)
        return
    hits = exact_matches(skill_dir, needle)
    if not hits:
        raise hmod().SpecError("ablate match is missing: %s" % needle)
    if len(hits) > 1:
        raise hmod().SpecError("ablate match is ambiguous: %s" % needle)
    path, offset = hits[0]
    blob = path.read_text(encoding="utf-8")
    path.write_text(blob[:offset] + blob[offset + len(needle) :], encoding="utf-8")


def committed_case_ids(spec, round_cases=None):
    ids = []
    rule = spec.promote_rule if isinstance(spec.promote_rule, dict) else {}
    for case_id in rule.get("cases") or ():
        if case_id not in ids:
            ids.append(case_id)
    for case_id in round_cases or ():
        if case_id not in ids:
            ids.append(case_id)
    return ids


def selection_is_complete(spec, chosen_ids, round_cases=None):
    chosen = set(chosen_ids)
    if chosen == {case.id for case in spec.cases}:
        return True
    committed = set(committed_case_ids(spec, round_cases))
    return bool(committed) and chosen == committed


def select_cases(spec, case_ids, round_cases=None):
    if not case_ids:
        return spec, False
    known = {case.id: case for case in spec.cases}
    missing = [case_id for case_id in case_ids if case_id not in known]
    if missing:
        raise hmod().SpecError("unknown case id: %s" % ", ".join(missing))
    chosen = []
    seen = set()
    for case_id in case_ids:
        if case_id in seen:
            continue
        seen.add(case_id)
        chosen.append(known[case_id])
    partial = not selection_is_complete(spec, [case.id for case in chosen], round_cases)
    filtered = hmod().Spec(
        skill_name=spec.skill_name,
        skill_path=spec.skill_path,
        promote_prune_rule=spec.promote_prune_rule,
        replicates=spec.replicates,
        cases=tuple(chosen),
        path=spec.path,
        promote_rule=spec.promote_rule,
    )
    return filtered, partial


def load_round(evals_dir, name):
    path = Path(evals_dir) / "rounds" / ("%s.json" % name)
    if not path.is_file():
        raise hmod().SpecError("unknown round %s" % name)
    raw = json.loads(path.read_text(encoding="utf-8"))
    skills = raw.get("skills")
    if not isinstance(skills, list) or not skills:
        raise hmod().SpecError("round %s needs a skills list" % name)
    return raw


def planned_runs(specs, quick, arms, full=False, replicates=None):
    total = 0
    h = hmod()
    for spec in specs:
        total += len(spec.cases) * h.replicates_for(spec, quick, full, replicates) * len(arms)
    return total


def pass_count(rows, split=None):
    selected = [
        row
        for row in rows
        if (split is None or row["split"] == split) and not hmod().run_not_completed(row)
    ]
    return sum(1 for row in selected if row["passed"]), len(selected)


def case_counts(rows):
    counts = {}
    for row in rows:
        bucket = counts.setdefault(
            row["id"],
            {"passed": 0, "total": 0, "not_completed": 0, "split": row["split"]},
        )
        if hmod().run_not_completed(row):
            bucket["not_completed"] += 1
            continue
        bucket["total"] += 1
        if row["passed"]:
            bucket["passed"] += 1
    return counts


def compare_verdict(change, candidate_rows, baseline_rows, partial, stopped):
    cand_pass, cand_total = pass_count(candidate_rows)
    base_pass, base_total = pass_count(baseline_rows)
    cand_hold, cand_hold_total = pass_count(candidate_rows, split="holdout")
    base_hold, base_hold_total = pass_count(baseline_rows, split="holdout")
    failed_rows = list(candidate_rows) + list(baseline_rows)
    incomplete = hmod().incomplete_runs(failed_rows)
    full = (
        cand_total > 0
        and base_total > 0
        and cand_pass == cand_total
        and base_pass == base_total
    )
    if incomplete:
        verdict = "inconclusive"
        kept = False
    elif full:
        verdict = "no measurable difference"
        kept = change == "removal"
    elif change in ("addition", "rewrite"):
        kept = cand_pass > base_pass and cand_hold >= base_hold
        verdict = "keep" if kept else "reject"
    elif change == "removal":
        kept = cand_pass >= base_pass and cand_hold >= base_hold
        verdict = "keep" if kept else "reject"
    else:
        raise hmod().SpecError("unknown change type: %s" % change)
    if partial or stopped:
        kept = False
    return {
        "verdict": verdict,
        "kept": kept,
        "full_marks": full,
        "candidate_passed": cand_pass,
        "candidate_total": cand_total,
        "baseline_passed": base_pass,
        "baseline_total": base_total,
        "candidate_holdout_passed": cand_hold,
        "candidate_holdout_total": cand_hold_total,
        "baseline_holdout_passed": base_hold,
        "baseline_holdout_total": base_hold_total,
        "partial": partial,
        "stopped": stopped,
        "failed_rows": failed_rows,
    }


def artifact_dir(skill_dir, case_id, replicate, arm):
    return Path(skill_dir) / "artifacts" / ("%s-r%s-%s" % (case_id, replicate, arm))


def save_arm_artifacts(skill_dir, case, replicate, arm, fixture, before, after, result):
    dest = artifact_dir(skill_dir, case.id, replicate, arm)
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    fixture_dest = dest / "fixture"
    shutil.copytree(fixture, fixture_dest, symlinks=True)
    hmod().write_json(
        dest / "meta.json",
        {
            "id": case.id,
            "replicate": replicate,
            "arm": arm,
            "before": before,
            "after": after,
            "runner_exit": result.exit_code,
            "timed_out": result.timed_out,
            "capped": result.capped,
            "metering_error": result.metering_error,
            "turn_limited": result.turn_limited,
            "text": result.text,
            "tool_calls": list(result.tool_calls),
            "usage": result.usage,
        },
    )
    hmod().write_text(dest / "output.txt", result.text)
    hmod().write_token_samples(dest / "token-samples.json", result.token_samples)
    return dest


def load_arm_artifacts(skill_dir, case_id, replicate, arm):
    dest = artifact_dir(skill_dir, case_id, replicate, arm)
    meta_path = dest / "meta.json"
    fixture = dest / "fixture"
    if not meta_path.is_file():
        raise hmod().SpecError(
            "regrade needs saved fixture state and transcripts at %s" % dest
        )
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if not fixture.is_dir():
        raise hmod().SpecError("regrade needs saved fixture state at %s" % fixture)
    return dest, meta, fixture


def write_run_meta(skill_dir, payload):
    hmod().write_json(Path(skill_dir) / "run.json", payload)


def arm_sources(plan):
    return {"arm_a": plan.candidate, "arm_b": plan.baseline}


def invoked_compare_prompt(spec, case):
    if case.kind == "positive":
        return "/%s\n\n%s" % (spec.skill_name, case.prompt)
    return case.prompt


def prepare_compare_arm(h, spec, case, skill_src):
    root = h.make_temp(case.workdir_slug + ".")
    fixture = os.path.join(root, case.workdir_slug)
    home = h.make_temp("armhome.")
    h.FIXTURES[spec.skill_name][case.workdir_slug](fixture)
    dest = Path(home) / ".agents" / "skills" / spec.skill_name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(skill_src, dest)
    h.hide_bundled_skills(home, spec.skill_name, "with_skill")
    h.install_preview_check(home)
    leak = (
        h.FORBIDDEN_RE.search(fixture)
        or h.FORBIDDEN_RE.search(home)
        or h.FORBIDDEN_RE.search(case.prompt)
    )
    if leak:
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(home, ignore_errors=True)
        raise h.SpecError(
            "forbidden word %s leaked into prompt or workdir path" % leak.group(0).lower()
        )
    return root, fixture, home


def audit_compare(
    h, spec, case, fixture, home, transcript, sibling_paths, tool_calls, token_samples=None
):
    return h.audit_run(
        spec,
        case,
        "with_skill",
        fixture,
        home,
        invoked_compare_prompt(spec, case),
        transcript,
        sibling_paths,
        tool_calls,
        token_samples=token_samples,
    )


def write_compare_results(
    skill_dir,
    spec,
    plan,
    k,
    quick,
    grading_rows,
    judge_rows,
    duration,
    stopped,
    partial,
):
    h = hmod()
    candidate_rows = [row for row in grading_rows if row["arm"] == "arm_a"]
    baseline_rows = [row for row in grading_rows if row["arm"] == "arm_b"]
    verdict = compare_verdict(plan.change, candidate_rows, baseline_rows, partial, stopped)
    arms = {
        "arm_a": h.summarize_rates(h.replicate_rates(candidate_rows, k)),
        "arm_b": h.summarize_rates(h.replicate_rates(baseline_rows, k)),
    }
    splits = {}
    for split in ("train", "holdout"):
        cand_split = h.summarize_rates(h.replicate_rates(candidate_rows, k, split=split))
        base_split = h.summarize_rates(h.replicate_rates(baseline_rows, k, split=split))
        splits[split] = {
            "arm_a": cand_split,
            "arm_b": base_split,
            "delta": cand_split["pass_rate_mean"] - base_split["pass_rate_mean"],
        }
    usage = h.sum_usage(grading_rows)
    smoke = k == 1
    benchmark = {
        "skill_name": spec.skill_name,
        "promote_prune_rule": spec.promote_prune_rule,
        "replicates": k,
        "quick": quick,
        "duration_s": duration,
        "mode": plan.mode,
        "change": plan.change,
        "arms": arms,
        "arm_map": {"arm_a": plan.candidate.label, "arm_b": plan.baseline.label},
        "splits": splits,
        "case_counts": {
            "arm_a": case_counts(candidate_rows),
            "arm_b": case_counts(baseline_rows),
        },
        "verdict": verdict["verdict"],
        "promote_prune_passed": verdict["kept"],
        "partial": partial,
        "smoke_check": smoke,
        "judge": judge_rows,
        "stopped": stopped,
        "runs": len(grading_rows),
        "scoreboard": {
            "arm_a": {
                "passed": verdict["candidate_passed"],
                "total": verdict["candidate_total"],
            },
            "arm_b": {
                "passed": verdict["baseline_passed"],
                "total": verdict["baseline_total"],
            },
        },
        "holdout": {
            "arm_a": {
                "passed": verdict["candidate_holdout_passed"],
                "total": verdict["candidate_holdout_total"],
            },
            "arm_b": {
                "passed": verdict["baseline_holdout_passed"],
                "total": verdict["baseline_holdout_total"],
            },
        },
    }
    if usage:
        benchmark["usage"] = usage
    grading = {
        "skill_name": spec.skill_name,
        "replicates": k,
        "cases": grading_rows,
    }
    h.write_json(Path(skill_dir) / "grading.json", grading)
    h.write_json(Path(skill_dir) / "benchmark.json", benchmark)
    return verdict


def action_line(plan, verdict):
    if plan.change == "removal":
        subject = 'removal of "%s"' % (plan.ablate or "skill text")
    else:
        subject = "%s vs %s" % (plan.change, plan.baseline_ref or "baseline")
    if verdict["verdict"] == "inconclusive":
        arm_map = {"arm_a": plan.candidate.label, "arm_b": plan.baseline.label}
        action = hmod().incomplete_action(verdict.get("failed_rows") or [], arm_map)
        return "%s: %s" % (subject, action or "inconclusive; rerun the failed runs")
    if plan.change == "removal":
        if verdict["verdict"] == "no measurable difference":
            action = "safe to remove; these cases can't detect a difference"
        elif verdict["kept"]:
            action = "safe to remove"
        else:
            action = "revert"
    else:
        if verdict["verdict"] == "no measurable difference":
            action = "no measurable difference"
        elif verdict["kept"]:
            action = "keep"
        else:
            action = "revert"
    return "%s: %s" % (subject, action)


def compare_exit(verdict, failed, stopped, partial):
    if stopped:
        print("error: tier 2 evals stopped at max-runs", file=sys.stderr)
        return 2
    if verdict.get("verdict") == "inconclusive":
        print("error: version comparison inconclusive", file=sys.stderr)
        return 1
    if failed:
        print("error: tier 2 evals failed", file=sys.stderr)
        return 1
    if partial:
        print("error: partial run cannot produce a passing promote verdict", file=sys.stderr)
        return 1
    if verdict["kept"]:
        if verdict["verdict"] == "no measurable difference":
            print("ok: no measurable difference")
        else:
            print("ok: version comparison kept")
        return 0
    if verdict["verdict"] == "no measurable difference":
        print("error: no measurable difference", file=sys.stderr)
        return 1
    print("error: version comparison rejected", file=sys.stderr)
    return 1


def print_case_counts(plan, candidate_rows, baseline_rows):
    cand = case_counts(candidate_rows)
    base = case_counts(baseline_rows)
    for case_id in cand:
        left = cand[case_id]
        right = base.get(case_id, {"passed": 0, "total": 0})
        print(
            "case %s: %s %s/%s  %s %s/%s"
            % (
                case_id,
                plan.candidate.label,
                left["passed"],
                left["total"],
                plan.baseline.label,
                right["passed"],
                right["total"],
            )
        )


def judge_compare_pair(h, judge_cmd, left_output, right_output, skill_name=None, seed=None):
    if seed is None:
        seed = int.from_bytes(os.urandom(4), "big")
    rng = __import__("random").Random(seed)
    a_left_first = bool(rng.getrandbits(1))
    a_clean = {"output": h.strip_for_judge(left_output, skill_name)}
    b_clean = {"output": h.strip_for_judge(right_output, skill_name)}

    def one_pass(a_on_left):
        left = a_clean if a_on_left else b_clean
        right = b_clean if a_on_left else a_clean
        raw = h.invoke_judge(judge_cmd, {"left": left, "right": right})
        if a_on_left:
            mapped = {"left": "arm_a", "right": "arm_b", "tie": "tie"}[raw["winner"]]
        else:
            mapped = {"left": "arm_b", "right": "arm_a", "tie": "tie"}[raw["winner"]]
        return {
            "with_on": "left" if a_on_left else "right",
            "winner": raw["winner"],
            "mapped": mapped,
            "reason": raw["reason"],
        }

    first = one_pass(a_left_first)
    second = one_pass(not a_left_first)
    agreed = first["mapped"] == second["mapped"]
    winner = first["mapped"] if agreed else "tie"
    return {
        "seed": seed,
        "passes": [first, second],
        "agreed": agreed,
        "winner": winner,
    }


def build_plan(h, spec, args):
    scratch = []
    candidate_dir = h.make_temp("skill-a.")
    baseline_dir = h.make_temp("skill-b.")
    scratch.extend([candidate_dir, baseline_dir])
    if args.baseline_ref:
        copy_working_skill(h.ROOT, spec.skill_path, Path(candidate_dir) / spec.skill_name)
        candidate = SkillTree("working-tree", str(Path(candidate_dir) / spec.skill_name))
        extract_skill_at_ref(
            h.ROOT, args.baseline_ref, spec.skill_name, Path(baseline_dir) / spec.skill_name
        )
        baseline = SkillTree("baseline", str(Path(baseline_dir) / spec.skill_name))
        mode = "baseline-ref"
        ablate = ""
        ref = args.baseline_ref
    else:
        copy_working_skill(h.ROOT, spec.skill_path, Path(candidate_dir) / spec.skill_name)
        ablate_skill(Path(candidate_dir) / spec.skill_name, args.ablate)
        candidate = SkillTree("ablated", str(Path(candidate_dir) / spec.skill_name))
        copy_working_skill(h.ROOT, spec.skill_path, Path(baseline_dir) / spec.skill_name)
        baseline = SkillTree("working-tree", str(Path(baseline_dir) / spec.skill_name))
        mode = "ablate"
        ablate = args.ablate
        ref = ""
    return ComparePlan(
        mode=mode,
        change=args.change,
        candidate=candidate,
        baseline=baseline,
        scratch=tuple(scratch),
        baseline_ref=ref,
        ablate=ablate,
    )


def cleanup_plan(plan):
    for path in plan.scratch:
        shutil.rmtree(path, ignore_errors=True)


def run_compare_dry(
    h,
    spec,
    plan,
    runner_cmd,
    quick,
    full=False,
    replicates=None,
    token_cap=None,
    max_total_tokens=None,
):
    runner = h.runner_with_limits(
        h.resolve_runner(dry_run=True, runner_cmd=runner_cmd), spec
    )
    sources = arm_sources(plan)
    print("skill: %s" % spec.skill_name)
    k = h.replicates_for(spec, quick, full, replicates)
    planned = planned_runs([spec], quick, COMPARE_ARMS, full, replicates)
    print("runs per arm: %s" % k)
    print("replicates: %s" % k)
    print("planned runs: %s" % planned)
    caps, projected, maxima = h.planned_token_budget(
        [spec], quick, COMPARE_ARMS, full, replicates, token_cap
    )
    total_cap = h.max_total_tokens_value(max_total_tokens)
    h.refuse_if_budget_short(projected, total_cap)
    print("planned token budget: %s" % projected)
    print("total budget: %s" % ("none" if total_cap is None else total_cap))
    h.print_historical_token_maxima([spec], caps, maxima)
    print("mode: %s" % plan.mode)
    print("change: %s" % plan.change)
    for case in spec.cases:
        for arm in COMPARE_ARMS:
            root = None
            home = None
            try:
                root, fixture, home = prepare_compare_arm(
                    h, spec, case, sources[arm].path
                )
                preview_port = h.tier2_sandbox.pick_preview_port()
                prompt = h.attach_preview(
                    spec, invoked_compare_prompt(spec, case), preview_port
                )
                print("case: %s" % case.id)
                print("arm: %s" % arm)
                print("cwd: %s" % fixture)
                print("HOME: %s" % home)
                print("preview: %s" % preview_port)
                print("command: %s" % h.format_command(runner, prompt))
            finally:
                if root:
                    shutil.rmtree(root, ignore_errors=True)
                if home:
                    shutil.rmtree(home, ignore_errors=True)
    print("ok: tier 2 dry-run")
    return 0


def run_compare_live(h, spec, plan, args, partial):
    runner = h.runner_with_limits(
        h.resolve_runner(dry_run=False, runner_cmd=args.runner_cmd), spec
    )
    run = h.run_id()
    out_root = h.ROOT / ".scratch" / "eval-results" / run
    skill_dir = out_root / spec.skill_name
    transcript_dir = skill_dir / "transcripts"
    skill_dir.mkdir(parents=True, exist_ok=True)
    transcript_dir.mkdir(parents=True, exist_ok=True)
    write_run_meta(
        skill_dir,
        {
            "skill_name": spec.skill_name,
            "mode": plan.mode,
            "change": plan.change,
            "baseline_ref": plan.baseline_ref,
            "ablate": plan.ablate,
            "partial": partial,
            "cases": [case.id for case in spec.cases],
            "arm_map": {"arm_a": plan.candidate.label, "arm_b": plan.baseline.label},
            "replicates": h.replicates_for(
                spec, args.quick, getattr(args, "full", False), getattr(args, "replicates", None)
            ),
        },
    )
    print("run-id: %s" % run)
    print("skill: %s" % spec.skill_name)
    started = time.monotonic()
    k = h.replicates_for(
        spec, args.quick, getattr(args, "full", False), getattr(args, "replicates", None)
    )
    budget = h.Budget(args.max_runs)
    token_budget = h.TokenBudget(h.max_total_tokens_value(getattr(args, "max_total_tokens", None)))
    planned = planned_runs(
        [spec],
        args.quick,
        COMPARE_ARMS,
        getattr(args, "full", False),
        getattr(args, "replicates", None),
    )
    caps, projected, _maxima = h.planned_token_budget(
        [spec],
        args.quick,
        COMPARE_ARMS,
        getattr(args, "full", False),
        getattr(args, "replicates", None),
        getattr(args, "token_cap", None),
    )
    h.refuse_if_budget_short(projected, token_budget.total)
    stopped = False
    failed = False
    grading_rows = []
    sibling_paths = []
    pending_outputs = {}
    sources = arm_sources(plan)
    for case in spec.cases:
        if stopped:
            break
        for replicate in range(1, k + 1):
            if stopped:
                break
            pair_outputs = {}
            for arm in COMPARE_ARMS:
                if not budget.take():
                    stopped = True
                    print("stopped: max-runs %s" % args.max_runs)
                    break
                root = None
                home = None
                try:
                    root, fixture, home = prepare_compare_arm(
                        h, spec, case, sources[arm].path
                    )
                    sibling_paths.extend([root, fixture, home])
                    before = h.snapshot_tree(fixture)
                    preview_port = h.tier2_sandbox.pick_preview_port()
                    prompt = h.attach_preview(
                        spec, invoked_compare_prompt(spec, case), preview_port
                    )
                    live_token_cap = caps[(spec.skill_name, case.id)]
                    result = h.invoke_runner(
                        h.runner_with_limits(runner, spec, live_token_cap),
                        fixture,
                        home,
                        prompt,
                        args.timeout,
                        preview_port=preview_port,
                        token_cap=live_token_cap,
                        max_total_tokens=token_budget.total,
                        tokens_used=token_budget.used,
                    )
                    token_budget.add(result.tokens)
                    after = h.snapshot_tree(fixture)
                    transcript = result.stdout + result.stderr
                    others = [
                        path
                        for path in sibling_paths
                        if path not in (root, fixture, home)
                    ]
                    audit = audit_compare(
                        h,
                        spec,
                        case,
                        fixture,
                        home,
                        transcript,
                        others,
                        result.tool_calls,
                        token_samples=result.token_samples,
                    )
                    skill_unused = case.kind == "positive" and not audit.get("skill_used")
                    expectations = h.grade_assertions(
                        case,
                        result.text,
                        fixture,
                        before,
                        after,
                        result.tool_calls,
                        transcript,
                    )
                    passed = (
                        result.exit_code == 0
                        and not result.timed_out
                        and not result.capped
                        and not result.metering_error
                        and not result.turn_limited
                        and audit["passed"]
                        and not skill_unused
                        and all(item["passed"] for item in expectations)
                    )
                    if (
                        result.exit_code != 0
                        or result.timed_out
                        or result.capped
                        or result.metering_error
                        or result.turn_limited
                        or not audit["passed"]
                    ):
                        failed = True
                    transcript_name = "%s-r%s-%s.txt" % (case.id, replicate, arm)
                    h.write_text(
                        transcript_dir / transcript_name,
                        "exit: %s\ntimeout: %s\n\nstdout:\n%s\nstderr:\n%s\n"
                        % (
                            result.exit_code,
                            "true" if result.timed_out else "false",
                            result.stdout,
                            result.stderr,
                        ),
                    )
                    save_arm_artifacts(
                        skill_dir, case, replicate, arm, fixture, before, after, result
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
                        "invalid": skill_unused,
                        "expectations": expectations,
                        "audit": audit,
                        "transcript": "transcripts/%s" % transcript_name,
                    }
                    if result.usage:
                        row["usage"] = result.usage
                    grading_rows.append(row)
                    pair_outputs[arm] = result.text
                    write_compare_results(
                        skill_dir,
                        spec,
                        plan,
                        k,
                        args.quick,
                        grading_rows,
                        [],
                        time.monotonic() - started,
                        stopped,
                        partial,
                    )
                    label = "pass" if passed else "fail"
                    print("case %s r%s %s: %s" % (case.id, replicate, arm, label))
                    if result.timed_out:
                        print("  runner timed out after %s s" % args.timeout)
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
    if args.judge_cmd:
        for case in spec.cases:
            for replicate in range(1, k + 1):
                pair = pending_outputs.get((case.id, replicate))
                if not pair:
                    continue
                outcome = judge_compare_pair(
                    h,
                    args.judge_cmd,
                    pair.get("arm_a", ""),
                    pair.get("arm_b", ""),
                    spec.skill_name,
                )
                outcome["id"] = case.id
                outcome["replicate"] = replicate
                judge_rows.append(outcome)
                for row in grading_rows:
                    if row["id"] == case.id and row["replicate"] == replicate:
                        row["judge"] = outcome
    duration = time.monotonic() - started
    verdict = write_compare_results(
        skill_dir,
        spec,
        plan,
        k,
        args.quick,
        grading_rows,
        judge_rows,
        duration,
        stopped,
        partial,
    )
    candidate_rows = [row for row in grading_rows if row["arm"] == "arm_a"]
    baseline_rows = [row for row in grading_rows if row["arm"] == "arm_b"]
    print("results: %s" % skill_dir)
    print("mode: %s" % plan.mode)
    print("change: %s" % plan.change)
    if partial:
        print("partial: true")
    if k == 1:
        print("smoke check: k=1 is not proof")
    print(
        "scoreboard: %s %s/%s  %s %s/%s"
        % (
            plan.candidate.label,
            verdict["candidate_passed"],
            verdict["candidate_total"],
            plan.baseline.label,
            verdict["baseline_passed"],
            verdict["baseline_total"],
        )
    )
    print(
        "holdout: %s %s/%s  %s %s/%s"
        % (
            plan.candidate.label,
            verdict["candidate_holdout_passed"],
            verdict["candidate_holdout_total"],
            plan.baseline.label,
            verdict["baseline_holdout_passed"],
            verdict["baseline_holdout_total"],
        )
    )
    print_case_counts(plan, candidate_rows, baseline_rows)
    print("verdict: %s" % verdict["verdict"])
    print("action: %s" % action_line(plan, verdict))
    print("promote_prune_passed: %s" % ("true" if verdict["kept"] else "false"))
    print("results: %s" % out_root)
    write_run_meta(
        skill_dir,
        {
            "skill_name": spec.skill_name,
            "mode": plan.mode,
            "change": plan.change,
            "baseline_ref": plan.baseline_ref,
            "ablate": plan.ablate,
            "partial": partial,
            "stopped": stopped,
            "cases": [case.id for case in spec.cases],
            "arm_map": {"arm_a": plan.candidate.label, "arm_b": plan.baseline.label},
            "replicates": k,
        },
    )
    return compare_exit(verdict, failed, stopped, partial)


def find_regrade_skill_dir(path, skill_name):
    path = Path(path)
    if (path / "run.json").is_file() or (path / "grading.json").is_file():
        return path
    if skill_name and (path / skill_name / "grading.json").is_file():
        return path / skill_name
    children = [child for child in path.iterdir() if child.is_dir()] if path.is_dir() else []
    skill_dirs = [child for child in children if (child / "grading.json").is_file()]
    if len(skill_dirs) == 1:
        return skill_dirs[0]
    raise hmod().SpecError("regrade needs a results directory with grading.json")


def resolve_transcript(skill_dir, row):
    raw = row.get("transcript") or ""
    if not raw:
        raise hmod().SpecError("regrade needs a saved transcript path")
    path = Path(raw)
    if not path.is_absolute():
        path = Path(skill_dir) / path
    elif not path.is_file():
        path = Path(skill_dir) / "transcripts" / Path(raw).name
    if not path.is_file():
        raise hmod().SpecError("regrade needs saved transcript at %s" % path)
    return path


def regrade_row(h, spec, case, skill_dir, row):
    dest, meta, fixture = load_arm_artifacts(
        skill_dir, case.id, row["replicate"], row["arm"]
    )
    transcript_path = resolve_transcript(skill_dir, row)
    transcript = transcript_path.read_text(encoding="utf-8")
    text = meta.get("text")
    if text is None:
        output_path = dest / "output.txt"
        if not output_path.is_file():
            raise h.SpecError("regrade needs saved output at %s" % output_path)
        text = output_path.read_text(encoding="utf-8")
    tool_calls = tuple(meta.get("tool_calls") or ())
    before = meta.get("before")
    after = meta.get("after")
    if before is None or after is None:
        raise h.SpecError("regrade needs saved fixture snapshots at %s" % dest)
    expectations = h.grade_assertions(
        case, text, str(fixture), before, after, tool_calls, transcript
    )
    runner_exit = meta.get("runner_exit", row.get("runner_exit", 1))
    timed_out = bool(meta.get("timed_out", row.get("timed_out")))
    capped = bool(meta.get("capped", row.get("capped")))
    metering_error = bool(meta.get("metering_error", row.get("metering_error")))
    turn_limited = bool(meta.get("turn_limited", row.get("turn_limited")))
    samples_path = dest / "token-samples.json"
    token_samples = ()
    if samples_path.is_file():
        saved_samples = json.loads(samples_path.read_text(encoding="utf-8"))
        token_samples = tuple(saved_samples.get("samples") or ())
    audit = dict(row.get("audit") or {"passed": True, "reasons": []})
    prompt = h.invoked_prompt(spec, case, row.get("arm") or "with_skill")
    used = h.skill_used(spec, tool_calls, transcript, token_samples, prompt=prompt)
    skill_unused = (
        (row.get("arm") or "with_skill") == "with_skill"
        and case.kind == "positive"
        and not used
    )
    contaminated = (
        (row.get("arm") or "with_skill") == "without_skill"
        and h.skill_exposed(spec, transcript, tool_calls, token_samples)
    )
    if skill_unused:
        audit["passed"] = False
        audit["skill_used"] = False
        reasons = list(audit.get("reasons") or [])
        if "treatment did not open the skill" not in reasons:
            reasons.append("treatment did not open the skill")
        audit["reasons"] = reasons
    if contaminated:
        audit["passed"] = False
        audit["skill_used"] = False
        audit["contaminated"] = True
        reasons = list(audit.get("reasons") or [])
        if "plain arm read the skill under test" not in reasons:
            reasons.append("plain arm read the skill under test")
        audit["reasons"] = reasons
    completed = (
        runner_exit == 0
        and not timed_out
        and not capped
        and not metering_error
        and not turn_limited
    )
    passed = (
        completed
        and audit.get("passed", True)
        and not skill_unused
        and not contaminated
        and all(item["passed"] for item in expectations)
    )
    updated = dict(row)
    updated["passed"] = passed
    updated["completed"] = completed
    updated["invalid"] = skill_unused or contaminated
    updated["contaminated"] = contaminated
    updated["audit"] = audit
    updated["expectations"] = expectations
    updated["runner_exit"] = runner_exit
    updated["timed_out"] = timed_out
    updated["capped"] = capped
    updated["metering_error"] = metering_error
    updated["turn_limited"] = turn_limited
    updated["transcript"] = str(Path("transcripts") / transcript_path.name)
    return updated


def regrade_output_dir(skill_dir):
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    dest = Path(skill_dir) / "regrades" / stamp
    suffix = 1
    while dest.exists():
        dest = Path(skill_dir) / "regrades" / ("%s-%s" % (stamp, suffix))
        suffix += 1
    dest.mkdir(parents=True, exist_ok=False)
    return dest


def run_regrade(h, args):
    skill_dir = find_regrade_skill_dir(args.regrade, args.skill)
    grading_path = skill_dir / "grading.json"
    benchmark_path = skill_dir / "benchmark.json"
    if not grading_path.is_file():
        raise h.SpecError("regrade needs grading.json at %s" % grading_path)
    grading = json.loads(grading_path.read_text(encoding="utf-8"))
    benchmark = {}
    if benchmark_path.is_file():
        benchmark = json.loads(benchmark_path.read_text(encoding="utf-8"))
    run_meta = {}
    run_path = skill_dir / "run.json"
    if run_path.is_file():
        run_meta = json.loads(run_path.read_text(encoding="utf-8"))
    skill_name = args.skill or run_meta.get("skill_name") or grading.get("skill_name")
    if not skill_name:
        raise h.SpecError("regrade needs --skill or a saved skill_name")
    spec = h.load_skill_spec(args.evals_dir, skill_name, allow_quick=True)
    filtered = False
    if args.case:
        spec, filtered = select_cases(spec, args.case)
    cases = {case.id: case for case in spec.cases}
    rows = []
    for row in grading.get("cases") or []:
        case = cases.get(row.get("id"))
        if case is None:
            if args.case:
                continue
            raise h.SpecError("regrade case %s is missing from the current spec" % row.get("id"))
        if getattr(args, "arm", None) and row.get("arm") != args.arm:
            continue
        updated = regrade_row(h, spec, case, skill_dir, row)
        rows.append(updated)
        if h.run_excluded(updated):
            print(
                "case %s r%s %s: excluded"
                % (updated.get("id"), updated.get("replicate"), updated.get("arm"))
            )
        elif h.run_not_completed(updated):
            print(
                "case %s r%s %s: not completed"
                % (updated.get("id"), updated.get("replicate"), updated.get("arm"))
            )
    mode = run_meta.get("mode") or "with-without"
    k = grading.get("replicates") or 1
    quick = k == 1
    stopped = bool(benchmark.get("stopped") or run_meta.get("stopped"))
    saved_arms = {row.get("arm") for row in (grading.get("cases") or []) if row.get("arm")}
    single_arm = bool(getattr(args, "arm", None)) or (
        mode == "with-without"
        and saved_arms
        and saved_arms != {"with_skill", "without_skill"}
    )
    if getattr(args, "arm", None) and mode != "with-without":
        raise h.SpecError(
            "--arm is only for the default with-skill against without-skill comparison"
        )
    partial = bool(
        filtered
        or benchmark.get("partial")
        or run_meta.get("partial")
        or stopped
        or single_arm
    )
    out_dir = regrade_output_dir(skill_dir)
    if mode in ("baseline-ref", "ablate"):
        plan = ComparePlan(
            mode=mode,
            change=run_meta.get("change") or args.change,
            candidate=SkillTree(
                (run_meta.get("arm_map") or {}).get("arm_a", "working-tree"), ""
            ),
            baseline=SkillTree(
                (run_meta.get("arm_map") or {}).get("arm_b", "baseline"), ""
            ),
            scratch=(),
            baseline_ref=run_meta.get("baseline_ref") or "",
            ablate=run_meta.get("ablate") or "",
        )
        if plan.change not in CHANGE_KINDS:
            raise h.SpecError("regrade needs a saved change type")
        verdict = write_compare_results(
            out_dir,
            spec,
            plan,
            k,
            quick,
            rows,
            [],
            0.0,
            stopped,
            partial,
        )
        candidate_rows = [row for row in rows if row["arm"] == "arm_a"]
        baseline_rows = [row for row in rows if row["arm"] == "arm_b"]
        print("results: %s" % out_dir)
        print("regrade: true")
        print("mode: %s" % plan.mode)
        print("change: %s" % plan.change)
        if partial:
            print("partial: true")
        if stopped:
            print("stopped: true")
        if k == 1:
            print("smoke check: k=1 is not proof")
        print(
            "scoreboard: %s %s/%s  %s %s/%s"
            % (
                plan.candidate.label,
                verdict["candidate_passed"],
                verdict["candidate_total"],
                plan.baseline.label,
                verdict["baseline_passed"],
                verdict["baseline_total"],
            )
        )
        print_case_counts(plan, candidate_rows, baseline_rows)
        print("verdict: %s" % verdict["verdict"])
        print("action: %s" % action_line(plan, verdict))
        print("promote_prune_passed: %s" % ("true" if verdict["kept"] else "false"))
        return compare_exit(verdict, False, stopped, partial)
    delta, splits, promote = h.write_skill_results(
        out_dir, spec, k, quick, rows, [], 0.0, stopped, partial
    )
    print("results: %s" % out_dir)
    print("regrade: true")
    if partial:
        print("partial: true")
    if stopped:
        print("stopped: true")
    failed_runs = h.incomplete_runs(rows)
    benchmark = json.loads((Path(out_dir) / "benchmark.json").read_text(encoding="utf-8"))
    verdict = benchmark.get("verdict") or "INCONCLUSIVE"
    if failed_runs or verdict == "INCONCLUSIVE":
        print("verdict: INCONCLUSIVE")
        if failed_runs:
            print("action: %s" % h.incomplete_action(rows))
        elif benchmark.get("verdict_reasons"):
            print("action: %s" % "; ".join(benchmark["verdict_reasons"]))
    else:
        print("verdict: %s" % verdict)
    print(
        "delta: %s holdout_delta: %s promote_prune_passed: %s"
        % (
            h.format_delta_value(delta),
            h.format_delta_value(splits["holdout"]["delta"]),
            "true" if promote else "false",
        )
    )
    if stopped:
        print("error: tier 2 evals stopped at max-runs", file=sys.stderr)
        return 2
    if failed_runs:
        print("error: tier 2 evals inconclusive", file=sys.stderr)
        return 1
    if partial:
        print("error: partial run cannot produce a passing promote verdict", file=sys.stderr)
        return 1
    if promote:
        print("ok: tier 2 evals passed")
        return 0
    print("error: tier 2 evals failed", file=sys.stderr)
    return 1


def validate_compare_args(args):
    comparing = bool(args.baseline_ref or args.ablate)
    arm = getattr(args, "arm", None)
    if args.regrade:
        if args.dry_run or args.all or args.baseline_ref or args.ablate:
            raise hmod().SpecError(
                "--regrade does not take --dry-run, --all, --baseline-ref, or --ablate"
            )
        return
    if arm and comparing:
        raise hmod().SpecError(
            "--arm is only for the default with-skill against without-skill comparison"
        )
    if args.case and args.all:
        raise hmod().SpecError("--case requires --skill")
    if comparing and args.all:
        raise hmod().SpecError("version comparison requires --skill")
    if comparing and args.baseline_ref and args.ablate:
        raise hmod().SpecError("use --baseline-ref or --ablate, not both")
    if comparing and not args.change:
        raise hmod().SpecError("version comparison requires --change addition, rewrite, or removal")
    if args.change and args.change not in CHANGE_KINDS:
        raise hmod().SpecError("--change must be addition, rewrite, or removal")
    if args.ablate and args.change and args.change != "removal":
        raise hmod().SpecError("--ablate requires --change removal")
    if args.change and not comparing and not args.regrade:
        raise hmod().SpecError("--change requires --baseline-ref or --ablate")
