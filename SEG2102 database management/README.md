# dbinjection — Local Database Injection Security & Performance Lab

A **local-only** experimental laboratory for evaluating SQL injection (PostgreSQL 16) and NoSQL injection (MongoDB 7.0) defenses across multiple security configurations, database operations, and synthetic dataset scales.

> **Security Warning:** This project intentionally includes vulnerable baseline behavior for controlled laboratory evaluation. Exposed database ports are bound strictly to `127.0.0.1`. Never deploy this lab, its credentials, or its vulnerable configurations on a shared, LAN, or public network.

> **Project Status (Phase 2E):** Offline refactoring and documentation are finalized. **Docker is not yet installed**, and **no live database verification, container startup, or benchmark runs have been executed**—all live runs remain pending in Phase 3. No benchmark results, screenshots, or charts are included yet.

---

## Repository Structure

> **Note:** Entries marked `[confirm in repo]` represent Phase 2A–2C modules or paths whose exact filenames were not attached during Phase 2E documentation updates. Verify and fill those exact names from your local checkout (`Get-ChildItem -Recurse -Name *.py`).

```text
.
├── .env.example                 # Template environment variables (placeholder secrets only)
├── .gitignore                   # Excludes .env, venvs, temp/raw artifacts; allows results/final/
├── AGENTS.md                    # Operational rules and guardrails for automated coding agents
├── CHANGELOG.md                 # Phase-by-phase change history
├── docker-compose.yaml          # Localhost-only PostgreSQL 16 and MongoDB 7.0 services + health checks
├── HANDOVER.md                  # Current phase status and pending Phase 3 live verification checklist
├── Makefile                     # Separate POSIX targets: setup-env, setup, up, wait, seed, test, benchmark, down
├── README.md                    # Project documentation and Windows PowerShell workflow
├── requirements.txt             # Python dependencies
├── scripts/
│   └── setup.sh                 # Env setup, safe .env loading, Compose --wait, live readiness check, seeding
├── dbinjection/
│   ├── __init__.py              # Package marker [confirm in repo]
│   ├── config.py                # Phase 2D.1: env config, loopback-only URI checks, encoding, timeout kwargs
│   ├── backends.py              # Phase 2D.1: PostgreSQL/MongoDB backend adapters and timeout dispatch
│   ├── seed_data.py             # Phase 2D.2: lab target guards, readiness polling, safe PG DDL, deterministic seeding
│   └── [Phase 2A–2C modules]    # [confirm exact filenames in repo: handlers, payloads, evaluation, runner, CLI]
├── tests/
│   └── test_*.py                # Offline unit tests [confirm exact test filenames in repo]
├── results/
│   └── final/                   # Reserved for verified final research outputs (published after Phase 3)
└── outputs/
    └── final/                   # Reserved for verified final exported tables/charts (published after Phase 3)
```

> `run_benchmark.py` was **not** present at the repository root during Phase 2D.1 checks. Locate the actual CLI entrypoint in PowerShell before running benchmarks (see [Locate the Benchmark CLI](#locate-the-benchmark-cli)).

---

## Module Responsibilities

| Path | Responsibility | Verification Status |
|---|---|---|
| `dbinjection/config.py` | Loads database settings from environment variables; enforces loopback-only hosts (`127.0.0.1` / `localhost` / `::1`); URI-encodes credentials; constructs PostgreSQL and MongoDB connection/timeout kwargs. | Modified & passed Phase 2D.1 offline checks. |
| `dbinjection/backends.py` | Executes database operations against PostgreSQL 16 and MongoDB 7.0 adapters with timeout-aware dispatch from `config.py`. | Modified & passed Phase 2D.1 offline checks. |
| `dbinjection/seed_data.py` | Validates loopback-only URIs and dedicated lab DB allowlist/prefix (`current_database()` / `db.name` checked post-connect); polls DB readiness without fixed sleeps (`--wait-only`); generates deterministic synthetic users/products (`--seed`, `--users`, `--products`); composes PostgreSQL role DDL, least-privilege grants, and per-role timeouts via `psycopg.sql.Identifier` / `sql.Literal`; seeds `users`, `users_safe`, and `products`. Supports `--check-target` and `--dry-run`. | Updated in Phase 2D.2; local offline check run pending confirmation. |
| `dbinjection/` handlers module `[confirm exact name]` | Implements the four benchmark operations across the four security configurations `(a)–(d)` for SQL and NoSQL. | Existing / Phase 2A–2C; verify schema alignment with `seed_data.py`. |
| `dbinjection/` payloads module `[confirm exact name]` | Defines controlled benign and injection test payloads (must remain isolated to this local lab). | Existing / Phase 2A–2C; unchanged in Phase 2D–2E. |
| `dbinjection/` evaluator / metrics module `[confirm exact name]` | Evaluates query results, classifies security outcomes, and aggregates security/performance metrics. | Existing / Phase 2A–2C; unchanged in Phase 2D–2E. |
| `dbinjection/` runner / reporting / CLI module `[confirm exact name]` | Orchestrates matrix execution across engines, configurations, operations, and scales, and writes run outputs. | Existing / Phase 2A–2C; confirm entrypoint filename in repo. |
| `docker-compose.yaml` | Defines `postgres:16` and `mongo:7.0` bound strictly to `127.0.0.1`, configured via `.env`, with `SCRAM-SHA-256` PG init args and `pg_isready` / `mongosh` ping health checks. | Updated in Phase 2D.2; live Compose check pending Docker install. |
| `scripts/setup.sh` | Safely loads `.env` without `eval` (caller env takes precedence), prepares `.venv`, blocks Docker start on placeholder passwords, uses `docker compose up -d --wait` plus live `--wait-only` probing, and separates setup from benchmarking (`--env-only`, `--skip-seed`). | Updated in Phase 2D.2. |
| `Makefile` | Provides separate targets for offline env setup, target validation, container startup, readiness polling, seeding, dry-run seeding, unit testing, benchmarking (`BENCH_CMD`), status, and shutdown. | Updated in Phase 2D.2. |
| `tests/test_*.py` | Offline unit test suite validating configuration, guards, and modular behavior without requiring live containers. | Verify locally via `unittest`. |

---

## Experimental Matrix

### Four Security Configurations (`a`–`d`)

Exact code-level defense names and handler mappings should be confirmed against the local handlers module before publishing Phase 3 results. Database-layer privilege boundaries configured in `dbinjection/seed_data.py` are:

| Config | Database Role / Collection Boundary (from Phase 2D.2) | Defense Layer `[confirm exact repo label]` |
|---|---|---|
| **a** | PostgreSQL: `PG_FULL_USER` (`SELECT, INSERT, UPDATE, DELETE` on `public.users`, `public.products`); MongoDB: `users`, `products` | Baseline vulnerable implementation `[confirm in repo]` |
| **b** | PostgreSQL: `PG_FULL_USER`; MongoDB: `users`, `products` | First defensive control (e.g., input validation / sanitization / allowlisting) `[confirm in repo]` |
| **c** | PostgreSQL: `PG_FULL_USER`; MongoDB: `users`, `products` | Parameterized / structured safe queries `[confirm in repo]` |
| **d** | PostgreSQL: `PG_HARDENED_USER` (`SELECT` on `public.users`, `public.products`; `UPDATE (email)` on `public.users` only; `statement_timeout` & `lock_timeout` set per role); MongoDB: `users_safe` (excludes `password_hash`) | Hardened defense-in-depth (parameterized queries + least-privilege DB role + reduced exposure + timeouts) `[confirm in repo]` |

### Four Operations

The seeded schema (`users` / `users_safe` and `products`) supports four benchmark operations across PostgreSQL and MongoDB. Confirm the exact operation identifiers and handler signatures against your local handlers module:

1. **Operation 1 `[confirm exact name]`** — User authentication / account lookup (`users` / `users_safe`).
2. **Operation 2 `[confirm exact name]`** — Product search / filtering (`products`).
3. **Operation 3 `[confirm exact name]`** — User profile / `email` update (`users`; matches `GRANT UPDATE (email)` on `PG_HARDENED_USER`).
4. **Operation 4 `[confirm exact name]`** — `[confirm exact operation name and target table/collection in local handlers module]`.

### Three Dataset Scales

Synthetic data generation in `dbinjection/seed_data.py` is deterministic via `--seed` (default `42`). Exact configured benchmark scale presets (Small / Medium / Large) were not attached during Phase 2E; record the verified values from your local runner/docs before Phase 3 execution:

| Scale Tier | Users (`--users`) | Products (`--products`) | Seed (`--seed`) | Notes |
|---|---|---|---|---|
| **Small** | `[confirm in repo]` | `[confirm in repo]` | `42` (default) | Current `seed_data.py` CLI default is `users=100`, `products=500`. |
| **Medium** | `[confirm in repo]` | `[confirm in repo]` | `42` (default) | Populate from existing repo preset constants. |
| **Large** | `[confirm in repo]` | `[confirm in repo]` | `42` (default) | Populate from existing repo preset constants. |

---

## Security Metrics, Performance Metrics & Outcome Classifications

> Confirm exact key names, calculation formulas, percentile methods, and enum labels against your local evaluator/metrics module before publishing Phase 3 artifacts.

### Security Metrics
- **Bypass / Exploit Success Rate:** Proportion of malicious payloads that achieved an unauthorized read, authentication bypass, unintended modification, or policy violation.
- **Block / Rejection Rate:** Proportion of malicious payloads rejected by validation, query parameterization, or database permissions.
- **Error & Timeout Rate:** Proportion of requests terminating with database/driver errors or exceeding `statement_timeout` / `lock_timeout` / MongoDB timeouts.
- **Benign Functional Correctness Rate:** Proportion of legitimate (non-malicious) requests returning expected results without false-positive blocking.
- **Data Exposure / Privilege Verification:** Whether sensitive fields (e.g., `password_hash`) or disallowed DML actions were prevented under configuration `d`.

### Performance Metrics
- **Latency Distribution:** Per-operation / per-configuration timing statistics (e.g., mean, median/p50, p95, p99, min/max) measured across both benign and attack workloads.
- **Throughput:** Completed operations per unit time (when reported by the runner).
- **Overhead vs. Baseline:** Relative latency/failure difference comparing configurations `b`, `c`, and `d` against `a`.
- **Timeout / Abort Count:** Number of operations cut off by enforced PostgreSQL/MongoDB timeouts.

### Outcome Classifications
Each test execution is classified according to the local evaluator's exact enum values `[confirm exact labels in local evaluator module]`, covering categories such as:
- **Exploit / Bypass Succeeded** (malicious objective verified against lab oracle/DB state)
- **Blocked / Prevented** (no unauthorized effect; payload safely parameterized, filtered, or denied by least-privilege grants)
- **Benign Pass** (legitimate request returned expected outcome)
- **Benign False Positive / Failure** (legitimate request erroneously blocked or returned wrong result)
- **Error / Exception** (runtime or DB driver error without successful exploit)
- **Timeout** (exceeded configured query, lock, or socket timeout)

---

## Windows PowerShell Workflow

Run all commands from the repository root (`SEG2102 database management`).

### 1. Installation & Offline Environment Setup (No Docker Required)

```powershell
# Create virtual environment and install dependencies
python -m venv .venv
.\.venv\Scripts\python -m pip install --disable-pip-version-check -r requirements.txt

# Create local .env from template (edit it afterward to replace all placeholder passwords)
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit `.env` and replace every `replace-with-local-*` placeholder password before starting Docker or running live seeding. Never commit `.env`.

### 2. Load `.env` into Current PowerShell Session (Safe, No `eval`)

Preserves any environment variables already set in your session and avoids `$` regex substitution issues inside passwords:

```powershell
Get-Content .env | ForEach-Object {
  $line = $_.Trim()
  if ($line -and -not $line.StartsWith('#') -and $line.Contains('=')) {
    $k, $v = $line -split '=', 2
    $k = $k.Trim()
    if ($k -match '^[A-Za-z_][A-Za-z0-9_]*$' -and -not (Test-Path "Env:$k")) {
      if ($v.Length -ge 2 -and (($v.StartsWith('"') -and $v.EndsWith('"')) -or ($v.StartsWith("'") -and $v.EndsWith("'")))) {
        $v = $v.Substring(1, $v.Length - 2)
      }
      Set-Item -Path "Env:$k" -Value $v
    }
  }
}
```

### 3. Offline Testing & Target Verification (No Docker Required)

```powershell
# Compile-check seeding script and validate loopback + dedicated lab DB guards
.\.venv\Scripts\python -m py_compile dbinjection\seed_data.py
.\.venv\Scripts\python -m dbinjection.seed_data --check-target
.\.venv\Scripts\python -m dbinjection.seed_data --dry-run

# Run full offline unit test suite
.\.venv\Scripts\python -m unittest discover -s tests -p "test_*.py" -v
```

### 4. Locate the Benchmark CLI

```powershell
Get-ChildItem -Path ., dbinjection -Filter *.py -ErrorAction SilentlyContinue |
  Select-String -Pattern "argparse|if __name__" |
  Select-Object -Unique Path
```

### 5. Database Startup & Readiness Checks (Phase 3 — Requires Docker)

```powershell
# Validate Compose YAML and environment interpolation
docker compose --env-file .env config --quiet

# Start PostgreSQL 16 and MongoDB 7.0 bound to 127.0.0.1 and wait for container health checks
docker compose --env-file .env up -d --wait --wait-timeout 60

# Verify readiness via live SELECT 1 and admin ping queries (load .env first)
.\.venv\Scripts\python -m dbinjection.seed_data --wait-only --wait-timeout 60

# Inspect container status and health
docker compose --env-file .env ps
```

### 6. Deterministic Database Seeding (Phase 3 — Load `.env` First)

```powershell
# Default deterministic seed (seed=42, users=100, products=500)
.\.venv\Scripts\python -m dbinjection.seed_data --wait-timeout 60

# Custom scale / seed example (replace counts with verified Small / Medium / Large presets)
.\.venv\Scripts\python -m dbinjection.seed_data --wait-timeout 60 --seed 42 --users <USER_COUNT> --products <PRODUCT_COUNT>
```

### 7. Benchmarking (Separate from Setup — Phase 3)

```powershell
# Replace <benchmark_cli.py> and <args> with the entrypoint found in Step 4
.\.venv\Scripts\python <benchmark_cli.py> --help
.\.venv\Scripts\python <benchmark_cli.py> <args>
```

### 8. Shutdown

```powershell
# Stop and remove containers while preserving database volumes
docker compose --env-file .env down --remove-orphans

# Stop containers AND delete local laboratory volumes (destructive)
docker compose --env-file .env down -v --remove-orphans
```

---

## Publishing Verified Research Outputs

Raw runs, scratch CSV/JSON files, logs, and temporary files under `results/` and `outputs/` are ignored by Git. Once Phase 3 live runs have been verified and audited (no credentials or `.env` dumps included), place publication-ready tables, summaries, and figures in:

- `results/final/` (e.g., summary CSV/JSON tables, figures)
- `outputs/final/` (e.g., exported charts/reports)

Files inside those directories (excluding `*.tmp`, `*.temp`, `*.partial`, and `*.log`) are allowed by `.gitignore`.

---

## Experimental Limitations

1. **Single-host loopback environment:** Both databases run locally in Docker bound to `127.0.0.1` without WAN latency, TLS termination, reverse proxies, connection poolers, or production networking.
2. **Pinned single-instance engines:** Results apply only to single-container `postgres:16` and `mongo:7.0` defaults—not replication, sharding, HA clusters, or other engine versions.
3. **Synthetic deterministic data:** Uniform/simple synthetic `users` and `products` records (default PRNG seed `42`) do not capture skewed real-world distributions, complex foreign-key schemas, or multi-collection transactions.
4. **Finite payload corpus:** Testing a curated set of injection payloads demonstrates relative resilience against known vectors; observing zero bypasses does **not** prove immunity against novel, second-order, encoded, or blind attacks.
5. **Virtualization & host jitter:** Timing measurements on Windows/Docker Desktop include container/WSL2 virtualization overhead and host background activity; use latency metrics comparatively within identical runs rather than as production capacity benchmarks.
6. **MongoDB auth defaults:** In `docker-compose.yaml`, `MONGO_INITDB_ROOT_USERNAME` and `MONGO_INITDB_ROOT_PASSWORD` default to empty strings if unset in `.env`. Keep `.env` configured and never bind port `27017` beyond `127.0.0.1`.
7. **Schema alignment check pending:** `dbinjection/seed_data.py` defines `password_hash` on `users` and omits it on `users_safe`. Confirm exact table/column/collection field parity with local query handlers prior to Phase 3 live runs.
8. **Offline-only verification so far:** As of Phase 2E, Docker is not installed and no live database connection, privilege-denial test, or benchmark measurement has been executed.