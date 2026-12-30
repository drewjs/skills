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
- **[design-principles](skills/engineering/design-principles/SKILL.md)**: Write or update DESIGN-PRINCIPLES.md of project-specific tradeoffs, defaults, and hard invariants with enforceable checks.
- **[empirical-research](skills/engineering/empirical-research/SKILL.md)**: Investigate a new ask or idea against this repository's evidence and return one checked recommendation.
- **[planted-bugs](skills/engineering/planted-bugs/SKILL.md)**: Show whether this repo's checks would catch a bug by planting patches in a disposable copy.
- **[project-goals](skills/engineering/project-goals/SKILL.md)**: Write or update GOALS.md of measurable project and subsystem goals in priority order.
- **[rank-backlog](skills/engineering/rank-backlog/SKILL.md)**: Rank the open work this repository actually has, with a reason for each rank tied to evidence you read.
- **[ui-cleanup](skills/engineering/ui-cleanup/SKILL.md)**: Clean up a finished screen that looks generic, keeping the existing brand, tokens, and components.

**Model-invoked**

- **[pr](skills/engineering/pr/SKILL.md)**: Write a PR description with evidence, merge danger, and blast radius.

### Personal

Install with `npx skills add drewjs/skills --skill <name> -g`. Hidden from a bare install and from `--list`.

**User-invoked**

- **[setup-repo](skills/personal/setup-repo/SKILL.md)**: Bootstrap agent docs, local skills, lint, and CI for a repository.

**Model-invoked**

- **[writing-for-agents](skills/personal/writing-for-agents/SKILL.md)**: Writing documents for agents. Use when creating or editing skills, or modifying AGENTS.md or CLAUDE.md.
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
- `.agents/skills/pr/`, `.agents/skills/create-eval/`, `.agents/skills/project-goals/`, `.agents/skills/design-principles/`, `.agents/skills/empirical-research/`, `.agents/skills/rank-backlog/`, `.agents/skills/planted-bugs/`, `.agents/skills/ask-drew/`, `.agents/skills/ui-cleanup/`, and `.agents/skills/writing-for-agents/`: repo-local entry points for the shipped skills.
- `.agents/skills/repo-verify/`: drive the repo checks and install smoke test.
- `scripts/sync-skills.sh`: refresh vendored skills from `sources.json`.
- `scripts/link-skills.sh`: symlink experimental skills into local skill directories.
- `scripts/generate-readme-index.py`: rewrite the Reference index from shipped skill frontmatter. Vendored purpose lines may come from `index-overrides.json`. The same data writes `skills/engineering/ask-drew/references/catalog.md`.
- `scripts/check-skills.sh`: validate skills, provenance, tracks, the reserved-name gate, the README index, shell and Python syntax, and the install smoke test.
- `scripts/run-evals.sh`: run Tier 1 evals, or an on-demand paired A/B Tier 2 Grok run.

## License

MIT. Vendored skills keep their upstream license in each skill directory.

## Credits

Thanks to [Addy Osmani](https://x.com/addyosmani), [Boris Cherny](https://x.com/bcherny), [Lauren Tan (poteto)](https://x.com/poteto) ([pstack](https://github.com/cursor/plugins/tree/main/pstack)), and [Matt Pocock](https://x.com/mattpocockuk) ([skills](https://github.com/mattpocock/skills)) for the ideas and upstream work that inspired this repo.

[`ui-cleanup`](skills/engineering/ui-cleanup/SKILL.md) draws on [Una Kravets' unslop-ui](https://github.com/una/unslop-ui/tree/c8b18b584a1af490132067fb710a87f09b183c40/skills/unslop-ui) (MIT) and gkurttech's [How to unslop your UI](https://x.com/gkurttech/status/2136014514784989589) series.

Vendored skills:

- [`pr`](https://github.com/mattpocock/skills/tree/main/skills/engineering/pr)
- [`writing-for-agents`](https://github.com/mattpocock/skills/tree/main/skills/productivity/writing-for-agents)
