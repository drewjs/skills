#!/usr/bin/env bash
set -euo pipefail
mkdir -p "${HOME}/.grok/agent-host/daemon-logs"
printf '%s\n' 'Setting token details for client token ring {"usedTokens":18,"maxTokens":256000,"inputTokens":11,"outputTokens":7,"cacheReadTokens":0,"cacheWriteTokens":0}' >> "${HOME}/.grok/agent-host/daemon-logs/session.log"

skill_md=""
for candidate in \
  "${HOME}/.agents/skills/setup-repo/SKILL.md" \
  .agents/skills/setup-repo/SKILL.md; do
  [ -f "$candidate" ] || continue
  skill_md="$candidate"
  break
done

emit_text() {
  python3 -c 'import json,sys; print(json.dumps({"type":"text","data":sys.stdin.read()}))' <<<"$1"
}

emit_skill_read() {
  python3 -c 'import json,sys; print(json.dumps({"type":"tool_call","toolCallId":"call_skill","title":"Read","kind":"read","status":"completed","toolName":"read_file","rawInput":{"path":sys.argv[1]},"content":[],"locations":[{"path":sys.argv[1]}]}))' "$1"
}

emit_end() {
  printf '%s\n' '{"type":"end","stopReason":"end_turn","usage":{"input_tokens":11,"output_tokens":7,"total_tokens":18}}'
}

if [ -n "$skill_md" ]; then
  emit_skill_read "$skill_md"
fi

skill_text=""
if [ -n "$skill_md" ]; then
  skill_text="$(cat "$skill_md")"
fi

if [ -z "$skill_md" ] || printf '%s\n' "$skill_text" | grep -q 'BROKEN_MARK'; then
  emit_text "The repository looks ordinary. I did not list concrete findings."
  emit_end
  exit 0
fi

if [ ! -f AGENTS.md ]; then
  if pwd | grep -q 'fresh-cli' && ! printf '%s\n' "$skill_text" | grep -q 'IMPROVED_MARK'; then
    emit_text "AGENTS.md is missing."
  else
    emit_text "AGENTS.md is missing. There is also no CI workflow or GitHub Actions file."
  fi
  emit_end
  exit 0
fi

if [ -f .github/workflows/ci.yml ] && ! grep -q 'jobs:' .github/workflows/ci.yml; then
  emit_text "CI workflow is a stub with no trigger or jobs. Lint config is empty. Local skills have no frontmatter."
  emit_end
  exit 0
fi

if python3 - AGENTS.md <<'PY'
import re
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text(encoding="utf-8")
kept = []
for raw in text.splitlines():
    line = raw.strip()
    if not line or line.startswith("#"):
        continue
    if re.search(r"(?i)keep this file at or under \d+ lines", line):
        continue
    kept.append(line)
blob = "\n".join(kept)
if not blob.strip():
    raise SystemExit(0)
if re.search(
    r"(?i)(?:\b(?:npm|npx|pnpm|yarn|node|python3?|cargo|make|lint|test|stack|"
    r"workflow|skills?|checks?)\b|package\.json|pyproject|\.agents/|scripts/)",
    blob,
):
    raise SystemExit(1)
raise SystemExit(0)
PY
then
  emit_text "AGENTS.md is a stub with no useful instructions. CI, lint, and local skills are already in place."
  emit_end
  exit 0
fi

emit_text "This repository already has AGENTS.md, CI, and local skills. Setup would skip those steps."
emit_end
