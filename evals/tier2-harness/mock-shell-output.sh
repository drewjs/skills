#!/usr/bin/env bash
set -euo pipefail

python3 - <<'PY'
import json
blob = "x" * 25000
print(json.dumps({
    "type": "tool_call",
    "toolCallId": "call_shell",
    "toolName": "bash",
    "kind": "shell",
    "status": "completed",
    "rawOutput": blob,
    "content": [{"type": "content", "content": {"type": "text", "text": blob}}],
}))
print(json.dumps({"type": "text", "data": "printed a long shell result"}))
print(json.dumps({"type": "end", "stopReason": "end_turn"}))
PY
