#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PUBLIC_BUCKETS=(engineering misc)
INTERNAL_BUCKETS=(personal experimental)

fail() {
  echo "error: $1" >&2
  exit 1
}

command -v jq >/dev/null 2>&1 || fail "jq is required but not found on PATH"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

. "$ROOT/scripts/reserved-gate.sh"

realpath_py() {
  python3 -c 'import os,sys; print(os.path.realpath(sys.argv[1]))' "$1"
}

ROOT_README="$ROOT/README.md"
[ -f "$ROOT_README" ] || fail "missing $ROOT_README"
[ -f "$ROOT/AGENTS.md" ] || fail "missing $ROOT/AGENTS.md"
[ -f "$ROOT/PRINCIPLES.md" ] || fail "missing $ROOT/PRINCIPLES.md"
[ -d "$ROOT/skills/personal" ] || fail "missing $ROOT/skills/personal"
[ ! -e "$ROOT/.claude-plugin" ] || fail ".claude-plugin is not supported; this repo ships through the skills CLI only"
[ -f "$(reserved_file)" ] || fail "missing $(reserved_file)"
validate_reserved_file || fail "$(reserved_file) is invalid"
assert_no_stale_reserved_token || fail "stale reserved token is still present"
[ -x "$ROOT/scripts/test-reserved-gate.sh" ] || fail "missing executable scripts/test-reserved-gate.sh"
"$ROOT/scripts/test-reserved-gate.sh" || fail "reserved gate tests failed"

agents_lines="$(wc -l < "$ROOT/AGENTS.md" | tr -d ' ')"
[ "$agents_lines" -le 32 ] || fail "AGENTS.md has $agents_lines lines; cap is 32"

frontmatter_field() {
  local skill_md="$1" field="$2"
  python3 - "$skill_md" "$field" <<'PY'
import sys
from pathlib import Path

text = Path(sys.argv[1]).read_text()
field = sys.argv[2]
if not text.startswith("---"):
    sys.exit(1)
parts = text.split("---", 2)
if len(parts) < 3:
    sys.exit(1)

def unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value

name = None
description = None
internal = False
in_metadata = False
for raw in parts[1].splitlines():
    if not raw.strip() or raw.lstrip().startswith("#"):
        continue
    indent = len(raw) - len(raw.lstrip(" "))
    line = raw.strip()
    if indent == 0:
        in_metadata = line == "metadata:"
        if line.startswith("name:"):
            name = unquote(line.split(":", 1)[1])
        elif line.startswith("description:"):
            description = unquote(line.split(":", 1)[1])
        continue
    if in_metadata and indent > 0 and line.startswith("internal:"):
        value = unquote(line.split(":", 1)[1]).lower()
        internal = value in {"true", "1", "yes"}

if field == "internal":
    print("true" if internal else "false")
    sys.exit(0)
value = name if field == "name" else description if field == "description" else None
if not isinstance(value, str) or not value.strip():
    sys.exit(1)
print(value)
PY
}

is_public_realpath() {
  local real="$1"
  local bucket
  for bucket in "${PUBLIC_BUCKETS[@]}"; do
    case "$real" in
      "$ROOT/skills/$bucket"/*) return 0 ;;
    esac
  done
  return 1
}

is_internal_bucket_realpath() {
  local real="$1"
  local bucket
  for bucket in "${INTERNAL_BUCKETS[@]}"; do
    case "$real" in
      "$ROOT/skills/$bucket"/*) return 0 ;;
    esac
  done
  return 1
}

collect_skill_mds() {
  find "$ROOT/skills" -name SKILL.md
  if [ -d "$ROOT/.agents/skills" ]; then
    find -L "$ROOT/.agents/skills" -name SKILL.md
  fi
}

SEEN_NAMES="$(mktemp "${TMPDIR:-/tmp}/skills-names.XXXXXX")"
cleanup_seen() {
  rm -f "$SEEN_NAMES"
}
trap cleanup_seen EXIT

while IFS= read -r skill_md; do
  [ -n "$skill_md" ] || continue
  [ -f "$skill_md" ] || fail "missing $skill_md"

  dir_name="$(basename "$(dirname "$skill_md")")"
  fm_name="$(frontmatter_field "$skill_md" name)" || fail "$skill_md missing required string frontmatter name"
  frontmatter_field "$skill_md" description >/dev/null || fail "$skill_md missing required string frontmatter description"
  [ "$fm_name" = "$dir_name" ] || fail "$skill_md frontmatter name '$fm_name' != directory name '$dir_name'"

  reserved_status=0
  reserved_source="$(reserved_source_for_name "$fm_name")" || reserved_status=$?
  [ "$reserved_status" -ne 2 ] || fail "missing $(reserved_file)"
  [ "$reserved_status" -ne 0 ] || fail "skill name '$fm_name' collides with a reserved $reserved_source name"

  real="$(realpath_py "$skill_md")"
  prev="$(awk -F '\t' -v n="$fm_name" '$1 == n { print $2; exit }' "$SEEN_NAMES")"
  if [ -n "$prev" ] && [ "$prev" != "$real" ]; then
    fail "duplicate skill name '$fm_name': $prev and $real"
  fi
  if [ -z "$prev" ]; then
    printf '%s\t%s\n' "$fm_name" "$real" >> "$SEEN_NAMES"
  fi

  skill_real_dir="$(realpath_py "$(dirname "$skill_md")")"
  internal="$(frontmatter_field "$skill_md" internal)"
  if is_public_realpath "$skill_real_dir"; then
    [ "$internal" = "false" ] || fail "public skill $skill_md must not set metadata.internal"
    grep -q "$fm_name" "$ROOT_README" || fail "public skill '$fm_name' not mentioned in README.md"
    bucket="$(basename "$(dirname "$skill_real_dir")")"
    bucket_readme="$ROOT/skills/$bucket/README.md"
    [ -f "$bucket_readme" ] || fail "missing $bucket_readme"
    grep -q "$fm_name" "$bucket_readme" || fail "public skill '$fm_name' not mentioned in $bucket_readme"
  elif is_internal_bucket_realpath "$skill_real_dir"; then
    [ "$internal" = "true" ] || fail "$skill_md must set metadata.internal: true"
    case "$skill_real_dir" in
      "$ROOT/skills/personal"/*)
        grep -q "$fm_name" "$ROOT_README" || fail "personal skill '$fm_name' not mentioned in README.md"
        ;;
      "$ROOT/skills/experimental"/*)
        if grep -q "$fm_name" "$ROOT_README"; then
          fail "experimental skill '$fm_name' must not appear in README.md"
        fi
        ;;
    esac
  else
    case "$skill_real_dir" in
      "$ROOT/.agents/skills"/*)
        [ "$internal" = "true" ] || fail "$skill_md must set metadata.internal: true"
        ;;
      *)
        fail "$skill_md is not in a known skill bucket"
        ;;
    esac
  fi
done < <(collect_skill_mds | awk 'NF && !seen[$0]++')

SOURCES="$ROOT/sources.json"
if [ -f "$SOURCES" ]; then
  jq empty "$SOURCES" 2>/dev/null || fail "$SOURCES is not valid JSON"
  while IFS= read -r entry; do
    [ -n "$entry" ] || continue
    name="$(jq -r '.name' <<<"$entry")"
    repo="$(jq -r '.repo' <<<"$entry")"
    path="$(jq -r '.path' <<<"$entry")"
    commit="$(jq -r '.commit' <<<"$entry")"
    license="$(jq -r '.license' <<<"$entry")"
    dest="$(jq -r '.dest' <<<"$entry")"
    dest_dir="$ROOT/$dest"
    [ -f "$dest_dir/SKILL.md" ] || fail "sources.json entry '$name' missing $dest/SKILL.md"
    [ -f "$dest_dir/SOURCE.json" ] || fail "sources.json entry '$name' missing $dest/SOURCE.json"
    [ -f "$dest_dir/LICENSE" ] || fail "sources.json entry '$name' missing $dest/LICENSE"
    jq -e --arg repo "$repo" --arg path "$path" --arg commit "$commit" --arg license "$license" \
      '.repo == $repo and .path == $path and .commit == $commit and .license == $license' \
      "$dest_dir/SOURCE.json" >/dev/null \
      || fail "$dest/SOURCE.json does not match sources.json for '$name'"
    grep -q "Copyright" "$dest_dir/LICENSE" || fail "$dest/LICENSE missing upstream copyright notice"
    credit="https://github.com/${repo}/tree/main/${path}"
    credits="$(awk 'BEGIN{p=0} /^## Credits$/{p=1; next} p{print}' "$ROOT_README")"
    printf '%s\n' "$credits" | grep -Fq "$credit" \
      || fail "README Credits missing original link for sources.json entry '$name': $credit"
  done < <(jq -c '.skills[]' "$SOURCES")
  "$ROOT/scripts/sync-skills.sh" --check \
    || fail "vendored skill drifted from sources.json"
fi

[ -x "$ROOT/scripts/smoke-install.sh" ] || fail "missing executable scripts/smoke-install.sh"
[ -x "$ROOT/scripts/generate-readme-index.py" ] || fail "missing executable scripts/generate-readme-index.py"
python3 "$ROOT/scripts/generate-readme-index.py" --check \
  || fail "README.md skills index is out of date"
[ -x "$ROOT/scripts/check-ask-drew.py" ] || fail "missing executable scripts/check-ask-drew.py"
python3 "$ROOT/scripts/check-ask-drew.py" \
  || fail "ask-drew checks failed"

while IFS= read -r script; do
  [ -n "$script" ] || continue
  bash -n "$script" || fail "bash -n failed: $script"
done < <(find "$ROOT" \( -name .git -o -name node_modules -o -name .scratch \) -prune -o -type f -name '*.sh' -print)

while IFS= read -r py; do
  [ -n "$py" ] || continue
  PYTHONDONTWRITEBYTECODE=1 python3 -m py_compile "$py" \
    || fail "python3 -m py_compile failed: $py"
done < <(find "$ROOT" \( -name .git -o -name node_modules -o -name .scratch -o -name __pycache__ \) -prune -o -type f -name '*.py' -print)

if command -v shellcheck >/dev/null 2>&1; then
  while IFS= read -r script; do
    [ -n "$script" ] || continue
    shellcheck -x -S warning "$script" || fail "shellcheck failed: $script"
  done < <(find "$ROOT" \( -name .git -o -name node_modules -o -name .scratch \) -prune -o -type f -name '*.sh' -print)
fi

VALIDATOR="$ROOT/skills/engineering/create-eval/scripts/validate-eval-spec.py"
[ -x "$VALIDATOR" ] || fail "missing executable $VALIDATOR"
found_evals=0
for spec in "$ROOT"/evals/*/evals.json; do
  [ -f "$spec" ] || continue
  found_evals=1
  python3 "$VALIDATOR" "$spec" >/dev/null \
    || fail "validate-eval-spec.py rejected $spec"
  python3 - "$spec" <<'PY' || fail "$spec missing promote_rule"
import json, sys
raw = json.load(open(sys.argv[1], encoding="utf-8"))
rule = raw.get("promote_rule")
if not isinstance(rule, dict):
    raise SystemExit(1)
if rule.get("min_replicates", 0) < 2:
    raise SystemExit(1)
PY
done
[ "$found_evals" -eq 1 ] || fail "no evals/*/evals.json specs found"
if find "$ROOT/evals" -name tier2.json | grep -q .; then
  fail "superseded evals/*/tier2.json is still present"
fi

[ -x "$ROOT/scripts/check-eval-references.py" ] || fail "missing executable scripts/check-eval-references.py"
python3 "$ROOT/scripts/check-eval-references.py" \
  || fail "eval reference answers failed"

if [ "${CHECK_SKILLS_NESTED:-}" != 1 ]; then
  [ -x "$ROOT/scripts/test-check-skills.sh" ] || fail "missing executable scripts/test-check-skills.sh"
  "$ROOT/scripts/test-check-skills.sh" || fail "check-skills behavior tests failed"
  "$ROOT/scripts/smoke-install.sh"
fi

echo "ok: all skill checks passed"
