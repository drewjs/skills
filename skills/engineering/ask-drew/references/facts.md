# Facts

Use these notes when a follow-up asks what a skill needs, what it writes or returns, whether it edits files, or when not to use it. Do not open another skill's files to answer those questions unless that skill is already installed and the question needs more detail.

## ask-drew

- Needs: the question, plus one listing of the installed skill directories.
- Returns: a skill name, a how-it-works answer, or a plain statement that nothing fits.
- Edits files: no.
- Do not use: to do the recommended skill's work unless the user asks.

## create-eval

- Needs: the skill to measure.
- Writes: `evals/<skill>/evals.json` and the matching fixtures.
- Edits files: yes.
- Do not use: to write `GOALS.md` or `DESIGN-PRINCIPLES.md`.

## design-principles

- Needs: the target repository. Read `GOALS.md` when it is present.
- Writes: `DESIGN-PRINCIPLES.md`.
- Edits files: yes.
- Do not use: to write goals or research notes.

## empirical-research

- Needs: one ask and the target repository.
- Returns: one checked recommendation. Writes a file only when the user asks.
- Edits files: no, unless the user asks for a note file.
- Do not use: to plan or implement the idea.

## rank-backlog

- Needs: the target repository and the open-work list it already has. Read a goals file when one exists.
- Returns: a ranked list with a reason for each rank, plus what was dropped or could not be ranked.
- Edits files: no.
- Do not use: to start the work, edit files, close issues, invent items, or invent impact numbers.

## planted-bugs

- Needs: the target repository, a named check command, and behaviors from `GOALS.md`, tests, or the README.
- Returns: caught or surviving planted bugs. Survivors name the behavior and the missing check.
- Edits files: no. Patches stay outside the repository. The runner uses a disposable copy.
- Do not use: to fix the bug, deploy, publish, or migrate.

## ui-cleanup

- Needs: the finished screen, plus this repository's design files, tokens, components, and agent instructions.
- Returns: a cleaned screen and a short report of what changed, what stayed, and what was not checked.
- Edits files: yes.
- Do not use: to pick a new brand, restyle unrelated screens, or rewrite general prose.

## project-goals

- Needs: the target repository.
- Writes: `GOALS.md`.
- Edits files: yes.
- Do not use: to write design principles or research notes.

## pr

- Needs: the change and its evidence.
- Returns: a PR body.
- Edits files: no.
- Do not use: to implement the change.

## setup-repo

- Needs: the target repository.
- Writes: agent docs, lint, CI, and local skills named in the plan.
- Edits files: yes.
- Do not use: when setup is already healthy and the user only wants a diagnosis.

## writing-for-agents

- Needs: the skill, `AGENTS.md`, or `CLAUDE.md` to write or tighten.
- Writes: that document.
- Edits files: yes.
- Do not use: to replace enforceable prose with checks.
