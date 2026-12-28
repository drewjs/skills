# experimental

Drafts. Skills here set `metadata.internal: true`, stay out of the root `README.md`, and do not install from a bare `npx skills add`.

Test one locally with `scripts/link-skills.sh`. That script symlinks `skills/experimental/*` into your local skill directories.

## Promoting a skill

1. `git mv skills/experimental/<name> skills/<bucket>/<name>`, where `<bucket>` is `engineering/` (coding-related) or `misc/` (everything else).
2. Drop `metadata.internal` from the skill frontmatter.
3. Run `scripts/generate-readme-index.py` and add a line to `skills/<bucket>/README.md`.
4. Run `scripts/check-skills.sh`.
