# Comment allowlist

The checker keeps a comment only when it matches this list. Everything else fails, including `/** */`.

Allowed:

- Line 1 shebang
- Line 1 SPDX or license header: `SPDX-License-Identifier:`, `Copyright (c)`, `Copyright ©`, `Copyright <year>`, or `Licensed under`. A shebang on line 1 lets the header sit on line 2
- Line 1 `/// <reference`, or line 2 after a shebang
- `// prettier-ignore` and `// oxfmt-ignore`
- `oxlint-disable` or `oxlint-disable-next-line` with `<rule> -- <reason>`, and only when `<rule>` is on the repo allowlist
- `@ts-expect-error <reason>` only under test paths, and only when the repo sets `allowTsExpectErrorInTests`
- `EXTERNAL: <why> <https link>`

Banned even when Comment Sicko would keep them:

- Public API doc comments. Sicko keeps those. This checker bans JSDoc
- Bare issue or RFC links. Sicko keeps those. This checker requires `EXTERNAL:` plus an https URL
- Lint suppressions that survive a rule lookup. This checker requires oxlint-disable, an allowlisted rule, and a reason
- `@ts-ignore` and `@ts-nocheck`
- `@ts-expect-error` outside opted-in tests

Sicko also treats `@ts-expect-error` as suspect. The mapping allows it in tests after an explicit opt-in.

`--update-baseline` only shrinks. `--init-baseline` writes the current findings when the baseline is missing or empty. `--force` is required to overwrite a non-empty baseline. `--ratchet-against <git-ref>` fails if any `(file, text)` occurrence count grew relative to that ref.
