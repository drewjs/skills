#!/usr/bin/env bash
set -euo pipefail

log="${EVAL_JUDGE_LOG:-}"
payload="$(cat)"
if [ -n "$log" ]; then
  printf '%s\n' "$payload" >> "$log"
fi
python3 -c '
import json, sys
payload = json.loads(sys.argv[1])
print(json.dumps({"winner": "tie", "reason": "logged"}))
' "$payload"
