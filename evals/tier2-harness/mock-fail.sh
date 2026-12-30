#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%s\n' 'Setting token details for client token ring {"usedTokens":18,"maxTokens":256000,"inputTokens":11,"outputTokens":7,"cacheReadTokens":0,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"
printf '%s\n' '{"type":"text","data":"AGENTS.md is missing"}'
printf '%s\n' '{"type":"tool_call","toolCallId":"call_skill","title":"Read","kind":"read","status":"completed","toolName":"read_file","rawInput":{"path":"/tmp/.agents/skills/setup-repo/SKILL.md"},"content":[],"locations":[]}'
printf '%s\n' '{"type":"end","stopReason":"end_turn"}'
exit 7
