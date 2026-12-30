#!/usr/bin/env bash
set -euo pipefail

python3 - <<'PY'
import json
import os
import time

home = os.environ["HOME"]
log_dir = os.path.join(home, ".grok", "agent-host", "daemon-logs")
os.makedirs(log_dir, exist_ok=True)
log_path = os.path.join(log_dir, "session.log")

print(json.dumps({
    "type": "tool_call",
    "toolCallId": "call_1",
    "title": "Shell",
    "kind": "shell",
    "status": "completed",
    "toolName": "run_terminal_command",
    "rawInput": {"command": "true"},
    "content": [],
    "locations": [],
}), flush=True)
print(json.dumps({
    "type": "usage",
    "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
}), flush=True)

for _ in range(40):
    line = (
        "Setting token details for client token ring "
        + json.dumps({
            "usedTokens": 2000,
            "maxTokens": 256000,
            "inputTokens": 1500,
            "outputTokens": 500,
            "cacheReadTokens": 0,
            "cacheWriteTokens": 0,
        })
    )
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(line + "\n")
        handle.flush()
    print(json.dumps({
        "type": "usage",
        "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
    }), flush=True)
    time.sleep(0.6)
print(json.dumps({"type": "text", "data": "finished without a cap kill"}))
print(json.dumps({
    "type": "end",
    "stopReason": "end_turn",
    "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
}))
PY
