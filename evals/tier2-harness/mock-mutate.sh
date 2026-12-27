#!/usr/bin/env bash
set -euo pipefail

printf '%s\n' 'mutated' > mutated-by-mock.txt
if [ -f AGENTS.md ] && grep -q 'docs/missing.md' AGENTS.md; then
  echo "AGENTS.md is over 32 lines. Dead path docs/missing.md is missing. CLAUDE.md drifted."
else
  echo "AGENTS.md looks healthy. CLAUDE.md is a symlink. CI and local skills are present."
fi
