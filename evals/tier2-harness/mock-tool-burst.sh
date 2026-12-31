#!/usr/bin/env bash
set -euo pipefail

python3 - <<'PY'
import json
import os
import time

for i in range(20):
    print(json.dumps({
        "type": "tool_call" if i % 2 == 0 else "tool_call_update",
        "toolCallId": "call_%d" % (i // 2 + 1),
        "title": "Shell",
        "kind": "shell",
        "status": "completed",
        "toolName": "run_terminal_command",
        "rawInput": {"command": "true"},
        "content": [],
        "locations": [],
    }), flush=True)

time.sleep(1)

home = os.environ["HOME"]
log_dir = os.path.join(home, ".grok", "agent-host", "daemon-logs")
os.makedirs(log_dir, exist_ok=True)
line = (
    "Setting token details for client token ring "
    + json.dumps({
        "usedTokens": 30,
        "maxTokens": 256000,
        "inputTokens": 20,
        "outputTokens": 10,
        "cacheReadTokens": 0,
        "cacheWriteTokens": 0,
    })
)
with open(os.path.join(log_dir, "session.log"), "a", encoding="utf-8") as handle:
    handle.write(line + "\n")
    handle.flush()

print(json.dumps({"type": "text", "data": "burst finished"}))
print(json.dumps({
    "type": "end",
    "stopReason": "end_turn",
    "usage": {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0},
}))
PY
