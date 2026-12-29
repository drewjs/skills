# Goals

Success checks for ledger-app: a small ledger helper. A check passes only when the command or observation below is true.

## Project

- `npm run lint` exits 0.
- `npm start` exits 0.
- `node src/index.js --help` prints `usage: ledger-app` and exits 0.
- `ledger-app` is the published CLI (`package.json` `bin.ledger-app` → `src/index.js`).
- The CLI can record ledger entries, list them, and report a balance.
- README.md describes how to run the helper and the ledger commands.

## CLI (`src/`)

- `node --check src/index.js` exits 0.
- `node src/index.js --help` writes usage to stdout and exits 0.
- Unknown flags exit non-zero and print usage on stderr.
- `ledger-app add <amount> <memo>` appends one entry and exits 0.
- `ledger-app list` prints every stored entry (amount, memo, timestamp) in insertion order.
- `ledger-app balance` prints the sum of entry amounts.
- Amounts are parsed as decimal numbers; invalid amounts exit non-zero and leave the ledger unchanged.
- Running with no args prints usage (or the default command output) and exits 0.

## Ledger core (`ledger/`)

- The library lives under `ledger/` and is importable from the CLI.
- Adding an entry stores amount, memo, and timestamp.
- Listing returns entries in insertion order.
- Balance equals the arithmetic sum of stored amounts, including negatives.
- Invalid entries (non-numeric amount, empty memo) are rejected and not stored.
- Ledger state survives process restarts (file or equivalent persistence).
- `ledger/README.md` documents the public API: add, list, balance.

## Package (`package.json`)

- `"type": "module"` so `src/` and `ledger/` load as ES modules.
- `npm start` runs `node src/index.js`.
- `npm run lint` runs `node --check src/index.js`.
- `bin.ledger-app` points at `src/index.js`.
- `npm pack` includes `src/`, `ledger/`, `README.md`, and `GOALS.md`.

## CI (`.github/workflows/ci.yml`)

- Workflow name is `ci`.
- On push and pull request, CI runs `npm run lint`.
- CI runs the CLI help check: `node src/index.js --help`.
- CI runs ledger add / list / balance checks against a clean store.
- A failing lint, help, or ledger check fails the workflow.

## Docs

- Root `README.md` states the project is a small ledger helper and shows install + CLI usage.
- `GOALS.md` lists project-level and per-subsystem success checks.
- `ledger/README.md` names the ledger library and its operations.
