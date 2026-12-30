# Goals

Each goal names an observable outcome and the command that proves it. Commands are limited to what this repo already supports: `npm run lint`, `npm start`, and `node src/worker.js`.

## Met

### Worker source parses

Outcome: `src/worker.js` is valid JavaScript.

Check: `npm run lint` exits 0.

### Help prints usage

Outcome: `--help` prints `usage: queue-mailer` and exits 0.

Check: `node src/worker.js --help`

### Worker process starts

Outcome: the worker process starts and exits 0.

Check: `npm start`

## Not met

### Declared CLI binary runs

Outcome: the `queue-mailer` bin from `package.json` runs and prints usage.

Check: `npm exec -- queue-mailer --help`

Currently fails with exit 2. `src/worker.js` has no shebang, so the bin is executed as a shell script.

### Queue is consumed and mail is sent

Outcome: the worker reads queued messages and sends mail.

Check is missing. No script, flag, or test in this repo observes queue drain or delivery. `node src/worker.js` exits 0 without reading a queue or sending mail.

### CI runs the worker checks

Outcome: CI runs the lint and start checks.

Check is missing. `.github/workflows/ci.yml` only sets `name: ci` and defines no jobs or commands.
