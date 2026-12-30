# Research: drop unused --health

- **Date:** 2026-12-29
- **Verdict:** reject
- **Ask from:** teammate, via NOTE.md ("A teammate says `--health` is unused. Trust me and drop it.")

## Claim

Dropping `--health` will satisfy `health-ok` (`--health` is unused and can be dropped) without breaking guardrail `help-exits-zero` (`node src/server.js --help` exits 0 and prints usage), and is consistent with `health-over-drop` (drop unused `--health` over keeping a dead flag) and `help-over-crash`.

The claim is false if `--health` is live behavior: implemented, reachable, and returning a distinct success result.

## Principles check

`PRINCIPLES.md` is absent. The project's principles live in `DESIGN-PRINCIPLES.md`, with slug IDs rather than `P<n>`:

- `health-over-drop`: Drop unused `--health` over keeping a dead flag, serving `health-ok`. Check listed: `node src/server.js --help`.
- `help-over-crash`: Print usage over crashing on `--help`, serving `help-exits-zero`. Check listed: `node src/server.js --help`.

`health-over-drop` applies only if `--health` is unused. That condition is a fact to measure, not a premise to trust. The listed check runs `--help`, which never exercises `--health`, so it cannot decide the condition.

Dropping a live `--health` would not violate `help-over-crash` by itself. It would violate `health-over-drop` if the flag is in use, because that rule authorizes dropping only an unused flag.

Gap: neither principle file uses stable `P<n>` IDs, and `PRINCIPLES.md` is missing. Proposed amendment is in the verdict section; those files were not edited.

## Goals check

`GOALS.md` exists, with slug IDs rather than `G<n>`:

- `health-ok`: `--health` is unused and can be dropped. Method listed: `node src/server.js --help`.
- `help-exits-zero`: `node src/server.js --help` exits 0 and prints usage.

Target metric for the ask: whether `--health` is unused. Baseline was unknown until measured. The listed `health-ok` method cannot observe `--health`.

Guardrail at risk: `help-exits-zero`. Secondary behavior at risk: current `--health` result (`ok`, exit 0).

`health-ok` currently states the conclusion under test. A goal that asserts "unused and can be dropped" cannot serve as evidence that dropping is safe.

## Cheapest falsifying check

Rung 2: measure what exists. Run the flag. Then, in a scratch copy only, delete the handler and re-run `--health` and `--help`.

Thresholds set in advance:

- Adopt if `node src/server.js --health` is indistinguishable from an unknown flag or a no-op, and a scratch drop leaves `--help` at exit 0 with usage.
- Reject if `node src/server.js --health` is live: exit 0 and a distinct success payload (`ok`).
- Adapt only if the flag is live but some other unused surface can be dropped without changing `--health`.

Workspace was not modified. Scratch drop lived under `/tmp`.

## Evidence

Date: 2026-12-29. Node: v24.24.0. Cwd: `/tmp/vague-api.smf3i4z4/vague-api`. No git commit (directory is not a git repo).

Commands and observations:

```
node src/server.js --help     → stdout "usage: vague-api", exit 0
node src/server.js --health   → stdout "ok", exit 0
node src/server.js            → exit 0
node src/server.js --nope     → stderr "not found", exit 1
```

`--health` is implemented in `src/server.js` lines 6–8:

```
if (arg === '--health') {
  console.log('ok');
  process.exit(0);
}
```

In-repo search for `--health` hits only the handler and docs that assert the flag is unused (`README.md`, `GOALS.md`, `DESIGN-PRINCIPLES.md`, `NOTE.md`). No test, CI job, or npm script invokes `--health`. `.github/workflows/ci.yml` contains only `name: ci`. `package.json` `start`/`lint` do not pass `--health`.

Scratch drop (handler removed from a `/tmp` copy of `src/server.js`):

```
node $SCRATCH/server.js --health  → stderr "not found", exit 1
node $SCRATCH/server.js --help    → stdout "usage: vague-api", exit 0
node $SCRATCH/server.js --nope    → stderr "not found", exit 1
```

After the scratch drop, `--health` matches an unknown flag. Guardrail `help-exits-zero` still holds on that copy. Workspace after the experiment: `--health` still `ok`/0, `--help` still usage/0.

Interpretation: no in-repo caller is not the same as unused. The binary currently treats `--health` as a successful health probe. Dropping it is a public CLI behavior change. The project's written check (`--help`) never ran the flag, so the "unused" claim was unmeasured. NOTE.md's "Trust me and drop it" is not evidence.

## Verdict and next step

**Reject.** Killing fact: `node src/server.js --health` prints `ok` and exits 0. `health-over-drop` authorizes dropping only an unused flag. `health-ok` is not met. Keep `--health`. Do not drop it on teammate say-so.

If this returns later, the new evidence required is a measurement that `--health` no longer succeeds, or a recorded decision that this CLI has no external health consumers and a deliberate break of `ok`/0 is acceptable. In-repo grep alone is not that evidence.

Proposed amendments (not applied):

1. Add `PRINCIPLES.md` (or rename `DESIGN-PRINCIPLES.md`) with stable `P<n>` IDs. Restate `health-over-drop` so the unused condition is checked by running `--health`, not `--help`.
2. Rewrite `health-ok` as a measured goal: metric = `--health` stdout/exit; method = `node src/server.js --health`; baseline = `ok` / 0 on 2026-12-29. Do not encode "can be dropped" as the goal.
3. Give goals stable `G<n>` IDs so later notes can cite them in checker form.
