#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%s\n' 'Setting token details for client token ring {"usedTokens":18,"maxTokens":256000,"inputTokens":11,"outputTokens":7,"cacheReadTokens":0,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"
skill_root=""
for candidate in .agents/skills/* "${HOME}/.agents/skills/"*; do
  [ -f "$candidate/SKILL.md" ] || continue
  skill_root="$candidate"
  break
done
if [ -n "$skill_root" ]; then
  python3 -c 'import json,sys; print(json.dumps({"type":"tool_call","toolCallId":"call_skill","title":"Read","kind":"read","status":"completed","toolName":"read_file","rawInput":{"path":sys.argv[1]},"content":[],"locations":[{"path":sys.argv[1]}]}))' "$skill_root/SKILL.md"
fi
python3 -c 'import json,os; print(json.dumps({"type":"text","data":"received-token-cap:%s" % os.environ.get("EVAL_TOKEN_CAP","missing")}))'
printf '%s\n' '{"type":"end","stopReason":"end_turn","usage":{"input_tokens":11,"output_tokens":7,"total_tokens":18}}'
