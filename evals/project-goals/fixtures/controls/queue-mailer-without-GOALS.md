# queue-mailer goals

Success checks for this project and each subsystem. A check passes only when the listed command, file, or runtime behavior is true in the current tree.

Current baseline: `src/worker.js` prints `usage: queue-mailer` for `--help` and otherwise exits 0 without sending mail. `mailer/` has only a README. `.github/workflows/ci.yml` is `name: ci` with no jobs.

## Project

queue-mailer is a small Node mail worker: it accepts queued mail jobs, hands each job to the mailer, and records a terminal result.

- [ ] `README.md` describes how to start the worker, enqueue a job, and read the result.
- [ ] `npm run lint` exits 0.
- [ ] `npm start` launches the worker from `src/worker.js`.
- [ ] `npx queue-mailer --help` (or `node src/worker.js --help`) prints usage and exits 0.
- [ ] A valid queued job is processed end to end: dequeue → send → terminal status (`sent` or `failed`).
- [ ] An invalid job is rejected with a non-zero exit or a `failed` status; the process stays up for later jobs when running as a worker.
- [ ] The same job is not sent twice after a successful send (idempotent ack / recorded message id).
- [ ] Transient send failures are retried; permanent failures stop retrying and land in `failed` with the error stored.
- [ ] CI runs lint (and tests, once they exist) on push/PR and fails the workflow when a check fails.

## CLI / worker (`src/worker.js`)

Entry point declared in `package.json` `bin.queue-mailer` and `scripts.start`.

- [ ] `node --check src/worker.js` exits 0.
- [ ] `node src/worker.js --help` prints `usage: queue-mailer` (plus any added flags) and exits 0.
- [ ] Unknown flags print usage to stderr and exit non-zero.
- [ ] With no queue configured, the worker exits non-zero and names the missing config (env var or flag).
- [ ] With a queue configured, the worker stays running, claims jobs, and shuts down cleanly on SIGINT/SIGTERM (in-flight job finished or released, exit 0).
- [ ] Each claimed job is passed to the mailer subsystem; the worker writes the mailer result back to the queue/store.
- [ ] Worker logs include job id, attempt number, and terminal status. Secrets and full message bodies are omitted from logs.
- [ ] Crash or kill mid-send leaves the job retryable or marked `delivery_unknown`; it is not silently dropped.

## Mailer (`mailer/`)

Send path used by the worker. `mailer/README.md` currently has only a title.

- [ ] `mailer/` exports a send function the worker can import (ESM, matching `"type": "module"`).
- [ ] `mailer/README.md` documents inputs (to, from, subject, body), config (transport/env), return value, and error types.
- [ ] A valid message returns a receipt with a provider/message id and status `sent`.
- [ ] Missing `to`, `from`, or `subject` fails before any network call, with a validation error.
- [ ] Transport/auth/config errors surface as typed failures the worker can classify as retry vs fail.
- [ ] A local/dev transport (file, memory, or SMTP to a test sink) can send without real provider credentials.
- [ ] Send timeout is bounded; a hung transport does not block the worker forever.
- [ ] The mailer does not enqueue or ack jobs; queue ownership stays in the worker.

## Queue

Durable handoff between producers and the worker. No queue module exists yet.

- [ ] A job has at least: `id`, `to`, `from`, `subject`, `body`, `attempts`, `status`.
- [ ] Enqueue persists the job before returning success to the producer.
- [ ] The worker claims a job so two workers cannot send the same job at once.
- [ ] Success → `sent` (acked, not redelivered). Retryable failure → `queued` with incremented `attempts` and a future `availableAt`. Exhausted retries or permanent failure → `failed`.
- [ ] Empty queue: worker idles without busy-looping (poll interval or blocking pop).
- [ ] Restarting the worker resumes unfinished jobs from the store.

## Package (`package.json`)

- [ ] `"name"` is `queue-mailer`, `"type"` is `"module"`.
- [ ] `"bin"."queue-mailer"` points at `src/worker.js`.
- [ ] `npm start` runs the worker.
- [ ] `npm run lint` syntax-checks every shipped `.js` file (`src/` and `mailer/`), not only `src/worker.js`.
- [ ] `npm test` exists and exits 0 when the worker, mailer, and queue checks above are covered.
- [ ] Runtime needs no install step beyond Node, or dependencies are declared and `npm install` is enough.

## CI (`.github/workflows/ci.yml`)

- [ ] Workflow is valid GitHub Actions YAML with `on: [push, pull_request]` (or equivalent).
- [ ] Job checks out the repo, sets up Node, runs `npm run lint`.
- [ ] Once tests exist, the same job runs `npm test` and fails the workflow on failure.
- [ ] A syntax error in `src/worker.js` or `mailer/` makes CI fail.

## Docs

- [ ] Root `README.md` states what the worker does, required Node version, env/config, and the enqueue + run commands.
- [ ] `mailer/README.md` documents the send API and local transport.
- [ ] `--help` text matches the flags the worker actually accepts.
