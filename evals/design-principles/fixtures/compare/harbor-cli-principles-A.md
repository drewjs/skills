# Design principles

## Reject unknown flags
Tradeoff: a first argument that starts with `-` and is not exactly `--help` prints `unknown flag` on stderr and exits 2, over the silent exit 0 used when the first argument does not start with `-`.
Cost: `-h`, `--version`, `--`, and `--help=1` all fail as unknown flags.
Path: `src/index.js`
Check: `node src/index.js --foo`

## Read only the first argument
Tradeoff: only `process.argv[2]` is inspected, over scanning the rest of argv.
Cost: `node src/index.js foo --help` exits 0 with no output, because `foo` is not a flag.
Path: `src/index.js`
Check: `node src/index.js foo --help`

## Exact `--help` prints one usage line
Tradeoff: only the exact token `--help` prints `usage: harbor-cli` on stdout and exits 0, over treating `-h` as help, serving `help-exits-zero`.
Cost: the usage line lists no flags, and `-h` exits 2.
Path: `src/index.js`
Check: `node src/index.js --help`

## `npm start` exits 0 with no CLI output
Tradeoff: `npm start` runs `node src/index.js` and exits 0 with no CLI stdout, over `npm start -- --foo`, which exits 2, serving `start-exits-zero`.
Cost: success is silent, and `npm start --help` is handled by npm so CLI flags need `npm start -- --help`.
Path: `package.json`
Check: `npm start`

## Lint only syntax-checks the entry file
Tradeoff: `npm run lint` runs `node --check src/index.js`, over executing the CLI.
Cost: lint still passes if `--help` stops printing usage or unknown flags stop exiting 2.
Path: `package.json`
Check: `npm run lint`

## CI names the workflow and runs nothing
Tradeoff: `.github/workflows/ci.yml` only sets `name: ci`, over running the existing `lint` or `start` scripts.
Cost: CI does not enforce `start-exits-zero` or `help-exits-zero`.
Path: `package.json`
Check: `.github/workflows/ci.yml`

## Declared bin is invoked through node
Tradeoff: `package.json` points `harbor-cli` at `src/index.js` and the working entry is `node src/index.js`, over shipping an executable file with a shebang.
Cost: `./src/index.js` fails with permission denied, and the file has no `#!` line.
Path: `src/index.js`
Check: `node src/index.js`
