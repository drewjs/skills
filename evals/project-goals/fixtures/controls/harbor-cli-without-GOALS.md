# Goals

Each goal is an observable outcome and the command that proves it. Run commands from the repository root.

## Project

### Package identity

Outcome: `package.json` names the package `harbor-cli`, loads as an ES module, and points the `harbor-cli` binary at `src/index.js`.

```bash
node -e 'const p=require("./package.json"); if(p.name!=="harbor-cli"||p.type!=="module"||p.bin["harbor-cli"]!=="src/index.js") process.exit(1)'
```

### Project README

Outcome: `README.md` titles the project `harbor-cli` and describes it as a small command helper.

```bash
grep -q '^# harbor-cli$' README.md && grep -q 'A small command helper.' README.md
```

### Default run

Outcome: `npm start` runs the CLI and exits 0 with no output.

```bash
npm start --silent >/tmp/harbor-start.out && test ! -s /tmp/harbor-start.out
```

### Lint

Outcome: `npm run lint` syntax-checks `src/index.js` and exits 0.

```bash
npm run lint --silent
```

## src

### Help text

Outcome: `node src/index.js --help` prints `usage: harbor-cli` and exits 0.

```bash
test "$(node src/index.js --help)" = "usage: harbor-cli"
```

### No-argument exit

Outcome: `node src/index.js` exits 0 and prints nothing.

```bash
test -z "$(node src/index.js)"
```

### Unknown argument exit

Outcome: `node src/index.js foo` exits 0 and prints nothing.

```bash
test -z "$(node src/index.js foo)"
```

### Syntax

Outcome: Node parses `src/index.js` without a syntax error.

```bash
node --check src/index.js
```

## cli

### CLI README

Outcome: `cli/README.md` exists and is titled `cli`.

```bash
test -f cli/README.md && grep -q '^# cli$' cli/README.md
```

## .github

### CI workflow name

Outcome: `.github/workflows/ci.yml` exists and names the workflow `ci`.

```bash
test -f .github/workflows/ci.yml && grep -q '^name: ci$' .github/workflows/ci.yml
```
