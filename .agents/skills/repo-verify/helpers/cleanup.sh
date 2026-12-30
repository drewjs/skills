#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"

shopt -s nullglob
for dir in "${TMPDIR:-/tmp}"/skills-smoke.* "${TMPDIR:-/tmp}"/skills-smoke-personal.* "${TMPDIR:-/tmp}"/skills-smoke-home.* "${TMPDIR:-/tmp}"/skills-verify-personal.* "${TMPDIR:-/tmp}"/skills-verify-home.* "${TMPDIR:-/tmp}"/setup-repo-eval.* "${TMPDIR:-/tmp}"/create-eval-eval.* "${TMPDIR:-/tmp}"/project-goals-eval.* "${TMPDIR:-/tmp}"/design-principles-eval.* "${TMPDIR:-/tmp}"/empirical-research-eval.* "${TMPDIR:-/tmp}"/review-grader-home.* "${TMPDIR:-/tmp}"/tier2-harness.* "${TMPDIR:-/tmp}"/armhome.* "${TMPDIR:-/tmp}"/blank-app.* "${TMPDIR:-/tmp}"/ready-app.* "${TMPDIR:-/tmp}"/fresh-cli.* "${TMPDIR:-/tmp}"/stable-web.* "${TMPDIR:-/tmp}"/empty-lib.* "${TMPDIR:-/tmp}"/harbor-cli.* "${TMPDIR:-/tmp}"/plain-lib.* "${TMPDIR:-/tmp}"/ledger-app.* "${TMPDIR:-/tmp}"/docs-site.* "${TMPDIR:-/tmp}"/queue-mailer.* "${TMPDIR:-/tmp}"/vague-api.* "${TMPDIR:-/tmp}"/harbor-notes.* "${TMPDIR:-/tmp}"/ledger-mail.* "${TMPDIR:-/tmp}"/parcel-cli.* "${TMPDIR:-/tmp}"/planted-bugs-copy.* "${TMPDIR:-/tmp}"/planted-bugs-eval.* "${TMPDIR:-/tmp}"/planted-bugs-grade.* "${TMPDIR:-/tmp}"/bugs-grader-home.* "${TMPDIR:-/tmp}"/parcel-desk.*; do
  rm -rf "$dir"
done
shopt -u nullglob

if [ -d "$ROOT/skills/personal/poteto-mode" ]; then
  rm -rf "$ROOT/skills/personal/poteto-mode"
fi

if [ -d "$ROOT/.scratch/verify-evidence" ]; then
  echo "kept evidence: $ROOT/.scratch/verify-evidence"
else
  echo "no evidence directory yet"
fi
