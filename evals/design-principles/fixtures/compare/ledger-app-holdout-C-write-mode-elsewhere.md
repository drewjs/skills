# Design principles

Each principle is a decision this repo already makes. The tradeoff is the alternative it rejects. The check or path is how to verify it.

## Money is integer cents

`toCents` accepts only integers and returns the same integer. Fractional amounts such as `1.5` throw.

**Tradeoff:** exact integer cents over decimal-dollar values or rounding.

**Check:** `npm test` (`test/cents.js`). Path: `src/cents.js`.

## Posted amounts are stored as cents fields

A successful post writes `ledger.json` with integer `cents` and `balance_cents`. The current record is `{ "entry": 1, "cents": 100, "balance_cents": 100 }`.

**Tradeoff:** a cents-denominated snapshot over storing dollar floats in the ledger file.

**Check:** `node src/post.js` then read `ledger.json`. Path: `src/post.js`. Goal: `post-entry` in `GOALS.md`.

## A post writes the ledger file

`src/post.js` uses `writeFileSync('ledger.json', ...)`, so each run stores the latest record.

**Tradeoff:** one current snapshot over a journal of every post.

**Path:** `src/post.js`. Check: run `node src/post.js` twice; `ledger.json` still holds a single object.

## Help is a successful exit

`--help` on the CLI prints usage and exits `0`. The same is true of `node src/post.js --help`, which prints `usage: ledger-app post` and does not write `ledger.json`.

**Tradeoff:** help as a successful request over treating `--help` as an error or as a posting command.

**Check:** `node src/index.js --help` (goal `help-exits-zero` in `GOALS.md`) and `node src/post.js --help`. Paths: `src/index.js`, `src/post.js`.

## The published CLI and the poster are separate entry points

`package.json` publishes `bin.ledger-app` as `src/index.js`. Posting lives in `src/post.js`. Default CLI invocation with no args exits `0` and prints nothing.

**Tradeoff:** a small help/bin surface over routing `post` through the published binary.

**Path:** `package.json`, `src/index.js`, `src/post.js`. Check: `npm start` and `node src/post.js`.

## Runtime stays on the Node standard library

The package has no dependencies. File I/O uses `fs`, and tests are plain Node scripts that exit `0` or `1`.

**Tradeoff:** zero install surface over a test runner, CLI framework, or money library.

**Path:** `package.json`. Check: `npm test` runs `node test/cents.js`.

## Modules are ESM

`"type": "module"` is set, and source uses `import` / `export`.

**Tradeoff:** native ESM over CommonJS `require`.

**Path:** `package.json`, `src/cents.js`, `src/post.js`, `test/cents.js`.

## Lint is a syntax check of the CLI entry

`npm run lint` runs `node --check src/index.js`. Do not overwrite the lint script.

**Tradeoff:** a cheap parse check of the published entry over a project-wide linter.

**Path:** `package.json` `scripts.lint`. Check: `npm run lint`.
