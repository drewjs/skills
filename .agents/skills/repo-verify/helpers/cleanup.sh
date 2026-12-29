#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"

shopt -s nullglob
for dir in "${TMPDIR:-/tmp}"/skills-smoke.* "${TMPDIR:-/tmp}"/skills-smoke-personal.* "${TMPDIR:-/tmp}"/skills-smoke-home.* "${TMPDIR:-/tmp}"/skills-verify-personal.* "${TMPDIR:-/tmp}"/skills-verify-home.* "${TMPDIR:-/tmp}"/repo-doctor-eval.* "${TMPDIR:-/tmp}"/setup-repo-eval.* "${TMPDIR:-/tmp}"/shift-left-eval.* "${TMPDIR:-/tmp}"/create-eval-eval.* "${TMPDIR:-/tmp}"/project-goals-eval.* "${TMPDIR:-/tmp}"/design-principles-eval.* "${TMPDIR:-/tmp}"/empirical-research-eval.* "${TMPDIR:-/tmp}"/evolve-skill-eval.* "${TMPDIR:-/tmp}"/evolve-grade.* "${TMPDIR:-/tmp}"/review-grader-home.* "${TMPDIR:-/tmp}"/tier2-harness.* "${TMPDIR:-/tmp}"/armhome.* "${TMPDIR:-/tmp}"/notes-api.* "${TMPDIR:-/tmp}"/guide-site.* "${TMPDIR:-/tmp}"/docs-portal.* "${TMPDIR:-/tmp}"/ledger-docs.* "${TMPDIR:-/tmp}"/queue-notes.* "${TMPDIR:-/tmp}"/blank-app.* "${TMPDIR:-/tmp}"/ready-app.* "${TMPDIR:-/tmp}"/fresh-cli.* "${TMPDIR:-/tmp}"/stable-web.* "${TMPDIR:-/tmp}"/empty-lib.* "${TMPDIR:-/tmp}"/leaky-api.* "${TMPDIR:-/tmp}"/tight-web.* "${TMPDIR:-/tmp}"/drift-cli.* "${TMPDIR:-/tmp}"/clean-lib.* "${TMPDIR:-/tmp}"/holdout-svc.* "${TMPDIR:-/tmp}"/harbor-cli.* "${TMPDIR:-/tmp}"/plain-lib.* "${TMPDIR:-/tmp}"/ledger-app.* "${TMPDIR:-/tmp}"/docs-site.* "${TMPDIR:-/tmp}"/queue-mailer.* "${TMPDIR:-/tmp}"/vague-api.*; do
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
