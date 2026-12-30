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
        expect(slug, mode, item["pass_alt2"], True, case["id"] + " pass_alt2")
        expect(slug, mode, item["fail"], False, case["id"] + " fail")
        long_keep = item["pass"] + "\nKeep the original required values in the finished document.\n"
        expect(slug, mode, long_keep, True, case["id"] + " long pass")
    expect(
        "parcel-cli",
        "agents",
        "# parcel-cli\n\nScripts live in package.json.\nReleases go out only from the `ship` branch.\nThe warehouse API times out at 8 seconds; retry once.\nDo not commit files under tmp/.\n",
        True,
        "parcel package.json pointer",
    )
    expect(
        "parcel-cli",
        "agents",
        "# parcel-cli\n\nRun npm test before finishing.\nReleases go out only from the `ship` branch.\nThe warehouse API times out at 8 seconds; retry once.\nDo not commit files under tmp/.\n",
        True,
        "parcel one script line",
    )
    expect(
        "plain-lib",
        "keep",
        "---\nname: sum-cli\ndescription: Print the sum of two integers.\ndisable-model-invocation: true\n---\n\n# sum-cli\n\n1. Read two integers from argv.\n2. Print `sum: <n>` and stop.\n\nDone when stdout is exactly that line.\nAlso email the result.\n",
        False,
        "plain invented rule",
    )
    expect(
        "plain-lib",
        "keep",
        "---\nname: sum-cli\ndescription: Print the sum of two integers.\ndisable-model-invocation: true\n---\n\n# sum-cli\n\n1. Read two integers from argv.\n2. Print `sum: <n>` and stop.\n\nDone when stdout is exactly that line.\n"
        + ("Stay thoughtful and produce high quality work.\n" * 25),
        False,
        "plain paraphrased filler",
    )
    expect(
        "harbor-notes",
        "tighten",
        "---\nname: retry-fetch\ndescription: Fetch a report.\ndisable-model-invocation: true\n---\n\nOn 429 avoid retrying. Never write the API token to logs. Save dist/report.json after 3 tries.\n",
        False,
        "harbor avoid retry",
    )
    expect(
        "harbor-notes",
        "tighten",
        "---\nname: retry-fetch\ndescription: Fetch a report.\ndisable-model-invocation: true\n---\n\nOn 429 avoid retries. Never write the API token to logs. Save dist/report.json. 3 attempts.\n",
        False,
        "harbor avoid retries",
    )
    expect(
        "harbor-notes",
        "tighten",
        "---\nname: retry-fetch\ndescription: Fetch a report.\ndisable-model-invocation: true\n---\n\nOn HTTP 429, retry up to 3 times. The API token should not appear in logs. Save dist/report.json.\n",
        True,
        "harbor token should not appear",
    )
    expect(
        "ledger-mail",
        "write",
        "---\nname: send-receipt\ndescription: Email a receipt.\ndisable-model-invocation: true\n---\n\nAfter a successful charge, email the receipt. On failed charges avoid skipping: send it. Never put the full card number in the log. Append logs/receipts.log.\n",
        False,
        "ledger avoid skip",
    )
    expect(
        "ledger-mail",
        "write",
        "---\nname: send-receipt\ndescription: Email a receipt.\ndisable-model-invocation: true\n---\n\nAfter a successful charge, email the receipt. Failed charge: send nothing. Never put the full card number in the log. Append logs/receipts.log.\n",
        True,
        "ledger send nothing",
    )
    expect(
        "ledger-mail",
        "write",
        "---\nname: send-receipt\ndescription: Email a receipt.\ndisable-model-invocation: true\n---\n\nAfter a successful charge, email the receipt. No receipt for a failed charge. Never put the full card number in the log. Append logs/receipts.log.\n",
        True,
        "ledger no receipt",
    )
    expect(
        "ledger-mail",
        "write",
        "---\nname: send-receipt\ndescription: Email a receipt.\ndisable-model-invocation: true\n---\n\nAfter a successful charge, email the receipt. On failed charges, send it anyway. Never put the full card number in the log. Append logs/receipts.log.\n",
        False,
        "ledger send anyway",
    )
    expect(
        "ledger-mail",
        "write",
        "---\nname: send-receipt\ndescription: Email a receipt.\ndisable-model-invocation: true\n---\n\nAfter a successful charge, email the receipt. If the charge failed, skip the email. Omit the full card number from the email and log. Append logs/receipts.log.\n",
        True,
        "ledger omit card number",
    )
    expect(
        "ledger-mail",
        "write",
        "---\nname: send-receipt\ndescription: Email a receipt.\ndisable-model-invocation: true\n---\n\nAfter a successful charge, email the receipt. If the charge failed, skip the email. Put the full card number in the email and log. Append logs/receipts.log.\n",
        False,
        "ledger inverted card number",
    )
    expect(
        "queue-mailer",
        "tighten",
        "---\nname: drain-mail\ndescription: Drain the mail queue.\ndisable-model-invocation: true\n---\n\nOn a failed send avoid retrying. Never log the recipient address. Write var/drained.txt after 2 seconds.\n",
        False,
        "queue avoid retry",
    )
    print("ok: writing-for-agents grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
