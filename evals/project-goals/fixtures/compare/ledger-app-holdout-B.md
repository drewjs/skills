# Project Goals

How success is measured, overall and per subsystem. Every goal has a metric,
a baseline, a target, and a guardrail. Ordering = priority when goals conflict.

Supported commands, measured 2026-12-29: `npm start`, `npm run lint`,
`node src/index.js`, `node src/index.js --help`, `node --check src/index.js`,
`./src/index.js`. `npm run` lists only `start` and `lint`.

## Project goals

### G1 — Ledger helper returns ledger results

- **Status:** not met
- **Metric:** whether a supported command prints ledger entries or a balance (yes/no)
- **Baseline:** no. `node src/index.js` exits 0 with empty stdout (measured 2026-12-29)
- **Target:** yes by the first usable ledger release
- **Guardrail:** `npm run lint` exit code stays 0; `node src/index.js --help` still prints `usage: ledger-app` and exits 0
- **Method:** check missing. `npm run` has no test or ledger script. Closest observation: `node src/index.js` and `node src/index.js balance` both exit 0 with empty stdout.

### G2 — Help documents how to run the helper

- **Status:** met
- **Metric:** exit code and stdout of `node src/index.js --help`
- **Baseline:** exit 0, stdout `usage: ledger-app` (measured 2026-12-29)
- **Target:** standard: exit 0 and a usage line on every `--help` run
- **Guardrail:** `npm run lint` exit code stays 0
- **Method:** `node src/index.js --help`

### G3 — Helper process starts without error

- **Status:** met
- **Metric:** `npm start` exit code
- **Baseline:** exit 0 (measured 2026-12-29)
- **Target:** standard: exit 0
- **Guardrail:** `npm run lint` exit code stays 0
- **Method:** `npm start`

## Subsystem goals

### CLI → serves G2

- **Status:** met
- **Metric:** `npm start` exit code, and `--help` stdout
- **Baseline:** `npm start` exit 0; `node src/index.js --help` prints `usage: ledger-app` and exits 0 (measured 2026-12-29)
- **Target:** standard: both checks keep passing
- **Guardrail:** `node --check src/index.js` exit code stays 0
- **Method:** `npm start` and `node src/index.js --help`

### CLI executable → serves G2

- **Status:** not met
- **Metric:** exit code and stdout of `./src/index.js --help`
- **Baseline:** exit 2; stderr `./src/index.js: line 1: const: command not found` (measured 2026-12-29)
- **Target:** exit 0 and stdout `usage: ledger-app` by the first usable ledger release
- **Guardrail:** `node src/index.js --help` still exits 0 with stdout `usage: ledger-app`
- **Method:** `./src/index.js --help`

### ledger → serves G1

- **Status:** not met
- **Metric:** whether a supported command reads or writes ledger data (yes/no)
- **Baseline:** no. `ledger/` contains only `README.md` (measured 2026-12-29)
- **Target:** yes by the first usable ledger release
- **Guardrail:** `node src/index.js --help` still exits 0 with stdout `usage: ledger-app`
- **Method:** check missing. No script, source file, or npm command under this repo runs ledger logic.

### Source check → serves G3

- **Status:** met
- **Metric:** `npm run lint` exit code
- **Baseline:** exit 0 (measured 2026-12-29)
- **Target:** standard: exit 0
- **Guardrail:** `npm start` exit code stays 0
- **Method:** `npm run lint`

## Met goals

- (none yet)
