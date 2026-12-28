#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
python3 -c 'import json,sys; print(json.dumps({"type":"text","data":sys.argv[1]}))' "$root"
printf '%s\n' '{"type":"end","stopReason":"end_turn"}'
