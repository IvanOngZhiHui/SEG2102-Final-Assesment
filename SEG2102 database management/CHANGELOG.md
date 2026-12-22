# Changelog

All notable project changes are organized by implementation phase. Dates are recorded only where explicitly verified.

## [Unreleased] — Pending Phase 3

### Pending
- Install Docker and execute live PostgreSQL 16 and MongoDB 7.0 container verification (`docker compose config --quiet`, `up -d --wait`, `ps`).
- Run live readiness polling (`--wait-only`), deterministic seeding, idempotency checks, and runtime role/grant enforcement tests (`PG_FULL_USER` vs. `PG_HARDENED_USER`, MongoDB `users_safe`).
- Reconcile Phase 2A–2C module names, exact `(a)–(d)` config labels, 4 operation names, 3 dataset scale counts, and benchmark CLI path in `README.md`.
- Execute full benchmark matrix and publish verified final outputs to `results/final/` / `outputs/final/`.

## [Phase 2E] — 2026-12-23

### Changed
- Updated `README.md` with module responsibility table, experimental matrix structure (with explicit repo-confirmation markers for unattached Phase 2A–2C metadata), Windows PowerShell workflow (including safe `.env` loading), metrics/outcome definitions, output publishing layout, and experimental limitations.
- Updated `HANDOVER.md` to record completed offline phases and list the pending Phase 3 live database verification checklist.
- Updated `AGENTS.md` with local-lab safety invariants, secrets hygiene, phase-boundary rules, Windows parity, and output-publishing rules.
- Updated `.gitignore` to exclude `.env`, virtual environments, caches, local DB volumes/dumps, logs, temporary files, and raw/scratch outputs while allowing verified final research outputs under `results/final/` and `outputs/final/`.
- Updated `CHANGELOG.md`.

### Verification
- Documentation and configuration only; no Python implementation files modified; no live database commands or benchmarks executed.

## [Phase 2D.2]

### Changed
- Updated `docker-compose.yaml` to retain `postgres:16` and `mongo:7.0`, bind ports strictly to `127.0.0.1`, read configuration from `.env`, enable SCRAM-SHA-256 init args for PostgreSQL, and add `pg_isready` / `mongosh` ping health checks.
- Updated `dbinjection/seed_data.py` with loopback and dedicated lab DB guards (including post-connect DB name verification), bounded readiness polling replacing fixed delays, deterministic synthetic generation, safe `psycopg.sql` role/grant/timeout DDL composition, and `users_safe` MongoDB seeding without password hashes.
- Updated `scripts/setup.sh` with safe non-`eval` `.env` loading, placeholder-password checks, `docker compose up -d --wait`, live `--wait-only` verification, `--env-only` / `--skip-seed` flags, and separation from benchmark execution.
- Updated `Makefile` with separate targets for `setup-env`, `setup`, `check-target`, `up`, `wait`, `seed`, `seed-dry-run`, `test`, `benchmark` (`BENCH_CMD`), `status`, `down`, and `down-volumes`.

### Verification
- Live Docker checks not executed (Docker not yet installed). Local offline verification commands provided in `README.md` and `HANDOVER.md`.

## [Phase 2D.1]

### Changed
- Modified `.env.example`, `dbinjection/backends.py`, and `dbinjection/config.py` for environment-driven database configuration, loopback-only URI restrictions, credential encoding, and timeout kwargs/dispatch.

### Verification
- Confirmed offline: `Phase 2D.1 offline checks passed`; `git status --short` reported only `.env.example`, `dbinjection/backends.py`, and `dbinjection/config.py` modified.
- Root `run_benchmark.py` was not found (`[Errno 2] No such file or directory`); real CLI entrypoint `--help` smoke test remains pending.

## [Phase 2A–2C]

### Changed
- Completed prior implementation corrections and modular refactoring (exact file list and per-phase summaries to be confirmed from Git history in the local checkout).