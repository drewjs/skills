# Design Principles

The durable decision rules for ledger-app, in priority order. When two
principles conflict, the earlier one wins. Load this file before proposing
options on any tradeoff. Humans approve changes to this file.

## P1 — Integer cents are the only money type

**Rule:** When accepting decimal dollars or floating amounts conflicts with exact integer cents, we choose integer cents.
**Because:** `src/cents.js` throws unless `Number.isInteger(value)`, and `src/post.js` persists `cents` and `balance_cents` as integers. A float in the ledger is already a wrong balance.
**Example:** Storing `$1.50` as `1.5` so the CLI can take dollar input is rejected; the stored value must be `150` cents.
**Check:** `npm test` (`node test/cents.js`); implementation in `src/cents.js`.

## P2 — Invalid amounts fail closed

**Rule:** When coercing, rounding, or parsing a bad amount conflicts with rejecting it, we reject it.
**Because:** `toCents` throws `cents must be an integer` for non-integers instead of guessing. Silent coercion would post the wrong balance.
**Example:** Rounding `1.5` to `2`, or accepting the string `'100'` via `Number('100')`, is rejected unless a later explicit parser sits in front of `toCents`.
**Check:** `src/cents.js`; `test/cents.js` requires `toCents(1.5)` to throw.

## P3 — `toCents` validates cents; it does not convert dollars

**Rule:** When treating `toCents` as a dollar-to-cent converter conflicts with treating it as an integer-cent validator, we choose the validator.
**Because:** `test/cents.js` asserts `toCents(100) === 100`. Multiplying by 100 would scale every existing integer amount by two orders of magnitude.
**Example:** Changing `toCents(1)` to return `100` because "1 dollar is 100 cents" is rejected. `1` already means one cent.
**Check:** `test/cents.js`; `src/cents.js`.

## P4 — A successful post writes `ledger.json`

**Rule:** When a post that only prints or returns an entry conflicts with persisting `ledger.json`, we persist `ledger.json`.
**Because:** GOALS.md `post-entry` is that `node src/post.js` writes `ledger.json`. The writer lives in `src/post.js`.
**Example:** Making `src/post.js` log the entry and skip `writeFileSync('ledger.json', ...)` is rejected even if stdout looks correct.
**Check:** `node src/post.js` then read `ledger.json`; GOALS.md `post-entry`.

## P5 — `--help` prints usage and exits 0

**Rule:** When treating `--help` as an error or unknown flag conflicts with printing usage and exiting 0, we print usage and exit 0.
**Because:** GOALS.md `help-exits-zero` requires `node src/index.js --help` to exit 0 and print usage. `src/post.js` uses the same contract with `usage: ledger-app post`.
**Example:** Exiting 1 from `--help` because no ledger command ran is rejected.
**Check:** `node src/index.js --help`; `node src/post.js --help`; GOALS.md `help-exits-zero`.

## P6 — Runtime stays on Node built-ins

**Rule:** When adding an npm dependency for money, CLI parsing, or file I/O conflicts with using Node built-ins, we use Node built-ins.
**Because:** `package.json` declares no dependencies. `src/post.js` uses `fs`; the rest uses `process` and plain JS. A new package would sit on the ledger's write path.
**Example:** Adding `decimal.js` or `commander` to parse amounts or flags is rejected while the current integer and argv checks still fit in `src/`.
**Check:** `package.json` has no `dependencies` or `devDependencies`.

## P7 — Persisted money fields name their unit

**Rule:** When a generic `balance` or `amount` field conflicts with an explicit cents field, we use the cents field.
**Because:** `src/post.js` writes `cents` and `balance_cents`. A reader of `ledger.json` should not have to guess whether `100` means dollars or cents.
**Example:** Renaming `balance_cents` to `balance` and writing `1.00` is rejected.
**Check:** `src/post.js`; after `node src/post.js`, `ledger.json` contains `cents` and `balance_cents`.

## Changelog

- 2026-12-29 — Initial set mined from `src/cents.js`, `src/post.js`, `src/index.js`, `test/cents.js`, `package.json`, and `GOALS.md`.
