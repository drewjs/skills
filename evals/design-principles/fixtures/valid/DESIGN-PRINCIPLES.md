# Design principles

- `usage-over-silence`: Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- `start-must-run`: Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`
