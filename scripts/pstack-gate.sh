#!/usr/bin/env bash

pstack_reserved_file() {
  printf '%s\n' "$ROOT/pstack-reserved.txt"
}

is_pstack_reserved_name() {
  local name="$1"
  local reserved
  reserved="$(pstack_reserved_file)"
  [ -f "$reserved" ] || return 2
  case "$name" in
    principle-*) return 0 ;;
  esac
  grep -qx -- "$name" "$reserved"
}
