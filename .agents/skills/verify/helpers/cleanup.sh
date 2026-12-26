#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"

shopt -s nullglob
for dir in "${TMPDIR:-/tmp}"/skills-smoke.*; do
  rm -rf "$dir"
done
shopt -u nullglob

if [ -d "$ROOT/.scratch/verify-evidence" ]; then
  echo "kept evidence: $ROOT/.scratch/verify-evidence"
else
  echo "no evidence directory yet"
fi
