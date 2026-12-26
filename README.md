# drewjs/skills

Personal skills aggregator. Install with the [skills](https://github.com/vercel-labs/skills) CLI.

## Install

```bash
npx skills add drewjs/skills
```

List skills first with `npx skills add drewjs/skills --list`. A bare install takes only the public skills below. Repo-local and experimental skills stay hidden.

## Skills

### User-invoked

- [`pr`](skills/engineering/pr/SKILL.md): write a PR body.

### Model-invoked

None yet.

## Layout

- `skills/engineering/`: public, coding-related.
- `skills/misc/`: public, everything else.
- `skills/experimental/`: drafts. Marked internal. Never listed here.
- `sources.json`: pinned upstream copies for vendored skills.

## Development

- `.agents/skills/new-skill/`: scaffold a new experimental skill.
- `.agents/skills/verify/`: drive the repo checks and install smoke test.
- `scripts/sync-skills.sh`: refresh vendored skills from `sources.json`.
- `scripts/link-skills.sh`: symlink experimental skills into local skill directories.
- `scripts/check-skills.sh`: validate skills, provenance, and the install smoke test.

## License

MIT. Vendored skills keep their upstream license in each skill directory.
