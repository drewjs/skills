# Goals

Each goal names an observable outcome and the command that proves it. Run commands from the repository root.

## Project

`docs-site` is a small docs builder: a Node ESM package whose CLI entry is `src/build.js`.

### G-P1. Package identity

**Outcome:** `package.json` names the package `docs-site` and loads as an ES module.

**Proof:**

```sh
node -e "const p=require('./package.json'); if(p.name!=='docs-site'||p.type!=='module') process.exit(1)"
```

### G-P2. Documented purpose

**Outcome:** The root README describes the project as a docs builder.

**Proof:**

```sh
grep -q 'docs builder' README.md
```

### G-P3. Builder starts

**Outcome:** `npm start` runs the builder and exits 0.

**Proof:**

```sh
npm start
```

## Builder (`src/build.js`)

CLI implementation and the `docs-site` binary.

### G-B1. Syntax is valid

**Outcome:** `src/build.js` parses as JavaScript.

**Proof:**

```sh
npm run lint
```

### G-B2. Default invocation succeeds

**Outcome:** Running the builder with no arguments exits 0.

**Proof:**

```sh
node src/build.js
```

### G-B3. Help prints usage

**Outcome:** `--help` prints `usage: docs-site` and exits 0.

**Proof:**

```sh
node src/build.js --help | grep -qx 'usage: docs-site'
```

### G-B4. Binary mapping

**Outcome:** `package.json` exposes `docs-site` as `src/build.js`.

**Proof:**

```sh
node -e "const p=require('./package.json'); if(p.bin['docs-site']!=='src/build.js') process.exit(1)"
```

## Package scripts (`package.json`)

### G-S1. Start script

**Outcome:** `start` invokes `node src/build.js`.

**Proof:**

```sh
node -e "const p=require('./package.json'); if(p.scripts.start!=='node src/build.js') process.exit(1)"
```

### G-S2. Lint script

**Outcome:** `lint` syntax-checks `src/build.js` with `node --check`.

**Proof:**

```sh
node -e "const p=require('./package.json'); if(p.scripts.lint!=='node --check src/build.js') process.exit(1)"
```

## Docs source (`docs/`)

Markdown input for the builder.

### G-D1. Source tree exists

**Outcome:** `docs/README.md` is present and starts with the heading `# docs`.

**Proof:**

```sh
test -f docs/README.md && grep -q '^# docs' docs/README.md
```

## CI (`.github/workflows/ci.yml`)

### G-C1. Workflow is named

**Outcome:** The CI workflow file exists and declares `name: ci`.

**Proof:**

```sh
test -f .github/workflows/ci.yml && grep -qx 'name: ci' .github/workflows/ci.yml
```
