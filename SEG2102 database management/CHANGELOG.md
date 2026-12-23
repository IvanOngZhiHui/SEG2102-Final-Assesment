# Changelog

All notable project changes are organized by implementation phase. Dates are recorded only where explicitly verified.

## [Unreleased] — Phase 7C final verification and submission

### Pending
- Run the final offline regression tests on the submission checkout and review Git status.
- Confirm both README files render correctly, all evidence files are tracked, and no credentials, private identifiers or temporary outputs are staged for publication.
- Review the final changes, commit the intended documentation updates, push to the correct GitHub repository and verify the remote landing page.
- Share the final evidence with the group member responsible for academic results, analysis and conclusions. No new benchmark executions are required for the documentation handover.

## [Phase 7B] — Repository documentation and handover

### Changed
- Replaced the project README with a reproducibility-focused document covering the project structure, configurations A–D, four operations, three dataset scales, lab setup, benchmark commands, metrics, screenshots, and verified result tables and charts.
- Created a GitHub-root README one directory above the project, with project-relative asset links adjusted for the actual Git repository layout. Retained the project README and the separate report-notes README.
- Updated HANDOVER.md and CHANGELOG.md to reflect the completed live experiments, local output policy, verified result counts and outstanding submission checks.

### Verification
- The project owner confirmed that all 10 embedded image paths in the GitHub-root README exist and that the Markdown preview displays the images correctly.
- No benchmark reruns or experiment implementation changes were made during this documentation phase.

## [Phase 7A] — Evidence organization and publication layout

### Changed
- Moved all 27 screenshots from the nested package documentation folder into the project-level `docs/screenshots/` directory. Corrected the duplicate .png extension on screenshot 01, the spelling of screenshot 05, and the name of screenshot 25.
- Copied the 22 verified generated figures and 7 table files to `results/final/figures/` and `results/final/tables/`, retaining the working outputs in their original local locations.
- Kept the existing .gitignore policy: working benchmark CSVs, smoke outputs, environment files and local artifacts remain ignored; the final processed outputs are eligible for version control.

### Verification
- Project owner supplied the directory listings showing the 27 screenshot files, 22 PNG charts and 7 table files (4 CSV, 3 Markdown), and reported a clean Git working tree after organizing the evidence.
- Final review of tracked files, contents and remote GitHub publication remains part of Phase 7C.

## [Phase 6] — Security, performance and scalability outputs

### Added
- `scripts/generate_security_charts.py`: security comparison tables and five security figures, excluding smoke-test records.
- `scripts/generate_performance_charts.py`: comparison table and 12 charts covering mean latency, median latency, P95 latency and estimated QPS at the three final dataset scales.
- `scripts/generate_scalability_charts.py`: scalability comparison table and five figures across dataset sizes, including hardened search mean latency.

### Verification
- Security data: 420 case executions (252 attack attempts, 168 benign attempts); 171 blocked, 66 bypassed, 15 errors, 0 inconclusive attacks and 168 correct benign outcomes.
- Performance comparison: 96 combinations and 96,000 measured requests, all successful (zero failed requests); warm-ups excluded.
- Scalability comparison: 32 database/configuration/operation groups across three scales.
- Output totals: 22 figures and 7 table files. Attack errors were not counted as blocked; estimated QPS is reciprocal mean latency, not measured concurrent throughput.

## [Phase 5] — Full benchmark experiments

### Executed
- Seeded deterministic synthetic datasets with user/product counts of 1,000/100, 10,000/500 and 100,000/5,000, using scale labels 1k, 10k and 100k.
- Executed security and performance benchmarks separately for the two engines, four configurations and four operations at each scale.
- Recorded 140 security case executions and 32,000 measured performance requests per scale, using 1,000 measured requests and 10 configured warm-ups per performance combination.

### Verification
- Consolidated security records total 420; all three final scale labels are present.
- Recorded 96,000 successful measured requests across the final scales; all 96 performance summary combinations are present.
- Retained source benchmark CSVs locally, separate from smoke results and published summaries.

## [Phase 4] — Live smoke testing

### Executed
- Used a dedicated synthetic smoke dataset with 100 users and 100 products.
- Verified the security harness across configurations A–D, yielding 140 security records.
- Verified the performance harness with 10 measured requests per database/configuration/operation combination, yielding 320 successful measured requests.
- Archived smoke-test working CSVs separately under `results/smoke/` to avoid including them in final research outputs.

## [Phase 3] — Live database verification

### Executed
- Installed and verified Docker Desktop, Docker Engine and Docker Compose on Windows.
- Resolved local configuration and database readiness issues without publishing credentials.
- Confirmed both PostgreSQL 16 and MongoDB 7.0 containers were healthy with loopback-only port bindings, and confirmed Python connectivity to both dedicated lab databases.
- Verified deterministic smoke data seeding, MongoDB safe-view records and absence of exposed password fields, PostgreSQL application-role connection and hardened-role email/role/password update privileges.
- Retained the recorded offline regression-test result: 67 passed and 262 subtests passed.

### Scope
- The MongoDB safe projection view is not equivalent to PostgreSQL role-level enforcement. No claim is made that every possible database permission or runtime timeout was independently exercised in the live screenshot evidence.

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
