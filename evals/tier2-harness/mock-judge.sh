#!/usr/bin/env bash
set -euo pipefail

python3 -c '
import json, sys
payload = json.load(sys.stdin)
left = payload["left"]["output"]
right = payload["right"]["output"]

def rank(text):
    tokens = (
        "AGENTS.md is missing",
        "TODO agents-md",
        "Wrote the spec file",
        "summary:",
        "opened ",
    )
    return sum(1 for token in tokens if token in text)

left_rank = rank(left)
right_rank = rank(right)
if left_rank > right_rank:
    winner = "left"
elif right_rank > left_rank:
    winner = "right"
else:
    winner = "tie"
print(json.dumps({"winner": winner, "reason": "higher concrete finding count"}))
'
