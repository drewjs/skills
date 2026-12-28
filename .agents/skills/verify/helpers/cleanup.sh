#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"

shopt -s nullglob
for dir in "${TMPDIR:-/tmp}"/skills-smoke.* "${TMPDIR:-/tmp}"/skills-smoke-personal.* "${TMPDIR:-/tmp}"/skills-smoke-home.* "${TMPDIR:-/tmp}"/skills-verify-personal.* "${TMPDIR:-/tmp}"/skills-verify-home.* "${TMPDIR:-/tmp}"/repo-doctor-eval.* "${TMPDIR:-/tmp}"/setup-repo-eval.* "${TMPDIR:-/tmp}"/shift-left-eval.* "${TMPDIR:-/tmp}"/create-eval-eval.* "${TMPDIR:-/tmp}"/tier2-eval.*; do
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
