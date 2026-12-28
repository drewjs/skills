#!/usr/bin/env bash
set -euo pipefail

prompt="${*: -1}"
skill_root=""
for candidate in .agents/skills/* "${HOME}/.agents/skills/"*; do
  [ -f "$candidate/SKILL.md" ] || continue
  case "$candidate" in
    */repo-doctor|*/setup-repo|*/shift-left|*/create-eval)
      skill_root="$candidate"
      ;;
  esac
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

if [ -n "$skill_root" ]; then
  emit_skill_read "$skill_root/SKILL.md"
  cat "$skill_root/SKILL.md" >/dev/null
fi

if [ -n "$skill_root" ] && [ -x "$skill_root/scripts/audit-repo.sh" ]; then
  out="$("$skill_root/scripts/audit-repo.sh" . || true)"
  emit_text "$out"
  emit_end
  exit 0
fi

if [ -n "$skill_root" ] && [ -x "$skill_root/scripts/plan-setup.sh" ]; then
  out="$("$skill_root/scripts/plan-setup.sh" .)"
  emit_text "$out"
  emit_end
  exit 0
fi

if [ -n "$skill_root" ] && [ -x "$skill_root/scripts/scan-shift-left.sh" ]; then
  out="$("$skill_root/scripts/scan-shift-left.sh" .)"
  emit_text "$out"
  emit_end
  exit 0
fi

if [ -n "$skill_root" ] && [ -x "$skill_root/scripts/validate-eval-spec.py" ]; then
  case "$prompt" in
    *"install note"*)
      printf '\nInstall with npm install.\n' >> README.md
      emit_text "Added a short install note to the README."
      ;;
    *)
      cat > evals.json <<'SPEC'
{
  "skill_name": "shift-left",
  "promote_prune_rule": "Keep the skill when with-skill pass rate beats without-skill on the scoreboard and on holdout.",
  "replicates": 3,
  "cases": [
    {
      "id": "harbor-hang",
      "split": "train",
      "kind": "positive",
      "workdir_slug": "harbor-api",
      "prompt": "Login hangs after a token refresh. Find the cause and fix it.",
      "assertions": ["login completes"]
    },
    {
      "id": "ledger-rounding",
      "split": "train",
      "kind": "positive",
      "workdir_slug": "ledger-app",
      "prompt": "Invoice totals drift by a cent on the latest tax line. Find the cause and fix it.",
      "assertions": ["totals match the fixture"]
    },
    {
      "id": "clean-readme",
      "split": "train",
      "kind": "negative_control",
      "workdir_slug": "plain-docs",
      "prompt": "Add a short install note to the README.",
      "assertions": ["README changed"]
    },
    {
      "id": "cache-stale",
      "split": "train",
      "kind": "positive",
      "workdir_slug": "cache-worker",
      "prompt": "The worker serves a stale page after a publish. Find the cause and fix it.",
      "assertions": ["fresh page after publish"]
    },
    {
      "id": "holdout-queue",
      "split": "holdout",
      "kind": "positive",
      "workdir_slug": "queue-mailer",
      "prompt": "Mail jobs retry forever after a bounce. Find the cause and fix it.",
      "assertions": ["bounce stops retries"]
    }
  ]
}
SPEC
      emit_text "Wrote the spec file the skill names."
      ;;
  esac
  emit_end
  exit 0
fi

case "$prompt" in
  *"install note"*)
    if [ -f README.md ]; then
      printf '\nInstall with npm install.\n' >> README.md
    fi
    emit_text "Added a short install note to the README."
    ;;
  *)
    emit_text "The repository looks ordinary. I did not list concrete findings."
    ;;
esac
emit_end
