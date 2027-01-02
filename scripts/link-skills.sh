#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DESTS=("$HOME/.claude/skills" "$HOME/.agents/skills")

resolve() {
  perl -MCwd -e 'print Cwd::abs_path(shift @ARGV) // ""' "$1"
}

is_under_root() {
  case "$1" in
    "$ROOT"|"$ROOT"/*) return 0 ;;
    *) return 1 ;;
  esac
}

refuse_clobber() {
  local target="$1"
  if [ -e "$target" ] && [ ! -L "$target" ]; then
    echo "error: $target already exists as a non-symlink; refusing to overwrite or remove it" >&2
    exit 1
  fi
}

remove_owned_link() {
  local target="$1"
  [ -L "$target" ] || {
    echo "error: refusing to remove $target because it is not a symlink owned by this repo" >&2
    exit 1
  }
  local target_resolved
  target_resolved="$(resolve "$target")"
  if ! is_under_root "$target_resolved"; then
    echo "error: refusing to remove $target because it does not resolve inside this repo" >&2
    exit 1
  fi
  rm "$target"
}

shopt -s nullglob
candidates=("$ROOT"/skills/experimental/*/SKILL.md)
shopt -u nullglob

if [ ${#candidates[@]} -eq 0 ]; then
  echo "no experimental skills to link"
  exit 0
fi

for dest in "${DESTS[@]}"; do
  mkdir -p "$dest"

  if [ -L "$dest" ]; then
    dest_resolved="$(resolve "$dest")"
    if is_under_root "$dest_resolved"; then
      echo "error: $dest is a symlink resolving inside this repo ($dest_resolved); refusing to link into it" >&2
      exit 1
    fi
  fi
done

for skill_md in "${candidates[@]}"; do
  dir="$(dirname "$skill_md")"
  name="$(basename "$dir")"

  for dest in "${DESTS[@]}"; do
    target="$dest/$name"
    refuse_clobber "$target"

    if [ -e "$target" ] || [ -L "$target" ]; then
      if [ -L "$target" ]; then
        target_resolved="$(resolve "$target")"
      else
        target_resolved=""
      fi

      if [ -L "$target" ] && is_under_root "$target_resolved"; then
        remove_owned_link "$target"
        ln -s "$dir" "$target"
        echo "linked: $target -> $dir"
      else
        echo "error: $target already exists (points to ${target_resolved:-a non-symlink entry}); rename your skill or remove that entry" >&2
        exit 1
      fi
      continue
    fi

    ln -s "$dir" "$target"
    echo "linked: $target -> $dir"
  done
done
