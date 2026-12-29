#!/usr/bin/env bash

reserved_file() {
  printf '%s\n' "$ROOT/reserved.txt"
}

reserved_groups() {
  printf '%s\n' grok-build pstack claude-code anthropic-skills vercel codex
}

is_reserved_group() {
  reserved_groups | grep -qx -- "$1"
}

trim_reserved_comment() {
  local text="$1"
  text="${text#\#}"
  text="${text#"${text%%[![:space:]]*}"}"
  text="${text%"${text##*[![:space:]]}"}"
  printf '%s\n' "$text"
}

reserved_source_for_name() {
  local name="$1"
  local reserved line source="" comment
  reserved="$(reserved_file)"
  [ -f "$reserved" ] || return 2
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      '') continue ;;
      \#*)
        comment="$(trim_reserved_comment "$line")"
        if is_reserved_group "$comment"; then
          source="$comment"
        fi
        continue
        ;;
    esac
    if [ "$line" = "$name" ]; then
      printf '%s\n' "$source"
      return 0
    fi
  done < "$reserved"
  case "$name" in
    principle-*)
      printf '%s\n' pstack
      return 0
      ;;
  esac
  return 1
}

is_reserved_name() {
  reserved_source_for_name "$1" >/dev/null
}

validate_reserved_file() {
  local reserved line source="" prev="" comment
  local seen_groups="" seen_names="" next_group
  reserved="$(reserved_file)"
  [ -f "$reserved" ] || return 2
  next_group="$(reserved_groups | head -n 1)"
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      '') continue ;;
      \#*)
        comment="$(trim_reserved_comment "$line")"
        if is_reserved_group "$comment"; then
          [ "$comment" = "$next_group" ] || return 1
          if [ -n "$seen_groups" ]; then
            printf '%s\n' "$seen_groups" | grep -qx -- "$comment" && return 1
          fi
          seen_groups="${seen_groups}${comment}"$'\n'
          source="$comment"
          prev=""
          next_group="$(reserved_groups | awk -v cur="$comment" 'found { print; exit } $0 == cur { found=1 }')"
        fi
        continue
        ;;
    esac
    [ -n "$source" ] || return 1
    printf '%s\n' "$line" | grep -Eq '^[a-z0-9][a-z0-9-]*$' || return 1
    if [ -n "$prev" ] && [ "$line" \< "$prev" ]; then
      return 1
    fi
    if [ -n "$seen_names" ]; then
      printf '%s\n' "$seen_names" | grep -qx -- "$line" && return 1
    fi
    seen_names="${seen_names}${line}"$'\n'
    prev="$line"
  done < "$reserved"
  [ -z "$next_group" ] || return 1
  return 0
}

assert_no_stale_reserved_token() {
  local needle hits
  needle="pstack"
  needle="${needle}-reserved"
  hits="$(
    grep -RIn --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.scratch \
      -- "$needle" "$ROOT" || true
  )"
  [ -z "$hits" ] || {
    printf '%s\n' "$hits" >&2
    return 1
  }
}
