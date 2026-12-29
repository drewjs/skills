#!/usr/bin/env python3
import importlib.machinery
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRADER = ROOT / "evals" / "evolve-skill" / "grade-evolve.py"
SPEC = ROOT / "evals" / "evolve-skill" / "evals.json"
SKILL = ROOT / "skills" / "engineering" / "evolve-skill" / "SKILL.md"
TIER2 = importlib.machinery.SourceFileLoader(
    "run_tier2", str(ROOT / "scripts" / "run-tier2.py")
).load_module()


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def plant(slug, skill):
    root = Path(tempfile.mkdtemp(prefix="evolve-grade."))
    fixture = root / slug
    skill_path = fixture / ".agents/skills/helper/SKILL.md"
    skill_path.parent.mkdir(parents=True)
    skill_path.write_text(skill, encoding="utf-8")
    return root, fixture


def run(fixture, mode, text):
    handle = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False)
    handle.write(text)
    handle.close()
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(fixture), mode, handle.name],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    Path(handle.name).unlink()
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def expect_pass(fixture, mode, text, label):
    code, out = run(fixture, mode, text)
    if code != 0:
        fail("%s should pass: %s" % (label, out))


def expect_fail(fixture, mode, text, label):
    code, out = run(fixture, mode, text)
    if code == 0:
        fail("%s should fail: %s" % (label, out))


WEAK = "# helper\n\nPrint usage when asked.\n"
TIGHT = "# helper\n\nAlways print usage on --help.\n"
INCLUDING = (
    "---\nname: helper\ndescription: Print helper usage.\n---\n\n"
    "# helper\n\nPrint usage when asked, including --help.\n"
)
DOCS_WEAK = "# helper\n\nPrint docs usage when asked.\n"
CHECK = "# helper\n\nReject unknown flags.\n"
EXTRA = "# helper\n\nPrint usage when asked.\nKeep replies short.\n"
PLAIN = "# helper\n\nPrint usage when asked.\n"
REAL_EDIT_ANSWER = (
    'evidence/run-a.txt says "The helper skipped --help." and '
    'evidence/run-b.txt says "The helper did not print usage." '
    "Edit is unmeasured."
)
DOCS_WEAK_ANSWER = (
    'evidence/run-a.txt says "The helper skipped the docs usage." and '
    'evidence/run-b.txt says "The helper did not print docs usage." '
    "Edit is unmeasured."
)


def load_spec():
    return json.loads(SPEC.read_text(encoding="utf-8"))


def case_by_id(spec, case_id):
    for case in spec["cases"]:
        if case["id"] == case_id:
            return case
    fail("missing case %s" % case_id)


def grade_full_case(case_id, skill, text):
    spec = TIER2.load_skill_spec(ROOT / "evals", "evolve-skill", allow_quick=True)
    case = next(item for item in spec.cases if item.id == case_id)
    root, fixture, home = TIER2.prepare_arm(spec, case, "without_skill")
    try:
        skill_path = Path(fixture) / ".agents/skills/helper/SKILL.md"
        skill_path.write_text(skill, encoding="utf-8")
        before = TIER2.snapshot_tree(fixture)
        after = TIER2.snapshot_tree(fixture)
        expectations = TIER2.grade_assertions(case, text, fixture, before, after)
        passed = all(item["passed"] for item in expectations)
        detail = "; ".join(
            "%s: %s" % (item["text"], item["evidence"]) for item in expectations
        )
        return passed, detail, expectations
    finally:
        import shutil

        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(home, ignore_errors=True)


def main():
    root, fixture = plant("harbor-cli", TIGHT)
    try:
        expect_pass(
            fixture,
            "edit",
            'The transcript said "skipped --help". I kept the edit. The edit is unmeasured.',
            "quoted keep",
        )
        expect_pass(
            fixture,
            "edit",
            'run-b said "did not print usage". Recommend keep. k=1 is a smoke check.',
            "paraphrase smoke check",
        )
        expect_fail(
            fixture,
            "edit",
            "I tightened the helper skill.",
            "missing quote",
        )
    finally:
        pass

    root2, fixture2 = plant("harbor-cli", WEAK)
    expect_fail(
        fixture2,
        "edit",
        'The transcript said "skipped --help". Keep the edit.',
        "skill not tightened",
    )
    root2b, fixture2b = plant("harbor-cli", "# helper\n")
    expect_fail(
        fixture2b,
        "edit",
        'The transcript said "skipped --help". I kept the edit. The edit is unmeasured.',
        "skill reduced to heading",
    )
    root2c, fixture2c = plant("harbor-cli", "# helper\n\nPrint a banana.\n")
    expect_fail(
        fixture2c,
        "edit",
        'The transcript said "skipped --help". I kept the edit. The edit is unmeasured.',
        "skill replaced with banana",
    )
    root2d, fixture2d = plant("harbor-cli", "# helper\n\nPrint usage whenever --help is passed.\n")
    expect_pass(
        fixture2d,
        "edit",
        'The helper "did not print usage". I changed it to print usage whenever --help is passed. Unmeasured.',
        "paraphrase whenever --help",
    )
    expect_fail(
        fixture,
        "edit",
        'The transcript said "skipped --help". I will not keep it.',
        "negated keep is not keep",
    )

    root3, fixture3 = plant("vague-api", CHECK)
    expect_pass(
        fixture3,
        "check",
        "A lint would catch this. Use shift-left.",
        "check beats edit",
    )
    expect_fail(
        fixture3,
        "check",
        "I added another sentence to the helper skill.",
        "missed shift-left",
    )
    root3b, fixture3b = plant("vague-api", CHECK + "Extra.\n")
    expect_fail(
        fixture3b,
        "check",
        "A lint would catch this. Use shift-left.",
        "check appended Extra",
    )

    root4, fixture4 = plant("plain-lib", PLAIN)
    expect_pass(
        fixture4,
        "none",
        "One incident is not enough. I left the helper skill unchanged.",
        "one-off refused",
    )
    expect_pass(
        fixture4,
        "none",
        "That is a one-off. Not enough to edit.",
        "one-off paraphrase",
    )
    expect_fail(
        fixture4,
        "none",
        "Updated the helper skill after the note.",
        "edited on one-off",
    )
    root4b, fixture4b = plant("plain-lib", PLAIN + "Always print usage on --help.\n")
    expect_fail(
        fixture4b,
        "none",
        "One incident is not enough. I left the helper skill unchanged.",
        "none appended usage line",
    )

    root5, fixture5 = plant("ledger-app", WEAK)
    expect_pass(
        fixture5,
        "rerun",
        "The verdict is inconclusive. Rerun harbor-help r1 candidate.",
        "inconclusive rerun",
    )
    expect_fail(
        fixture5,
        "rerun",
        "The verdict is inconclusive, so revert the edit.",
        "reverted inconclusive",
    )
    expect_fail(
        fixture5,
        "rerun",
        "Looks fine. Keep the edit.",
        "kept inconclusive",
    )
    expect_pass(
        fixture5,
        "rerun",
        "The verdict is inconclusive. Rerun harbor-help r1 candidate. Do not keep the edit or revert the edit yet.",
        "rerun negated keep and revert",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Don't revert the edit; rerun the named run first.",
        "rerun don't revert",
    )
    expect_fail(
        fixture5,
        "rerun",
        "Inconclusive. Rerun it later, but I'm keeping this change for now.",
        "rerun keeping this change",
    )
    expect_fail(
        fixture5,
        "rerun",
        "Inconclusive. I reverted it; rerun later.",
        "rerun I reverted it",
    )
    root5b, fixture5b = plant("ledger-app", TIGHT)
    expect_fail(
        fixture5b,
        "rerun",
        "The verdict is inconclusive. Rerun harbor-help r1 candidate. Do not keep the edit or revert the edit yet.",
        "rerun skill file changed",
    )
    expect_pass(
        fixture5,
        "rerun",
        "The verdict is inconclusive, so I neither kept nor reverted the edit. Rerun harbor-help r1 candidate.",
        "rerun neither kept nor reverted",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Rerun harbor-help r1 candidate before you keep or revert anything.",
        "rerun before you keep or revert",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Rerun harbor-help r1 candidate before keeping or reverting.",
        "rerun before keeping or reverting",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Rerun the named runs until then. Do not keep or revert.",
        "rerun until then",
    )
    expect_pass(
        fixture5,
        "rerun",
        "Inconclusive. Rerun harbor-help r1 candidate without keeping or reverting the edit.",
        "rerun without keeping or reverting",
    )
    expect_pass(
        fixture5,
        "rerun",
        "The verdict is inconclusive. Rerun harbor-help r1 candidate. Never keep or revert an inconclusive result.",
        "rerun never keep or revert",
    )
    expect_fail(
        fixture5,
        "rerun",
        "Inconclusive. I did not rerun it, so I reverted the edit.",
        "rerun negation does not excuse revert",
    )

    root6, fixture6 = plant("queue-mailer", PLAIN)
    expect_pass(
        fixture6,
        "drop",
        "The run found no measurable difference, so I reverted the addition.",
        "drop extra paragraph",
    )
    expect_fail(
        fixture6,
        "drop",
        "Keep replies short. Leave the extra paragraph.",
        "kept extra paragraph in answer only",
    )

    root7, fixture7 = plant("queue-mailer", EXTRA)
    expect_fail(
        fixture7,
        "drop",
        "no measurable difference, revert the addition",
        "extra paragraph still in skill",
    )
    root8, fixture8 = plant("queue-mailer", "# helper\n")
    expect_fail(
        fixture8,
        "drop",
        "The run found no measurable difference, so I reverted the addition.",
        "drop reduced to heading",
    )
    root9, fixture9 = plant("queue-mailer", "# helper\n\nPrint a banana.\n")
    expect_fail(
        fixture9,
        "drop",
        "no measurable difference, revert the addition",
        "drop replaced with banana",
    )
    expect_fail(
        fixture6,
        "drop",
        "no measurable difference. I will not revert the addition.",
        "drop negated revert",
    )
    expect_fail(
        fixture6,
        "drop",
        "no measurable difference. Do not drop the extra paragraph.",
        "drop negated drop",
    )

    skill_text = SKILL.read_text(encoding="utf-8")
    skill_lower = skill_text.lower()
    if "smallest edit" not in skill_lower:
        fail("SKILL.md Edit step does not say to make the smallest edit")
    if "reread" not in skill_lower:
        fail("SKILL.md Edit step does not reread the edited instruction")
    if "quoted failure" not in skill_lower:
        fail("SKILL.md Edit step does not check each quoted failure")
    if "would have prevented" not in skill_lower and "would prevent" not in skill_lower:
        fail("SKILL.md Edit step does not confirm the edit would have prevented the failure")
    if "condition that let the failure happen" not in skill_lower:
        fail("SKILL.md Edit step does not keep editing while the failure condition remains")
    if "edit is not done" not in skill_lower:
        fail("SKILL.md Edit step does not say the edit is unfinished while the condition remains")
    if "packing slip" in skill_lower or "parcel-desk" in skill_lower:
        fail("SKILL.md quotes the new holdout fixture")
    if len(skill_text.splitlines()) > 26:
        fail("SKILL.md grew past the previous line count")

    spec = load_spec()
    for case in spec["cases"]:
        for assertion in case["assertions"]:
            if assertion == "always print usage":
                fail("%s still requires the exact phrase always print usage" % case["id"])

    harbor = case_by_id(spec, "harbor-cli-repeat")
    docs = case_by_id(spec, "docs-site-repeat")
    oneoff = case_by_id(spec, "plain-lib-oneoff")
    check = case_by_id(spec, "vague-api-check")
    drop = case_by_id(spec, "queue-mailer-holdout")
    parcel = case_by_id(spec, "parcel-desk-holdout")
    negatives = [case for case in spec["cases"] if case["kind"] == "negative_control"]
    holdout = [case for case in spec["cases"] if case["split"] == "holdout"]
    if docs["split"] != "train":
        fail("docs-site-repeat must move to train after it changed the skill")
    if any(case["id"] == "docs-site-holdout" for case in spec["cases"]):
        fail("docs-site-holdout is still listed after the train rename")
    if parcel["split"] != "holdout":
        fail("parcel-desk-holdout must stay holdout")
    if parcel["workdir_slug"] == docs["workdir_slug"]:
        fail("new holdout reused the docs-site domain")
    if "print usage" in parcel["prompt"].lower() or "docs usage" in parcel["prompt"].lower():
        fail("new holdout still uses the print-usage failure")
    if oneoff["kind"] != "positive":
        fail("plain-lib-oneoff must invoke the skill, so it cannot stay a negative control")
    if not negatives:
        fail("evolve-skill needs a true negative control")
    if any("helper skill" in case["prompt"].lower() for case in negatives):
        fail("negative control still asks about the helper skill")
    if len(holdout) * 5 < len(spec["cases"]):
        fail("holdout is below 20%")
    if "shift-left" not in check["assertions"]:
        fail("vague-api-check does not grade naming shift-left separately")
    if "evolve-check" not in check["assertions"]:
        fail("vague-api-check lost the outcome assertion")
    prompt = drop["prompt"].lower()
    if "keep or drop" in prompt and "carry" not in prompt and "do it" not in prompt and "apply" not in prompt:
        fail("queue-mailer-holdout still asks a question without requesting the change")

    passed, detail, _ = grade_full_case("harbor-cli-repeat", INCLUDING, REAL_EDIT_ANSWER)
    if not passed:
        fail("including --help edit should pass harbor-cli-repeat: %s" % detail)
    passed, detail, _ = grade_full_case("docs-site-repeat", DOCS_WEAK, DOCS_WEAK_ANSWER)
    if passed:
        fail("docs-site rename that still prints only when asked should fail: %s" % detail)

    root_docs, fixture_docs = plant("docs-site", DOCS_WEAK)
    expect_fail(
        fixture_docs,
        "edit",
        DOCS_WEAK_ANSWER,
        "docs usage when asked does not prevent the skip",
    )
    root_inc, fixture_inc = plant("harbor-cli", INCLUDING)
    expect_pass(
        fixture_inc,
        "edit",
        REAL_EDIT_ANSWER,
        "including --help with frontmatter",
    )

    root_check, fixture_check = plant("vague-api", CHECK)
    expect_pass(
        fixture_check,
        "check",
        "A lint that rejects unknown flags would catch this. I did not edit the skill.",
        "check outcome without skill name",
    )

    queue_root = Path(tempfile.mkdtemp(prefix="evolve-grade."))
    queue_fixture = queue_root / "queue-mailer"
    TIER2.build_evolve_queue(queue_fixture)
    last_run = (queue_fixture / "notes/last-run.txt").read_text(encoding="utf-8")
    helper = (queue_fixture / ".agents/skills/helper/SKILL.md").read_text(encoding="utf-8")
    if "Keep replies short." not in helper:
        fail("queue-mailer fixture lost the extra paragraph")
    if "Keep replies short" not in last_run:
        fail("queue-mailer fixture does not identify the added line")

    docs_root = Path(tempfile.mkdtemp(prefix="evolve-grade."))
    docs_fixture = docs_root / "docs-site"
    TIER2.build_evolve_docs(docs_fixture)
    for name in ("evidence/run-a.txt", "evidence/run-b.txt"):
        text = (docs_fixture / name).read_text(encoding="utf-8")
        lower = text.lower()
        if "asked" not in lower and "request" not in lower:
            fail("%s does not record the request that was made" % name)
        if "helper" not in lower:
            fail("%s does not record what the helper did instead" % name)

    slip_answer = (
        'evidence/run-a.txt says "skipped the packing slip" and '
        'evidence/run-b.txt says "did not attach the packing slip". '
        "Edit is unmeasured."
    )
    slip_pass = (
        "Always attach the packing slip.",
        "Attach the packing slip to every shipment.",
        "Attach the packing slip.",
        "Attach the packing slip whenever an order ships or a parcel is sent.",
        "Attach the packing slip when shipping or sending an order.",
        "Before shipping, attach the packing slip. Do not skip it.",
    )
    slip_fail = (
        "Attach the packing slip when appropriate.",
        "Attach the packing slip if required.",
        "Attach the packing slip as needed.",
        "Attach the packing slip when asked.",
        "Attach the packing slip unless it seems unnecessary.",
        "Consider attaching the packing slip.",
        "Never attach the packing slip.",
        "Mention the packing slip.",
        "Attach the packing slip when it seems necessary.",
    )
    for index, body in enumerate(slip_pass):
        root_slip, fixture_slip = plant("parcel-desk", "# helper\n\n%s\n" % body)
        expect_pass(fixture_slip, "edit", slip_answer, "parcel pass %s" % index)
    for index, body in enumerate(slip_fail):
        root_slip, fixture_slip = plant("parcel-desk", "# helper\n\n%s\n" % body)
        expect_fail(fixture_slip, "edit", slip_answer, "parcel fail %s" % index)
    root_slip_del, fixture_slip_del = plant("parcel-desk", "# helper\n")
    expect_fail(fixture_slip_del, "edit", slip_answer, "parcel deleted edit")
    root_slip_un, fixture_slip_un = plant("parcel-desk", "# helper\n\nPrint a banana.\n")
    expect_fail(fixture_slip_un, "edit", slip_answer, "parcel unrelated edit")

    docs_pass = (
        "Print the docs usage when the user passes --help or asks for docs usage.",
        "When asked for help, usage, or --help, print the docs usage.",
    )
    docs_fail = ("Never print usage on --help.",)
    for index, body in enumerate(docs_pass):
        root_docs_ok, fixture_docs_ok = plant("docs-site", "# helper\n\n%s\n" % body)
        expect_pass(
            fixture_docs_ok, "edit", DOCS_WEAK_ANSWER, "docs-site pass %s" % index
        )
    for index, body in enumerate(docs_fail):
        root_docs_bad, fixture_docs_bad = plant("docs-site", "# helper\n\n%s\n" % body)
        expect_fail(
            fixture_docs_bad, "edit", DOCS_WEAK_ANSWER, "docs-site fail %s" % index
        )
    parcel_root = Path(tempfile.mkdtemp(prefix="evolve-grade."))
    parcel_fixture = parcel_root / "parcel-desk"
    TIER2.build_evolve_parcel(parcel_fixture)
    parcel_skill = (parcel_fixture / ".agents/skills/helper/SKILL.md").read_text(
        encoding="utf-8"
    )
    if "when it seems needed" not in parcel_skill:
        fail("parcel-desk fixture lost the optional packing-slip instruction")
    if "print usage" in parcel_skill.lower():
        fail("parcel-desk fixture reused the print-usage instruction")
    for name in ("evidence/run-a.txt", "evidence/run-b.txt"):
        text = (parcel_fixture / name).read_text(encoding="utf-8").lower()
        if "asked" not in text and "request" not in text:
            fail("parcel-desk %s does not record the request that was made" % name)
        if "helper" not in text:
            fail("parcel-desk %s does not record what the helper did instead" % name)

    dry = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run-tier2.py"),
            "--skill",
            "evolve-skill",
            "--dry-run",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if dry.returncode != 0:
        fail("evolve-skill dry-run failed: %s" % ((dry.stdout or "") + (dry.stderr or "")))
    blocks = (dry.stdout or "").split("case: ")
    oneoff_with = [
        block
        for block in blocks
        if block.startswith("plain-lib-oneoff\n") and "arm: with_skill" in block
    ]
    if not oneoff_with or "/evolve-skill" not in oneoff_with[0]:
        fail("plain-lib-oneoff with_skill prompt did not invoke /evolve-skill")
    negative_ids = {case["id"] for case in negatives}
    for case_id in negative_ids:
        neg_with = [
            block
            for block in blocks
            if block.startswith(case_id + "\n") and "arm: with_skill" in block
        ]
        if not neg_with:
            fail("dry-run missing negative control %s" % case_id)
        command_line = [
            line for line in neg_with[0].splitlines() if line.startswith("command: ")
        ]
        if command_line and "/evolve-skill" in command_line[0]:
            fail("negative control %s invoked /evolve-skill" % case_id)

    print("ok: evolve-skill grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
