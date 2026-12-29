# Design principles

- `help-over-silence`: Print `--help` usage over a silent success, serving `help-exits-zero`. `node src/index.js --help`
- `start-over-readme`: Keep `npm start` exiting 0 over README claims, serving `start-exits-zero`. `npm start`
