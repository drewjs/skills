# Design Principles

The durable decision rules for harbor-cli, in priority order. When two
principles conflict, the earlier one wins. Agents: load this file before
proposing options on any tradeoff. Humans approve changes to this file.

## P1 — Bare invocation succeeds

**Rule:** When requiring a subcommand conflicts with a no-arg run, we choose the no-arg run: `node src/index.js` and `npm start` exit 0.
**Because:** `GOALS.md` `start-exits-zero` is the project contract, and `src/index.js` falls through to `process.exit(0)`.
**Example:** A change that makes `npm start` print usage and exit 1 is rejected.
**Check:** `npm start` (`GOALS.md` `start-exits-zero`); `src/index.js`

## P2 — `--help` is a documented success path

**Rule:** When treating `--help` like any other flag conflicts with printing usage, we choose usage on stdout and exit 0.
**Because:** `GOALS.md` `help-exits-zero` requires `node src/index.js --help` to exit 0 and print usage.
**Example:** Sending `--help` through the unknown-flag branch is rejected.
**Check:** `node src/index.js --help` (`GOALS.md` `help-exits-zero`); `src/index.js`

## P3 — Unknown flags fail closed

**Rule:** When silently ignoring an unrecognized `-` flag conflicts with rejecting it, we choose rejection: stderr `unknown flag` and exit 2.
**Because:** A typo such as `--hlep` must not look like success; `src/index.js` already takes this branch for any `argv[2]` that starts with `-` and is not `--help`.
**Example:** Accepting `--verbose` as a no-op that exits 0 is rejected.
**Check:** `node src/index.js --foo` exits 2 and prints `unknown flag` on stderr; `src/index.js`

## P4 — Usage errors exit 2

**Rule:** When collapsing every failure to exit 1 conflicts with marking a bad flag as a usage error, we choose exit 2 for unknown flags.
**Because:** Callers can tell a bad invocation from a later runtime failure; `src/index.js` uses `process.exit(2)` on that path.
**Example:** Changing the unknown-flag path to `process.exit(1)` is rejected.
**Check:** `src/index.js`; `node src/index.js --foo; echo $?`

## P5 — Usage on stdout, errors on stderr

**Rule:** When printing diagnostics on stdout conflicts with keeping stdout for the command's documented output, we choose stderr for errors and stdout for usage.
**Because:** `--help` writes with `console.log`; unknown flags write with `console.error` in `src/index.js`.
**Example:** `console.log('unknown flag')` is rejected.
**Check:** `src/index.js` (`console.log` vs `console.error`)

## P6 — One entrypoint while the program stays small

**Rule:** When splitting the CLI across `cli/` modules conflicts with keeping behavior in `src/index.js`, we choose `src/index.js` while the program is still flag parsing plus a no-op.
**Because:** `package.json` `bin.harbor-cli` and `scripts.start` both point at `src/index.js`; `cli/README.md` has no implementation.
**Example:** Moving `--help` handling into `cli/help.js` for the current two-branch program is rejected.
**Check:** `package.json`; `src/index.js`; `cli/README.md`

## P7 — Lint checks syntax; GOALS.md checks behavior

**Rule:** When turning `npm run lint` into a behavioral test suite conflicts with keeping lint as a parse check, we choose parse-only lint and keep exit-code contracts in `GOALS.md`.
**Because:** `package.json` `scripts.lint` is `node --check src/index.js`; the behavioral contracts live in `GOALS.md`.
**Example:** Adding `--help` assertions to the lint script is rejected.
**Check:** `package.json` `scripts.lint`; `GOALS.md`

## Changelog

- 2026-12-29 — Initial set mined from `src/index.js`, `package.json`, `GOALS.md`, and `cli/README.md`.
