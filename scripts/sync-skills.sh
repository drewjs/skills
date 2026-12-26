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

SOURCES="$ROOT/sources.json"
[ -f "$SOURCES" ] || fail "missing $SOURCES"
jq empty "$SOURCES" 2>/dev/null || fail "$SOURCES is not valid JSON"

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

while IFS= read -r entry; do
  [ -n "$entry" ] || continue
  name="$(jq -r '.name' <<<"$entry")"
  repo="$(jq -r '.repo' <<<"$entry")"
  path="$(jq -r '.path' <<<"$entry")"
  commit="$(jq -r '.commit' <<<"$entry")"
  license="$(jq -r '.license' <<<"$entry")"
  dest="$(jq -r '.dest' <<<"$entry")"

  [ -n "$name" ] && [ "$name" != "null" ] || fail "sources.json entry missing name"
  [ -n "$repo" ] && [ "$repo" != "null" ] || fail "sources.json entry '$name' missing repo"
  [ -n "$path" ] && [ "$path" != "null" ] || fail "sources.json entry '$name' missing path"
  [ -n "$commit" ] && [ "$commit" != "null" ] || fail "sources.json entry '$name' missing commit"
  [ -n "$license" ] && [ "$license" != "null" ] || fail "sources.json entry '$name' missing license"
  [ -n "$dest" ] && [ "$dest" != "null" ] || fail "sources.json entry '$name' missing dest"

  case "$dest" in
    skills/engineering/*|skills/misc/*) ;;
    *) fail "dest for '$name' must be under skills/engineering or skills/misc: $dest" ;;
  esac

  clone_dir="$ROOT/.scratch/sources/${repo//\//-}"
  ensure_clone "$repo" "$commit" "$clone_dir"

  src="$clone_dir/$path"
  [ -d "$src" ] || fail "upstream path missing for '$name': $repo@$commit:$path"
  [ -f "$src/SKILL.md" ] || fail "upstream SKILL.md missing for '$name': $path"
  [ -f "$clone_dir/LICENSE" ] || fail "upstream LICENSE missing for $repo@$commit"

  mkdir -p "$ROOT/.scratch"
  tmp="$(mktemp -d "$ROOT/.scratch/sync.XXXXXX")"
  cp -a "$src/." "$tmp/"
  cp "$clone_dir/LICENSE" "$tmp/LICENSE"
  jq -n \
    --arg repo "$repo" \
    --arg path "$path" \
    --arg commit "$commit" \
    --arg license "$license" \
    '{repo: $repo, path: $path, commit: $commit, license: $license}' \
    > "$tmp/SOURCE.json"

  dest_dir="$ROOT/$dest"
  rm -rf "$dest_dir"
  mkdir -p "$(dirname "$dest_dir")"
  mv "$tmp" "$dest_dir"
  echo "synced: $name -> $dest"
done < <(jq -c '.skills[]' "$SOURCES")
