# drewjs/skills

Personal skills aggregator. Install with the [skills](https://github.com/vercel-labs/skills) CLI.

- [Install](#install)
- [Reference](#reference)
- [Layout](#layout)
- [Development](#development)
- [License](#license)
- [Credits](#credits)

## Install

```bash
npx skills add drewjs/skills
```

List skills first with `npx skills add drewjs/skills --list`. A bare install takes only the public skills below. Personal, repo-local, and experimental skills stay hidden.

Install one personal skill globally:

```bash
npx skills add drewjs/skills --skill <name> -g
```

## Reference

<!-- skills-index:start -->
These split on one axis: who can invoke them. **User-invoked** skills run only when you type them. **Model-invoked** skills can also be reached for automatically when the task fits.

### Engineering

**User-invoked**

- **[ask-drew](skills/engineering/ask-drew/SKILL.md)**: Answer how these skills work, or recommend one skill or ordered flow and its install command.
- **[create-eval](skills/engineering/create-eval/SKILL.md)**: Build a blinded skill eval with a preregistered promote bar, a control arm, a holdout split, and a negative-control task.
- **[design-principles](skills/engineering/design-principles/SKILL.md)**: Write or update a short DESIGN-PRINCIPLES.md of project-specific tradeoffs, defaults, and hard invariants with enforceable checks.
- **[empirical-research](skills/engineering/empirical-research/SKILL.md)**: Investigate a new ask or idea against this repository's evidence and return one short checked recommendation.
- **[evolve-skill](skills/engineering/evolve-skill/SKILL.md)**: Turn a repeated evidenced skill failure into one measured edit, then keep or revert from the version comparison.
- **[independent-review](skills/engineering/independent-review/SKILL.md)**: Review a change you did not write by trying to break it, and block only on findings a run reproduces.
- **[project-goals](skills/engineering/project-goals/SKILL.md)**: Write or update a short GOALS.md of measurable project and subsystem goals in priority order.
- **[rank-backlog](skills/engineering/rank-backlog/SKILL.md)**: Rank the open work this repository actually has, with a reason for each rank tied to evidence you read.
- **[shift-left](skills/engineering/shift-left/SKILL.md)**: Run a structured engineering retro and propose moving late-caught bugs, manual checks, and prose rules into earlier deterministic checks.

**Model-invoked**

- **[pr](skills/engineering/pr/SKILL.md)**: Write a PR description with evidence, merge danger, and blast radius.

### Personal

Install with `npx skills add drewjs/skills --skill <name> -g`. Hidden from a bare install and from `--list`.

**User-invoked**

- **[repo-doctor](skills/personal/repo-doctor/SKILL.md)**: Audit a repository for agent docs, CI, lint, and local skills without editing files.
- **[setup-repo](skills/personal/setup-repo/SKILL.md)**: Bootstrap agent docs, local skills, lint, and CI for a repository.
<!-- skills-index:end -->

## Layout

- `skills/engineering/`: public, coding-related.
- `skills/misc/`: public, everything else.
- `skills/personal/`: machine-global personal skills. Marked internal. Hidden from bare install and `--list`.
- `skills/experimental/`: drafts. Marked internal. Never listed here.
- `evals/`: Tier 1 fixtures, Tier 2 specs, and the eval design notes.
- `sources.json`: pinned upstream copies for vendored skills.
- `PRINCIPLES.md`: the repo rules and the check that enforces each one.
- `reserved.txt`: slash-command and skill names this repo must not reuse.

## Development

- `.agents/skills/new-skill/`: scaffold a new experimental skill.
- `.agents/skills/pr/`, `.agents/skills/shift-left/`, `.agents/skills/create-eval/`, `.agents/skills/project-goals/`, `.agents/skills/design-principles/`, `.agents/skills/empirical-research/`, `.agents/skills/evolve-skill/`, `.agents/skills/independent-review/`, `.agents/skills/rank-backlog/`, and `.agents/skills/ask-drew/`: repo-local entry points for the public skills.
- `.agents/skills/repo-verify/`: drive the repo checks and install smoke test.
- `scripts/sync-skills.sh`: refresh vendored skills from `sources.json`.
- `scripts/link-skills.sh`: symlink experimental skills into local skill directories.
- `scripts/generate-readme-index.py`: rewrite the Reference index from shipped skill frontmatter. Vendored purpose lines may come from `index-overrides.json`. The same data writes `skills/engineering/ask-drew/references/catalog.md`.
- `scripts/check-skills.sh`: validate skills, provenance, tracks, the reserved-name gate, the README index, shell and Python syntax, and the install smoke test.
- `scripts/run-evals.sh`: run Tier 1 evals, or an on-demand paired A/B Tier 2 Grok run.

## License

MIT. Vendored skills keep their upstream license in each skill directory.

## Credits

Thanks to [Addy Osmani](https://x.com/addyosmani), [Boris Cherny](https://x.com/bcherny), [Lauren Tan (poteto)](https://x.com/poteto) ([pstack](https://github.com/cursor/plugins/tree/main/pstack)), and [Matt Pocock](https://x.com/mattpocockuk) ([skills](https://github.com/mattpocock/skills), vendored `pr` skill) for the ideas and upstream work that inspired this repo.
