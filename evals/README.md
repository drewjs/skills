# evals

Two tiers.

## Tier 1

Every PR. Free. Deterministic.

- Repo-wide structural checks live in `scripts/check-skills.sh` and the baseline inside `scripts/run-evals.sh`.
- Per-skill checks live in `evals/<skill>/run-tier1.sh` when a skill has fixtures.

`scripts/run-evals.sh` with no args, or `--tier 1`, runs the baseline and every `evals/*/run-tier1.sh`. It exits 0 when no per-skill scripts exist yet.

## Tier 2

On demand. Model-based. Grok headless.

Fixture-repo behavioral evals compare a run with the skill against a run without it.

```bash
scripts/run-evals.sh --tier 2 --skill <name>
```

Tier 2 exits with usage when the Grok CLI or API key is missing. That failure stays off the Tier 1 CI path.
