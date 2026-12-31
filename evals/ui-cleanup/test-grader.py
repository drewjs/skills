#!/usr/bin/env python3
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "evals" / "ui-cleanup"
GRADER = EVAL / "grade-ui.py"


def fail(message):
    print("error: %s" % message, file=sys.stderr)
    raise SystemExit(1)


def overlay(slug, ref=None):
    dest = Path(tempfile.mkdtemp(prefix="ui-cleanup-grade.")) / slug
    shutil.copytree(EVAL / "fixtures" / slug, dest)
    if ref:
        src = EVAL / "refs" / ref
        for path in src.iterdir():
            target = dest / path.name
            if path.is_file():
                shutil.copy2(path, target)
    return dest


def grade(fixture, mode="clean"):
    proc = subprocess.run(
        [sys.executable, str(GRADER), str(fixture), mode, "/dev/null"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


def expect_pass(slug, ref=None, mode="clean"):
    code, out, err = grade(overlay(slug, ref), mode)
    if code != 0:
        fail("%s %s should pass: %s %s" % (slug, ref, out, err))


def expect_fail(slug, ref=None, mode="clean"):
    code, out, err = grade(overlay(slug, ref), mode)
    if code == 0:
        fail("%s %s should fail" % (slug, ref))


def test_retry_predicate():
    script = r"""
import { shouldRetryAborted } from %s;
const origin = "http://127.0.0.1:9";
const aborted = {
  failed: [{ url: origin + "/bookings.json", error: "net::ERR_ABORTED", navInFlight: false }],
  hits: [{ url: "/index.html" }],
};
if (!shouldRetryAborted(aborted, origin)) process.exit(2);
if (shouldRetryAborted({ failed: aborted.failed, hits: [{ url: "/bookings.json" }] }, origin)) process.exit(3);
if (shouldRetryAborted({ failed: [{ url: origin + "/bookings.json", error: "net::ERR_ABORTED", navInFlight: true }], hits: [] }, origin)) process.exit(4);
if (shouldRetryAborted({ failed: [{ url: origin + "/bookings.json", error: "net::ERR_FAILED", navInFlight: false }], hits: [] }, origin)) process.exit(5);
if (shouldRetryAborted({ failed: [], hits: [] }, origin)) process.exit(6);
""" % json_path((EVAL / "grade-ui.mjs").as_uri())
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        fail("retry predicate failed: %s %s" % (proc.stdout, proc.stderr))


def json_path(path):
    return '"' + str(path).replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    test_retry_predicate()
    expect_fail("harbor-bookings")
    expect_pass("harbor-bookings", "bookings-table")
    expect_pass("harbor-bookings", "bookings-list")
    expect_fail("harbor-bookings", "deleted")
    expect_fail("cedar-calendar")
    expect_pass("cedar-calendar", "calendar-keep")
    expect_pass("cedar-calendar", "calendar-quiet")
    expect_fail("ledger-invoices")
    expect_pass("ledger-invoices", "invoices-table")
    expect_pass("ledger-invoices", "invoices-list")
    expect_pass("docs-site", mode="idle")
    print("ok: ui-cleanup grader tests")
    return 0


if __name__ == "__main__":
    sys.exit(main())
