# HANDOVER — dbinjection Local Laboratory

**Current Milestone:** Phase 2F.3 Complete (Final Documentation & Configuration Reconciliation)  
**Next Milestone:** Phase 3 — Live Database Verification (**PENDING**)  
**Date Updated:** 2026-12-23

---

## Original Eight-Phase Roadmap

| Phase | Scope | Status | Notes |
|---|---|---|---|
| **Phase 1** | Initial repository & laboratory implementation | Complete | Precedes Phase 2 offline hardening and correctness corrections. |
| **Phase 2** | Offline corrections, configuration, tests, and documentation (2A–2F.3) | Complete | All Phase 2 offline checks and tests reported passing by project owner; see breakdown below. |
| **Phase 3** | **Live database verification** (Docker, Compose health checks, live readiness, seeding audit, RBAC/view checks) | **PENDING** | No Docker commands, live DB tests, or benchmarks executed yet. |
| **Phase 4** | Original roadmap Phase 4 *(title/scope not attached in this Phase 2F.3 pass — preserve verbatim from original roadmap / Git history)* | Pending | Blocked behind Phase 3 live verification. |
| **Phase 5** | Original roadmap Phase 5 *(title/scope not attached in this Phase 2F.3 pass — preserve verbatim from original roadmap / Git history)* | Pending | — |
| **Phase 6** | Original roadmap Phase 6 *(title/scope not attached in this Phase 2F.3 pass — preserve verbatim from original roadmap / Git history)* | Pending | — |
| **Phase 7** | Original roadmap Phase 7 *(title/scope not attached in this Phase 2F.3 pass — preserve verbatim from original roadmap / Git history)* | Pending | — |
| **Phase 8** | Original roadmap Phase 8 *(title/scope not attached in this Phase 2F.3 pass — preserve verbatim from original roadmap / Git history)* | Pending | — |

---

## Completed Phase 2 Corrections

| Sub-phase | Scope | Status | Verification |
|---|---|---|---|
| **Phase 2A–2C** | Earlier implementation corrections & modular refactoring (`backends`, `performance_benchmark`, `security_benchmark`, `metrics`, `verification`, `results_io`, `run_benchmark`) | Complete | Confirmed via inspected module imports and test suite passing. |
| **Phase 2D.1** | Environment-driven config, loopback-only guards, credential encoding, timeout kwargs/dispatch (`.env.example`, `dbinjection/backends.py`, `dbinjection/config.py`) | Complete | `Phase 2D.1 offline checks passed`. |
| **Phase 2D.2** | `docker-compose.yaml`, `dbinjection/seed_data.py`, `scripts/setup.sh`, `Makefile` | Complete | Offline checks passed; live Docker verification pending Phase 3. |
| **Phase 2E** | Documentation draft & `.gitignore` (`AGENTS.md`, `.gitignore`, initial `README.md` / `HANDOVER.md` / `CHANGELOG.md`) | Complete | Placeholder markers later removed and reconciled in Phase 2F.3. |
| **Phase 2F.1** | Timeout classification corrections (`dbinjection/config.py`, `dbinjection/security_benchmark.py`, `tests/test_timeout_classification.py`, `tests/test_seed_data.py`) | Complete | All Phase 2 offline tests reported passing. |
| **Phase 2F.2** | Unverified error semantics: `error_status_false_verdict` and `malformed_blank_status` set `attack_success=None`, `prevention_verified=False`, `outcome="error"` (excluded from `abr`/`bpr`), while independently verified mutating outcomes remain `bypassed` (`tests/test_benchmark_correctness.py`) | Complete | All Phase 2 offline tests reported passing. |
| **Phase 2F.3** | Final documentation & config reconciliation (`README.md`, `HANDOVER.md`, `CHANGELOG.md`, `Makefile`, `.env.example`) | Complete | Docs/config only; no Python files modified; no Docker or benchmarks executed. |

---

## Reconciled Facts (Phase 2F.3)

- **Benchmark CLI entry point:** `dbinjection/run_benchmark.py`, invoked as `python -m dbinjection.run_benchmark --label <1k|10k|100k>` (with optional `--perf-n`, `--perf-warmup`, `--skip-security`, `--skip-performance`). The earlier Phase 2D.1 note about root `run_benchmark.py` missing is resolved.
- **Configuration labels:** `a` = Vulnerable, `b` = Parameterized/secure, `c` = Blocklist filtering, `d` = Hardened with access control (fixes the `b`/`c` inversion present in the Phase 2E draft).
- **Operations:** `login`, `search`, `lookup`, `profile`.
- **Dataset scales:** `1k` (`1,000` users, `100` products), `10k` (`10,000` users, `500` products), `100k` (`100,000` users, `5,000` products).
- **Credential field name:** `password` (not `password_hash`), matching `dbinjection/performance_benchmark.py` and `tests/test_benchmark_correctness.py`.
- **`.env.example` parity:** All 28 variables match `dbinjection/config.py`, and all 8 Compose-interpolated variables (`PG_ADMIN_USER`, `PG_ADMIN_PASSWORD`, `PG_DB`, `PG_PORT`, `MONGO_USER`, `MONGO_PASSWORD`, `MONGO_DB`, `MONGO_PORT`) match `docker-compose.yaml`. Private `.env` was not touched.
- **MongoDB `users_safe` view limitation:** Documented in `README.md` (read-only projection over `users`, does not enforce column-level `UPDATE` restrictions, requires separate role scoping to block direct `users` reads, and acts only as a convention when MongoDB runs unauthenticated).

---

## Phase 3 — Live Database Verification Checklist (PENDING)

- [ ] Install Docker Desktop (Windows) / Docker Engine and verify `docker --version` and `docker compose version`.
- [ ] Copy `.env.example` to `.env` (if not already present) and replace all `replace-with-local-*` placeholder passwords with unique local-only passwords (set both `MONGO_USER` and `MONGO_PASSWORD` if testing authenticated MongoDB).
- [ ] Confirm `dbinjection/seed_data.py --help` flags match `Makefile` (`--num-users`, `--wait-timeout`, `--wait-only`, `--check-target`, `--dry-run`) and confirm how product counts (`100`, `500`, `5,000`) are selected per scale.
- [ ] Validate Compose config: `docker compose --env-file .env config --quiet`.
- [ ] Start containers and wait for health checks: `docker compose --env-file .env up -d --wait --wait-timeout 60`.
- [ ] Confirm port bindings remain strictly on `127.0.0.1` via `docker compose --env-file .env ps`.
- [ ] Load `.env` safely in PowerShell and run `.\.venv\Scripts\python -m dbinjection.seed_data --wait-only --wait-timeout 60`.
- [ ] Seed and verify idempotency across `1k` (`1,000` / `100`), `10k` (`10,000` / `500`), and `100k` (`100,000` / `5,000`).
- [ ] Verify PostgreSQL role isolation and grants live:
  - `PG_FULL_USER` performs expected DML on `public.users` and `public.products`.
  - `PG_HARDENED_USER` can `SELECT` on `public.users` / `public.products` and `UPDATE (email)` only on `public.users`, and is denied `INSERT`, `DELETE`, DDL, and updates to non-`email` columns.
  - Per-role `statement_timeout` and `lock_timeout` apply at runtime.
- [ ] Verify MongoDB `users_safe` view omits `password`, test behavior under `d`, and verify whether direct reads to `users` are restricted when authentication is enabled.
- [ ] Execute live benchmark runs separately from setup across `a–d`, `login/search/lookup/profile`, and `1k/10k/100k`, and verify `results/performance_warmup_failures_<label>.csv` handling.
- [ ] Audit final outputs (confirm zero credentials/private paths) before copying verified results to `results/final/` and `outputs/final/`.
- [ ] Shut down cleanly (`docker compose --env-file .env down --remove-orphans`, or `-v` to wipe lab volumes).
- [ ] Restore the original verbatim text of Phases 4–8 above from your local roadmap document if needed.