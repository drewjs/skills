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

## evolve-skill

- Needs: a named skill and evidence of a repeated problem.
- Returns: one skill edit, the version-comparison numbers, and keep, revert, or rerun.
- Edits files: yes.
- Do not use: for a one-off complaint, a vendored skill, or a failure a check would catch.

## independent-review

- Needs: a change the reviewer did not write.
- Returns: verified findings, or `No verified findings`. Unreproduced suspicions stay notes.
- Edits files: no.
- Do not use: when pstack `interrogate` is installed, as a required step, or to edit the change.

## rank-backlog

- Needs: the target repository and the open-work list it already has. Read a goals file when one exists.
- Returns: a ranked list with a reason for each rank, plus what was dropped or could not be ranked.
- Edits files: no.
- Do not use: to start the work, edit files, close issues, invent items, or invent impact numbers.

## project-goals

- Needs: the target repository.
- Writes: `GOALS.md`.
- Edits files: yes.
- Do not use: to write design principles or research notes.

## shift-left

- Needs: the target repository.
- Returns: ranked proposals. The scan stays read-only until the user approves a change.
- Edits files: only after the user approves.
- Do not use: to write goals or principles.

## pr

- Needs: the change and its evidence.
- Returns: a PR body.
- Edits files: no.
- Do not use: to implement the change.

## repo-doctor

- Needs: the target repository.
- Returns: audit findings.
- Edits files: no.
- Do not use: to bootstrap or apply setup.

## setup-repo

- Needs: the target repository.
- Writes: agent docs, lint, CI, and local skills named in the plan.
- Edits files: yes.
- Do not use: for a read-only audit.
