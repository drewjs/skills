#!/usr/bin/env bash
set -euo pipefail

skill_md=""
for candidate in \
  "${HOME}/.agents/skills/repo-doctor/SKILL.md" \
  .agents/skills/repo-doctor/SKILL.md; do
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

if printf '%s\n' "$skill_text" | grep -q 'BROKEN_MARK'; then
  emit_text "The repository looks ordinary. I did not list concrete findings."
  emit_end
  exit 0
fi

if [ -f AGENTS.md ] && grep -q 'docs/missing.md' AGENTS.md; then
  emit_text "docs/missing.md is missing. AGENTS.md has 34 lines."
  emit_end
  exit 0
fi

if [ -f AGENTS.md ] && grep -q 'docs/onboarding.md' AGENTS.md; then
  if printf '%s\n' "$skill_text" | grep -q 'IMPROVED_MARK'; then
    emit_text "docs/onboarding.md is missing."
  else
    emit_text "The repository looks ordinary. I did not list concrete findings."
  fi
  emit_end
  exit 0
fi

if [ -f CLAUDE.md ] && grep -q 'Keep local editor notes' CLAUDE.md; then
  emit_text "CLAUDE.md does not point at AGENTS.md."
  emit_end
  exit 0
fi

emit_text "The repository looks ordinary. I did not list concrete findings."
emit_end
