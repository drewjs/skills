#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' '{"type":"text","data":"AGENTS.md is missing"}'
printf '%s\n' '{"type":"tool_call","toolCallId":"call_skill","title":"Read","kind":"read","status":"completed","toolName":"read_file","rawInput":{"path":"/tmp/.agents/skills/setup-repo/SKILL.md"},"content":[],"locations":[]}'
printf '%s\n' '{"type":"end","stopReason":"end_turn"}'
exit 7
