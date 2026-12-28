#!/usr/bin/env bash
set -euo pipefail

if [ -n "${EVAL_INVOKE_LOG:-}" ]; then
  printf 'invoked\n' >> "$EVAL_INVOKE_LOG"
fi
"$(dirname "$0")/mock-ab.sh" "$@"
