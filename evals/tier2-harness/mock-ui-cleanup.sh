#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%s\n' 'Setting token details for client token ring {"usedTokens":30,"maxTokens":256000,"inputTokens":20,"outputTokens":10,"cacheReadTokens":0,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"
printf '%s\n' '{"type":"usage","usage":{"input_tokens":0,"output_tokens":0,"total_tokens":0}}'
printf '%s\n' '{"type":"text","data":"Looked at the bookings page."}'
printf '%s\n' '{"type":"end","stopReason":"end_turn","usage":{"input_tokens":0,"output_tokens":0,"total_tokens":0}}'
