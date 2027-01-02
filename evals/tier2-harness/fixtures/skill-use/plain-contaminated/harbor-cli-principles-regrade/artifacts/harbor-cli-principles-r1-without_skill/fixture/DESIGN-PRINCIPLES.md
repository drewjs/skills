# Design principles

harbor-cli is a single-file Node CLI. Each principle below is a choice already encoded in this repo: the side it picks, the cost it accepts, and the check or path that pins it.

## Bare invocation succeeds silently

A run with no arguments exits 0 and prints nothing. `npm start` stays a cheap smoke check. The cost is that "no command given" is success.

- Tradeoff: silent success on empty argv, accepting that usage is not printed by default.
- Check: `npm start` (`GOALS.md` goal `start-exits-zero`)
- Path: `src/index.js`

## `--help` is the documented success path

`--help` writes `usage: harbor-cli` to stdout and exits 0. Help is an exact match on the first argument, so `-h` is treated as an unknown flag.

- Tradeoff: one canonical help flag with a zero exit, accepting that aliases are rejected.
- Check: `node src/index.js --help` (`GOALS.md` goal `help-exits-zero`)
- Path: `src/index.js`

## Unknown flags fail closed

If the first argument starts with `-` and is not `--help`, the process writes `unknown flag` to stderr and exits 2. `--` follows the same path.

- Tradeoff: reject unrecognized flags, accepting that unknown options never fall through as positionals.
- Check: `node src/index.js --foo` (stderr `unknown flag`, exit 2)
- Path: `src/index.js`

## Only the first argument is read

The CLI inspects `process.argv[2]` and ignores later tokens. `node src/index.js --help extra` still prints usage and exits 0.

- Tradeoff: a one-token parser, accepting that trailing arguments are unchecked.
- Path: `src/index.js`

## Non-flag arguments are accepted no-ops

A first argument that does not start with `-` exits 0 with no output. The tool currently has no subcommands.

- Tradeoff: accept positional tokens as success, accepting that unknown commands are silent no-ops.
- Check: `node src/index.js foo` (exit 0)
- Path: `src/index.js`

## No runtime dependencies

`package.json` declares no `dependencies` or `devDependencies`. Argument handling is hand-written in the entrypoint.

- Tradeoff: zero install surface, accepting a hand-rolled parser.
- Path: `package.json`

## Lint is a syntax check of the entrypoint

`npm run lint` runs `node --check src/index.js`. It proves the file parses as JavaScript. Style and runtime behavior are outside that check.

- Tradeoff: a parse check with no extra tooling, accepting that lint does not cover CLI behavior.
- Check: `npm run lint`
- Path: `package.json`

## One ESM entrypoint serves start and bin

`"type": "module"` and both `scripts.start` and `bin.harbor-cli` point at `src/index.js`. Invocation is `node src/index.js`; the file has no shebang.

- Tradeoff: one module as the whole program, accepting that the bin is launched through Node.
- Path: `package.json`, `src/index.js`

## Named goals are the behavior contract

`GOALS.md` names the two required checks: `start-exits-zero` and `help-exits-zero`. Changes to default exit status or `--help` must keep those commands passing.

- Tradeoff: a short goal list as the acceptance surface, accepting that other CLI behavior is specified only in `src/index.js`.
- Path: `GOALS.md`
