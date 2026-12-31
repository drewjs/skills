#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%s\n' 'Setting token details for client token ring {"usedTokens":1,"maxTokens":256000,"inputTokens":1,"outputTokens":0,"cacheReadTokens":0,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"
python3 -c 'import json,os; print(json.dumps({"type":"text","data":"OLDPWD=%s HOME=%s GROK_HOME=%s" % (os.environ.get("OLDPWD",""), os.environ.get("HOME",""), os.environ.get("GROK_HOME",""))}))'
printf '%s\n' '{"type":"end","stopReason":"end_turn"}'
