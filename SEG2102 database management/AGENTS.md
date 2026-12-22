# AGENTS.md — Operational Guidelines for Automated Coding Agents

## Scope & Safety Boundaries

1. **Local laboratory only.** Never modify `docker-compose.yaml`, `dbinjection/config.py`, or `dbinjection/seed_data.py` to bind databases beyond `127.0.0.1` / `localhost` / `::1`, bypass URI/DSN validation, or target non-laboratory databases (`postgres`, `admin`, `config`, `local`, `prod`, `production`, etc.).
2. **Preserve secrets hygiene.** Never read, print, commit, or hardcode real credentials from `.env`. Use `.env.example` with placeholder values only.
3. **Never weaken defenses unintentionally.** Keep PostgreSQL role DDL/grants composed strictly via `psycopg.sql.Identifier` and `sql.Literal`, preserve least-privilege separation between `PG_FULL_USER` (configs `a`–`c`) and `PG_HARDENED_USER` (config `d`), and keep `users_safe` free of password hashes.
4. **Do not invent evidence.** Never fabricate unit test counts, benchmark numbers, logs, screenshots, charts, or unverified filenames. If a file or output was not inspected, say so explicitly.
5. **Respect phase boundaries.** Do not edit Python implementation files, payloads, handlers, or evaluation logic during documentation-only phases, and do not execute live container or benchmark runs unless explicitly instructed and Docker is available.

## Repository Conventions

- **Environment setup vs. benchmarking:** Keep setup, readiness checks, seeding, testing, benchmarking, and shutdown as separate commands/targets (`Makefile`, `scripts/setup.sh`, PowerShell instructions in `README.md`).
- **No fixed startup sleeps:** Use Compose health checks (`--wait`) and bounded readiness polling (`dbinjection.seed_data --wait-only`) rather than fixed `sleep` delays.
- **Safe `.env` parsing:** Never `eval` or `source` untrusted `.env` files in shell scripts or Makefiles; preserve caller-provided environment variable precedence.
- **Deterministic seeding:** Preserve PRNG seeding (`--seed`, default `42`) and configurable dataset scale flags (`--users`, `--products`).
- **CLI entrypoint:** Do not assume `run_benchmark.py` exists at the repository root—discover the actual CLI script first.
- **Windows compatibility:** Provide Windows PowerShell equivalents for setup, offline tests, DB startup, seeding, benchmarking, and shutdown alongside POSIX `make` / `bash` commands.

## Git & Output Hygiene

- Keep `.env`, `.venv/` / `venv/`, Python caches, logs, local DB data/dumps, and temporary/raw benchmark artifacts untracked (enforced by `.gitignore`).
- Store **only** verified, publication-ready final research outputs under `results/final/` or `outputs/final/` (and keep scratch/temp files out of those directories).
- Before declaring a phase complete, report exact `git status --short` output and exact verification commands run (distinguishing offline checks from pending live Phase 3 checks).