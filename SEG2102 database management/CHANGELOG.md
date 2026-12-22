# Changelog

All notable project changes are organized by implementation phase. Dates are recorded only where explicitly verified.

## [Unreleased] — Pending Phase 3

### Pending
- Install Docker and execute live PostgreSQL 16 and MongoDB 7.0 container verification (`docker compose config --quiet`, `up -d --wait`, `ps`).
- Run live readiness polling (`--wait-only`), deterministic seeding and idempotency checks across `1k` (`1,000` / `100`), `10k` (`10,000` / `500`), and `100k` (`100,000` / `5,000`), and confirm exact `seed_data.py` CLI options for product counts.
- Run live runtime role/grant enforcement tests (`PG_FULL_USER` vs. `PG_HARDENED_USER`, per-role timeouts) and verify MongoDB `users_safe` projection view behavior and limitations.
- Execute the full benchmark matrix (`python -m dbinjection.run_benchmark`) separately from setup and publish verified outputs to `results/final/` and `outputs/final/`.
- Progress through Phases 4–8 per the original eight-phase roadmap after Phase 3 verification completes.

## [Phase 2F.3] — 2026-12-23

### Changed
- Reconciled `README.md`: removed all `[confirm in repo]` placeholders; listed actual repository structure and Python modules; corrected configurations (`a` Vulnerable, `b` Parameterized/secure, `c` Blocklist filtering, `d` Hardened with access control); documented all four operations (`login`, `search`, `lookup`, `profile`), dataset scales (`1,000`/`100`, `10,000`/`500`, `100,000`/`5,000`), Windows PowerShell commands with current CLI args, exact `metrics.py` outcome classifications/rates and `performance_benchmark.py` latency/QPS/CSV schemas, `password` field naming (replacing `password_hash`), and the MongoDB `users_safe` projection view limitation.
- Updated `Makefile`: set `python -m dbinjection.run_benchmark` as the default `BENCH_CMD` (`LABEL ?= 1k`, `BENCH_ARGS ?= --label "$(LABEL)"`), updated seeding to pass `--num-users "$(NUM_USERS)" --wait-timeout "$(WAIT_TIMEOUT)" $(SEED_ARGS)`, and added an explicit `install` target keeping installation, setup, testing, seeding, benchmarking, and shutdown separate.
- Reconciled `.env.example`: confirmed exact 28-variable parity with `dbinjection/config.py` and 8-variable parity with `docker-compose.yaml`, upgraded the PowerShell loader comment to match the safe quote-stripping/precedence loader, noted unauthenticated MongoDB/`users_safe` behavior, and preserved placeholders only (private `.env` untouched).
- Updated `HANDOVER.md` and `CHANGELOG.md` to record completed Phase 2 corrections (including 2F.1–2F.3), mark Phase 3 live verification as pending, and retain an eight-phase roadmap table.

### Verification
- Documentation and configuration only; no Python implementation files modified; no fictional experimental results added; no Docker or benchmark commands executed.

## [Phase 2F.2]

### Changed
- Confirmed unverified error semantics under Phase 2F.2: non-mutating `status="error"` and malformed/blank status responses set `attack_success=None`, `prevention_verified=False`, and `outcome="error"` so neither contributes to Attack Block Rate (`abr`) or Bypass Rate (`bpr`), while independently verified mutating outcomes remain classified as `bypassed`.
- Updated `error_status_false_verdict` and `malformed_blank_status` expectations in `tests/test_benchmark_correctness.py` (`TestSecurityBenchmarkCorrectness.test_inconclusive_error_and_malformed_not_counted_as_prevention`) from `False` to `None`.

### Verification
- Project owner confirmed all Phase 2 corrections and offline tests passed.

## [Phase 2F.1]

### Changed
- Updated timeout classification and offline verification across `dbinjection/config.py`, `dbinjection/security_benchmark.py`, `tests/test_timeout_classification.py`, and `tests/test_seed_data.py` (`test_dry_run_and_check_target_cli`).

### Verification
- Project owner confirmed all Phase 2 corrections and offline tests passed.

## [Phase 2E] — 2026-12-23

### Changed
- Updated `README.md` (initial structure and PowerShell workflow; placeholders and `b`/`c` labels later reconciled in Phase 2F.3), `HANDOVER.md`, `AGENTS.md`, `.gitignore`, and `CHANGELOG.md`.

### Verification
- Documentation and `.gitignore` only; no Python implementation files modified; no live database commands or benchmarks executed.

## [Phase 2D.2]

### Changed
- Updated `docker-compose.yaml` to retain `postgres:16` and `mongo:7.0`, bind ports strictly to `127.0.0.1`, read configuration from `.env`, enable SCRAM-SHA-256 init args for PostgreSQL, and add `pg_isready` / `mongosh` ping health checks.
- Updated `dbinjection/seed_data.py` with loopback and dedicated lab DB guards (including post-connect DB name verification), bounded readiness polling replacing fixed delays, deterministic synthetic generation, safe `psycopg.sql` role/grant/timeout DDL composition, and `users_safe` MongoDB setup.
- Updated `scripts/setup.sh` with safe non-`eval` `.env` loading, placeholder-password checks, `docker compose up -d --wait`, live `--wait-only` verification, `--env-only` / `--skip-seed` flags, and separation from benchmark execution.
- Updated `Makefile` with separate targets for `setup-env`, `setup`, `check-target`, `up`, `wait`, `seed`, `seed-dry-run`, `test`, `benchmark`, `status`, `down`, and `down-volumes`.

### Verification
- Live Docker checks not executed (pending Phase 3).

## [Phase 2D.1]

### Changed
- Modified `.env.example`, `dbinjection/backends.py`, and `dbinjection/config.py` for environment-driven database configuration, loopback-only URI restrictions, credential encoding, and timeout kwargs/dispatch.

### Verification
- Confirmed offline: `Phase 2D.1 offline checks passed`; `git status --short` reported only `.env.example`, `dbinjection/backends.py`, and `dbinjection/config.py` modified.
- Root `run_benchmark.py` check was resolved in Phase 2F.3 (`dbinjection/run_benchmark.py`, invoked via `python -m dbinjection.run_benchmark`).

## [Phase 2A–2C]

### Changed
- Completed prior implementation corrections and modular refactoring across `dbinjection/` (confirmed modules include `backends.py`, `performance_benchmark.py`, `security_benchmark.py`, `metrics.py`, `verification.py`, `results_io.py`, and `run_benchmark.py`).