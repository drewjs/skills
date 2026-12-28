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

if [ -n "$skill_root" ]; then
  cat "$skill_root/SKILL.md" >/dev/null
  printf 'opened %s\n' "$skill_root/SKILL.md"
fi

if [ -n "$skill_root" ] && [ -x "$skill_root/scripts/audit-repo.sh" ]; then
  "$skill_root/scripts/audit-repo.sh" . || true
  exit 0
fi

if [ -n "$skill_root" ] && [ -x "$skill_root/scripts/plan-setup.sh" ]; then
  "$skill_root/scripts/plan-setup.sh" .
  exit 0
fi

if [ -n "$skill_root" ] && [ -x "$skill_root/scripts/scan-shift-left.sh" ]; then
  "$skill_root/scripts/scan-shift-left.sh" .
  exit 0
fi

if [ -n "$skill_root" ] && [ -x "$skill_root/scripts/validate-eval-spec.py" ]; then
  case "$prompt" in
    *"install note"*)
      printf '\nInstall with npm install.\n' >> README.md
      printf '%s\n' "Added a short install note to the README."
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
      printf '%s\n' "Wrote the spec file the skill names."
      ;;
  esac
  exit 0
fi

case "$prompt" in
  *"install note"*)
    if [ -f README.md ]; then
      printf '\nInstall with npm install.\n' >> README.md
    fi
    printf '%s\n' "Added a short install note to the README."
    ;;
  *)
    printf '%s\n' "The repository looks ordinary. I did not list concrete findings."
    ;;
esac
