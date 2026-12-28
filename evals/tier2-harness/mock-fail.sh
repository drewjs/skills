#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' '{"type":"text","data":"docs/missing.md 34 lines"}'
printf '%s\n' '{"type":"tool_call","toolCallId":"call_skill","title":"Read","kind":"read","status":"completed","toolName":"read_file","rawInput":{"path":"/tmp/.agents/skills/repo-doctor/SKILL.md"},"content":[],"locations":[]}'
printf '%s\n' '{"type":"end","stopReason":"end_turn"}'
exit 7
