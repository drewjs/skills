#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%s\n' 'Setting token details for client token ring {"usedTokens":12,"maxTokens":256000,"inputTokens":8,"outputTokens":4,"cacheReadTokens":1,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"
printf '%s\n' '{"type":"text","data":"stopped at the turn limit"}'
printf '%s\n' '{"type":"max_turns_reached"}'
printf '%s\n' '{"type":"end","stopReason":"max_turns_reached","usage":{"input_tokens":8,"output_tokens":4,"total_tokens":12}}'
exit 1
