---
name: ask-drew
description: Answer how these skills work, or recommend one skill or ordered flow and its install command.
disable-model-invocation: true
---

# ask-drew

Answer the question, or recommend one skill or an ordered flow plus its install command.

The workflow in `references/workflow.md` is optional. Never treat it as required.

1. Check which skills are installed. List `.agents/skills/`, `.claude/skills/`, `$HOME/.agents/skills/`, and `$HOME/.claude/skills/` once. Do not recurse.
2. Answer from the matching file under `references/`. Read a target `SKILL.md` only when that listing already showed it and the question needs more detail.
3. If the question is how something works, answer from those files. This skill is self-contained. Do not search the web or the wider filesystem for skill files.
4. If the question is what to run, name the skill or ordered flow first. Prefer an installed skill. Give the install command for any recommended skill that is missing.
5. Public install: `npx skills add drewjs/skills --skill <name>`. Personal skills are only `repo-doctor` and `setup-repo`: `npx skills add drewjs/skills --skill <name> -g`. `-g` on a public skill is only a global install.
6. If nothing in this repo fits, say that plainly and stop. Do not invent a skill, list the catalog, or offer a distant alternative.
7. Do not start the recommended work unless the user asks you to run it.

Use `references/catalog.md` for the skill list. Use `references/facts.md` for what each skill needs, writes or returns, whether it edits files, and when not to use it. Use `references/workflow.md` for how the optional workflow works and how to use it. Use `references/routing.md` to choose among similar skills. Use `references/pstack.md` when the question mentions pstack. Use `references/scaling.md` for solo work, a small team, many agents, or quota care.

Keep the answer short. Lead with the skill name, the how-it-works answer, or a plain statement that nothing fits.

Do not invent a skill that is absent from the catalog.
