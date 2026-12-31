#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%s\n' 'Setting token details for client token ring {"usedTokens":1,"maxTokens":256000,"inputTokens":1,"outputTokens":0,"cacheReadTokens":0,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"
printf '%s\n' '{"type":"text","data":"I mentioned SKILL.md and setup-repo but never opened a tool."}'
printf '%s\n' '{"type":"end","stopReason":"end_turn"}'
