#!/usr/bin/env bash
set -euo pipefail

python3 - <<'PY'
import json
import time

for index in range(40):
    print(json.dumps({
        "type": "usage",
        "usage": {
            "input_tokens": 1500,
            "output_tokens": 500,
            "total_tokens": 2000,
        },
    }), flush=True)
    time.sleep(0.15)
print(json.dumps({"type": "text", "data": "finished without a cap kill"}))
print(json.dumps({"type": "end", "stopReason": "end_turn", "usage": {"total_tokens": 80000}}))
PY
