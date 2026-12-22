# HANDOVER — dbinjection Local Laboratory

**Current Milestone:** Phase 2E Complete (Documentation & `.gitignore`)  
**Next Milestone:** Phase 3 — Live Database Verification & Benchmarking (**PENDING — Docker not installed**)  
**Date Updated:** 2026-12-23

---

## Status Summary

| Phase | Scope | Status | Evidence / Notes |
|---|---|---|---|
| Phase 2A–2C | Earlier implementation corrections & modular refactoring | Reported complete by project owner | Exact module list/diffs were not attached in this Phase 2E session; verify names and constants locally. |
| Phase 2D.1 | `.env.example`, `dbinjection/backends.py`, `dbinjection/config.py` | Complete (offline verified) | User confirmed `Phase 2D.1 offline checks passed`; `git status --short` showed only those 3 files modified. |
| Phase 2D.2 | `docker-compose.yaml`, `dbinjection/seed_data.py`, `scripts/setup.sh`, `Makefile` | Files delivered; local offline check run pending confirmation | No live container startup executed because Docker is not installed. |
| Phase 2E | `README.md`, `HANDOVER.md`, `AGENTS.md`, `CHANGELOG.md`, `.gitignore` | Complete | Documentation and Git ignore rules updated; zero Python files modified; no live runs executed. |
| **Phase 3** | **Docker install, live DB verification, seeding audit, and benchmark execution** | **PENDING** | Blocked until Docker is installed locally. |

---

## What Remains Unverified / Pending in Phase 3

No live database verification, container startup, integration testing, or benchmark measurement has been executed yet. Do not treat Phase 2 offline checks as proof of live runtime behavior.

### Pre-Phase-3 Local Reconciliation (Offline, Before Installing Docker)
- [ ] Run Phase 2D.2 offline checks in PowerShell (`py_compile`, `--check-target`, `--dry-run`, `unittest discover`).
- [ ] Compare `git diff dbinjection/seed_data.py` against local handlers to verify exact table names, column names (e.g., `password` vs. `password_hash`), MongoDB collection names (`users`, `users_safe`, `products`), and existing dataset scale presets.
- [ ] Locate the real benchmark CLI entrypoint (`run_benchmark.py` does not exist at repo root):
  ```powershell
  Get-ChildItem -Path ., dbinjection -Filter *.py -ErrorAction SilentlyContinue |
    Select-String -Pattern "argparse|if __name__" |
    Select-Object -Unique Path
  ```
- [ ] Run `<benchmark_cli.py> --help` to confirm no stale imports or renamed constants from `dbinjection/config.py`.
- [ ] Replace `[confirm in repo]` placeholders in `README.md` with verified Phase 2A–2C module names, exact `(a)–(d)` configuration labels, the exact 4 operation names, exact Small/Medium/Large row counts, and exact evaluator metric/outcome enum names.
- [ ] Inspect `.gitignore` behavior locally with `git status --short` and `git check-ignore -v .env .venv results/tmp.csv results/final/example.csv`.

### Phase 3 Live Database Verification Checklist (After Docker Installation)
- [ ] Install Docker Desktop (Windows) / Docker Engine and confirm `docker --version` and `docker compose version`.
- [ ] Copy `.env.example` to `.env` and replace all `replace-with-local-*` placeholder passwords with unique local-only passwords (also set `MONGO_USER` / `MONGO_PASSWORD` if testing authenticated MongoDB).
- [ ] Validate Compose config: `docker compose --env-file .env config --quiet`.
- [ ] Confirm port bindings stay strictly on `127.0.0.1` (`docker compose --env-file .env ps`).
- [ ] Start containers and wait for health checks: `docker compose --env-file .env up -d --wait --wait-timeout 60`.
- [ ] Load `.env` into PowerShell and verify live readiness queries: `.\.venv\Scripts\python -m dbinjection.seed_data --wait-only --wait-timeout 60`.
- [ ] Run deterministic seeding against `dbinjection_lab`: `.\.venv\Scripts\python -m dbinjection.seed_data --wait-timeout 60`.
- [ ] Verify PostgreSQL role isolation and grants live:
  - Confirm `PG_FULL_USER` can run expected DML on `public.users` and `public.products` only.
  - Confirm `PG_HARDENED_USER` can `SELECT` on `public.users` / `public.products` and `UPDATE (email)` on `public.users`, and is **denied** `INSERT`, `DELETE`, DDL, and updates to non-`email` columns.
  - Confirm `statement_timeout` and `lock_timeout` apply to runtime roles.
  - Confirm MongoDB `users_safe` documents exclude `password_hash`.
- [ ] Verify seeding re-run idempotency (same row counts and deterministic rows when re-run with identical `--seed`).
- [ ] Run the full test suite (offline + live DB tests if present).
- [ ] Execute benchmarks separately from setup across all 4 configurations, 4 operations, and 3 dataset scales.
- [ ] Audit final outputs (strip any secrets/local paths if present) before copying publication-ready tables/charts to `results/final/` or `outputs/final/`.
- [ ] Shut down cleanly (`docker compose --env-file .env down --remove-orphans`, or `-v` to wipe lab volumes).

---

## Known Notes & Risks

- **Missing root CLI assumption:** `run_benchmark.py` is absent at the repository root. Pass `BENCH_CMD` when using `make benchmark`, or run the discovered CLI directly in PowerShell.
- **Unverified test counts:** Only `Phase 2D.1 offline checks passed` has been observed directly; do not cite unit test totals or pass counts until the full `unittest` output is recorded.
- **Schema mismatch risk:** `seed_data.py` was written in Phase 2D.2 without inspecting the local query handlers directly; verify column/field parity before live runs.
- **Do not run against non-lab databases:** `seed_data.py` restricts seeding to loopback hosts and dedicated lab database names (`dbinjection_lab`, `dbinjection`, `dbinjection_test`, or `dbinjection_*_lab/_test`). Never weaken these guards.
- **No fabricated artifacts:** Do not commit invented screenshots, charts, or placeholder benchmark numbers into `results/final/` or `outputs/final/`.