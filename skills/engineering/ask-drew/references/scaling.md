# Scaling

Pick the smallest install that matches the work.

## Solo

Install the public skills. Invoke a skill by name. Skip the optional workflow unless it helps.

## Small team

Keep `GOALS.md` and `DESIGN-PRINCIPLES.md` in the repo when the team wants shared targets. Install personal skills globally with `--skill <name> -g`. One person can run `repo-doctor` or `setup-repo`. Others do not need those skills installed.

## Many agents

Guidance: add more agents only when three things are true. Work splits into independent slices. Checks are trustworthy. Verification does not depend on a human reading everything. Large agent counts are not a goal.

Give each agent one skill for one task. Do not install unused skills into every agent home. Keep `ask-drew` as a manual front door. Do not make the optional workflow mandatory for every agent.

## Quota care

Recommend one matching skill. Skip extra measurements. Tier 2 skill measurements stay on demand. Do not start the recommended work unless the user asks.
