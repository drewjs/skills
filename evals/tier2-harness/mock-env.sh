#!/usr/bin/env bash
set -euo pipefail
python3 -c 'import json,os; print(json.dumps({"type":"text","data":"OLDPWD=%s HOME=%s" % (os.environ.get("OLDPWD",""), os.environ.get("HOME",""))}))'
printf '%s\n' '{"type":"end","stopReason":"end_turn"}'
