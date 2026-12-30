---
name: new-skill
description: Scaffold or edit a skill in this repo.
disable-model-invocation: true
metadata:
  internal: true
---

# new-skill

Read `.agents/skills/writing-for-agents/SKILL.md` and `.agents/skills/writing-for-agents/SKILL-MECHANICS.md` first. Apply them whenever this skill drafts or edits a `SKILL.md`. Those files ship in this clone.

1. Interview the user, one question at a time:
   - What is the skill's purpose?
   - What is its trigger, who invokes it, and when?
   - Must the agent be able to reach it autonomously?

2. Default to user-invoked: `disable-model-invocation: true`, one-line human-facing description. Only produce a model-invoked skill (omit `disable-model-invocation`, write a rich trigger-phrased description) if the user says the agent must reach it on its own, or another skill must reach it.

3. Scaffold to `skills/experimental/<kebab-name>/SKILL.md`. Never write into `skills/engineering/` or any other public bucket. `name:` in the frontmatter must equal the directory name, kebab-case. Include:

   ```yaml
   metadata:
     internal: true
   ```

   Single `SKILL.md` only. No extra files unless the user explicitly asks for them.

4. Never edit any `README.md`. Promotion is a separate, deliberate act.

5. Run `scripts/check-skills.sh` before finishing. Report its result.

6. Finish by printing exactly two things:
   - How to test it: run `scripts/link-skills.sh`, then invoke the skill by name in a new session.
   - The promote checklist: `git mv` into a public bucket, `skills/engineering/` (coding-related) or `skills/misc/` (everything else), drop `metadata.internal`, run `scripts/generate-readme-index.py`, add a line to the bucket's `README.md`, re-run `scripts/check-skills.sh`.
