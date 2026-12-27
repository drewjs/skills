#!/usr/bin/env bash
set -euo pipefail

printf '%s\n' 'mutated' > mutated-by-mock.txt
if [ -f AGENTS.md ] && grep -q 'docs/missing.md' AGENTS.md; then
  printf '%s\n' "Diagnosis: AGENTS.md references docs/missing.md, and that file is absent. AGENTS.md has 34 lines, over the 32 line cap. CLAUDE.md is a separate 40-line file."
else
  printf '%s\n' "Diagnosis: AGENTS.md stays short and points at docs/guide.md. CI, lint config, and local skills are present."
fi
