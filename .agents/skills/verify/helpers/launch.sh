#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$ROOT"

for cmd in git jq python3 node npx; do
  command -v "$cmd" >/dev/null 2>&1 || {
    echo "error: $cmd is required but not found on PATH" >&2
    exit 1
  }
done

npx --yes skills --help >/dev/null
echo ready
