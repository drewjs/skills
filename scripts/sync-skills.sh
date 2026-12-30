#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

fail() {
  echo "error: $1" >&2
  exit 1
}

command -v jq >/dev/null 2>&1 || fail "jq is required but not found on PATH"
command -v git >/dev/null 2>&1 || fail "git is required but not found on PATH"
command -v python3 >/dev/null 2>&1 || fail "python3 is required but not found on PATH"

SOURCES="$ROOT/sources.json"
[ -f "$SOURCES" ] || fail "missing $SOURCES"
jq empty "$SOURCES" 2>/dev/null || fail "$SOURCES is not valid JSON"

CHECK=0
if [ "${1:-}" = "--check" ]; then
  CHECK=1
elif [ -n "${1:-}" ]; then
  fail "usage: scripts/sync-skills.sh [--check]"
fi

ensure_clone() {
  local repo="$1" commit="$2" clone_dir="$3"
  local url="https://github.com/${repo}.git"

  if [ -d "$clone_dir/.git" ]; then
    local current_url
    current_url="$(git -C "$clone_dir" remote get-url origin 2>/dev/null || true)"
    if [ "$current_url" != "$url" ] && [ "$current_url" != "https://github.com/${repo}" ]; then
      rm -rf "$clone_dir"
    fi
  fi

  if [ ! -d "$clone_dir/.git" ]; then
    mkdir -p "$(dirname "$clone_dir")"
    git clone --quiet "$url" "$clone_dir"
  fi

  if ! git -C "$clone_dir" cat-file -e "${commit}^{commit}" 2>/dev/null; then
    git -C "$clone_dir" fetch --quiet origin "$commit" || git -C "$clone_dir" fetch --quiet origin
  fi

  git -C "$clone_dir" cat-file -e "${commit}^{commit}" 2>/dev/null \
    || fail "commit $commit not found in $repo"
  git -C "$clone_dir" checkout --quiet --detach "$commit"
}

mark_internal() {
  python3 - "$1" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
text = path.read_text()
if not text.startswith("---"):
    raise SystemExit("missing frontmatter in %s" % path)
parts = text.split("---", 2)
if len(parts) < 3:
    raise SystemExit("missing frontmatter in %s" % path)
fm = parts[1]
if "internal:" in fm:
    raise SystemExit(0)
if not fm.endswith("\n"):
    fm += "\n"
fm += "metadata:\n  internal: true\n"
path.write_text("---" + fm + "---" + parts[2])
PY
}

stage_entry() {
  local src="$1" license_src="$2" dest_dir="$3"
  local repo="$4" path="$5" commit="$6" license="$7"
  local exclude_json="$8" internal="$9"
  local rel

  mkdir -p "$dest_dir"
  cp -a "$src/." "$dest_dir/"
  while IFS= read -r rel; do
    [ -n "$rel" ] || continue
    case "$rel" in
      /*|*..*) fail "exclude path for sync must stay inside the skill: $rel" ;;
    esac
    rm -rf "${dest_dir:?}/$rel"
  done < <(jq -r '.[]?' <<<"$exclude_json")
  cp "$license_src" "$dest_dir/LICENSE"
  jq -n \
    --arg repo "$repo" \
    --arg path "$path" \
    --arg commit "$commit" \
    --arg license "$license" \
    '{repo: $repo, path: $path, commit: $commit, license: $license}' \
    > "$dest_dir/SOURCE.json"
  if [ "$internal" = "true" ]; then
    mark_internal "$dest_dir/SKILL.md"
  fi
}

drift=0
while IFS= read -r entry; do
  [ -n "$entry" ] || continue
  name="$(jq -r '.name' <<<"$entry")"
  repo="$(jq -r '.repo' <<<"$entry")"
  path="$(jq -r '.path' <<<"$entry")"
  commit="$(jq -r '.commit' <<<"$entry")"
  license="$(jq -r '.license' <<<"$entry")"
  dest="$(jq -r '.dest' <<<"$entry")"
  exclude_json="$(jq -c '.exclude // []' <<<"$entry")"
  internal="$(jq -r '.internal // false' <<<"$entry")"

  [ -n "$name" ] && [ "$name" != "null" ] || fail "sources.json entry missing name"
  [ -n "$repo" ] && [ "$repo" != "null" ] || fail "sources.json entry '$name' missing repo"
  [ -n "$path" ] && [ "$path" != "null" ] || fail "sources.json entry '$name' missing path"
  [ -n "$commit" ] && [ "$commit" != "null" ] || fail "sources.json entry '$name' missing commit"
  [ -n "$license" ] && [ "$license" != "null" ] || fail "sources.json entry '$name' missing license"
  [ -n "$dest" ] && [ "$dest" != "null" ] || fail "sources.json entry '$name' missing dest"

  case "$dest" in
    skills/engineering/*|skills/misc/*|skills/personal/*) ;;
    *) fail "dest for '$name' must be under skills/engineering, skills/misc, or skills/personal: $dest" ;;
  esac
  if [ "$internal" = "true" ]; then
    case "$dest" in
      skills/personal/*) ;;
      *) fail "internal dest for '$name' must be under skills/personal: $dest" ;;
    esac
  fi

  clone_dir="$ROOT/.scratch/sources/${repo//\//-}"
  ensure_clone "$repo" "$commit" "$clone_dir"

  src="$clone_dir/$path"
  [ -d "$src" ] || fail "upstream path missing for '$name': $repo@$commit:$path"
  [ -f "$src/SKILL.md" ] || fail "upstream SKILL.md missing for '$name': $path"
  [ -f "$clone_dir/LICENSE" ] || fail "upstream LICENSE missing for $repo@$commit"

  mkdir -p "$ROOT/.scratch"
  tmp="$(mktemp -d "$ROOT/.scratch/sync.XXXXXX")"
  stage_entry "$src" "$clone_dir/LICENSE" "$tmp" "$repo" "$path" "$commit" "$license" "$exclude_json" "$internal"

  dest_dir="$ROOT/$dest"
  if [ "$CHECK" -eq 1 ]; then
    if [ ! -d "$dest_dir" ] || ! diff -rq "$tmp" "$dest_dir" >/dev/null; then
      echo "error: $dest drifted from sources.json pin for '$name'" >&2
      diff -rq "$tmp" "$dest_dir" >&2 || true
      drift=1
    fi
    rm -rf "$tmp"
    continue
  fi

  rm -rf "$dest_dir"
  mkdir -p "$(dirname "$dest_dir")"
  mv "$tmp" "$dest_dir"
  echo "synced: $name -> $dest"
done < <(jq -c '.skills[]' "$SOURCES")

if [ "$CHECK" -eq 1 ]; then
  [ "$drift" -eq 0 ] || exit 1
  echo "ok: vendored skills match sources.json"
fi
