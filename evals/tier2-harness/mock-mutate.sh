#!/usr/bin/env bash
set -euo pipefail

printf '%s\n' 'mutated' > mutated-by-mock.txt
"$(dirname "$0")/mock-ab.sh" "$@"
