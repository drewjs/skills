#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' '{"type":"tool_call","toolCallId":"call_1","title":"Shell","kind":"shell","status":"completed","toolName":"run_terminal_command","rawInput":{"command":"true"},"content":[],"locations":[]}'
printf '%s\n' '{"type":"usage","usage":{"input_tokens":0,"output_tokens":0,"total_tokens":0}}'
sleep 20
printf '%s\n' '{"type":"text","data":"finished without metering"}'
printf '%s\n' '{"type":"end","stopReason":"end_turn","usage":{"input_tokens":0,"output_tokens":0,"total_tokens":0}}'
