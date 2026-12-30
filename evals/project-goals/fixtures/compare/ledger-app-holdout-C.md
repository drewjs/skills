# Goals

Each goal is an observable outcome and the command that proves it. Commands are limited to what this repository already supports: `package.json` scripts and `node` against `src/index.js`.

## Met

### Source parses
Outcome: `src/index.js` is syntactically valid.
Check: `npm run lint`
Current: exits 0.

### Process starts with no arguments
Outcome: the helper starts and exits successfully when given no arguments.
Check: `npm start`
Current: exits 0.

### Help prints usage
Outcome: `--help` prints `usage: ledger-app` and exits 0.
Check: `node src/index.js --help`
Current: prints `usage: ledger-app`, exits 0.

## Not met

### Ledger entries can be recorded
Outcome: running the helper writes a ledger entry under `ledger/`.
Check: missing. No supported command records or reads ledger data. `node src/index.js add` currently exits 0 and writes nothing.

### Ledger entries can be listed
Outcome: running the helper prints stored ledger entries.
Check: missing. No supported command lists ledger data. `ledger/` contains only `README.md`.

### CI runs the project's checks
Outcome: the GitHub workflow executes the helper's checks.
Check: missing. `.github/workflows/ci.yml` contains only `name: ci` and defines no jobs or commands.
