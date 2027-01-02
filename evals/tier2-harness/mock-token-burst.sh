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

line = (
    "Setting token details for client token ring "
    + json.dumps({
        "usedTokens": 9500,
        "maxTokens": 256000,
        "inputTokens": 7000,
        "outputTokens": 2500,
        "cacheReadTokens": 0,
        "cacheWriteTokens": 0,
    })
)
with open(log_path, "a", encoding="utf-8") as handle:
    handle.write(line + "\n")
    handle.flush()
print(json.dumps({
    "type": "usage",
    "usage": {"input_tokens": 7000, "output_tokens": 2500, "total_tokens": 9500},
}), flush=True)
time.sleep(8)
print(json.dumps({"type": "text", "data": "burst finished"}))
print(json.dumps({
    "type": "end",
    "stopReason": "end_turn",
    "usage": {"input_tokens": 7000, "output_tokens": 2500, "total_tokens": 9500},
}))
PY
