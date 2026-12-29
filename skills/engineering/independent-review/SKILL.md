---
name: independent-review
description: Review a change you did not write by trying to break it, and block only on findings a run reproduces.
disable-model-invocation: true
---

# independent-review

Review one change you did not write. Default the change to the one the user names.

This skill is optional. It is not a required step.

When pstack's `interrogate` is installed, use it. Do not duplicate that review. When `interrogate` is absent, run this skill alone.

Report findings. Do not edit the change under review.

A finding blocks only when a run reproduces it. Record the exact command, the output seen, and the output the intent requires. Anything not reproduced is at most a non-blocking note.

`No verified findings` is a valid result.

## Rounds

Maximum 2 rounds.

1. Round 1: try to break the change. Reproduce each suspected finding.
2. After fixes, round 2: recheck only the previous findings.
3. After round 2, stop. Name each remaining verified finding from the record, with its command, seen output, and required output. Do not re-review. Hand those findings to the user. Do not start a third round.

## Review

1. Read the intent: the ask, the change, and any stated required output.
2. Run the commands that would show the change is wrong.
3. For each finding, either reproduce it or drop it to a note.
4. Print verified findings with command, seen output, and required output. If none, print `No verified findings`.
5. End by stating whether the change is blocked.
