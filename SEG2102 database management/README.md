# dbinjection — Local Database Injection Security & Performance Lab

A **local-only** experimental laboratory for evaluating SQL injection (PostgreSQL 16) and NoSQL injection (MongoDB 7.0) defenses across four security configurations, four database operations, and three synthetic dataset scales.

> **Security Warning:** This project intentionally includes vulnerable baseline behavior for controlled laboratory evaluation. Exposed database ports are bound strictly to `127.0.0.1`. Never deploy this lab, its credentials, or its vulnerable configurations on a shared, LAN, or public network.

> **Project Status (Phase 2F.3):** Offline corrections, documentation, configuration reconciliation, and offline unit tests are complete. **Phase 3 live database verification and benchmark execution remain pending** (no live container runs or experimental results are recorded yet).

---

## Repository Structure

```text
.
├── .env.example                     # Environment template matching config.py and docker-compose.yaml (placeholders only)
├── .gitignore                       # Excludes .env, venvs, temp/raw outputs; allows results/final/ and outputs/final/
├── AGENTS.md                        # Operational rules and guardrails for automated coding agents
├── CHANGELOG.md                     # Phase-by-phase change history
├── docker-compose.yaml              # Localhost-only PostgreSQL 16 and MongoDB 7.0 services with health checks
├── HANDOVER.md                      # Phase 2 status, eight-phase roadmap, and pending Phase 3 checklist
├── Makefile                         # Separate POSIX targets: install, setup-env, setup, up, wait, seed, test, benchmark, down
├── README.md                        # Project documentation and Windows PowerShell workflow
├── requirements.txt                 # Python dependencies
├── scripts/
│   └── setup.sh                     # Safe .env loading, venv setup, Compose --wait, live readiness check, seeding
├── dbinjection/
│   ├── config.py                    # Env-driven config, loopback-only validation, credential encoding, timeouts
│   ├── backends.py                  # PostgreSQL 16 and MongoDB 7.0 backend adapters, dispatch, timeout handling
│   ├── seed_data.py                 # Target guards, readiness polling, deterministic seeding, PG roles/grants, users_safe view
│   ├── run_benchmark.py             # CLI harness (invoked via python -m dbinjection.run_benchmark)
│   ├── security_benchmark.py        # Security suite execution, outcome verification, error/timeout handling, CSV output
│   ├── performance_benchmark.py     # Workload builder, warm-up, timed dispatch, DB-state checks, latency/QPS aggregation
│   ├── metrics.py                   # Security outcome classification, mutually exclusive counts, ABR/BPR/Error/Inconclusive/FPR
│   ├── verification.py              # Baseline fetching, target user reset/state reads, benign & mutating attack verification
│   └── results_io.py                # Atomic CSV writing and scale_label upserting
├── tests/
│   ├── test_benchmark_correctness.py # Offline tests for backends lifecycle, performance checks, and security correctness
│   ├── test_timeout_classification.py # Offline tests for timeout classification behavior
│   └── test_seed_data.py            # Offline tests for seed_data target guards and dry-run/check-target CLI
├── results/
│   └── final/                       # Verified final research outputs (published after Phase 3)
└── outputs/
    └── final/                       # Verified final exported tables/charts (published after Phase 3)
```

Additional package files (such as package initialization, SQL/NoSQL operation handlers, and payload definitions) reside under `dbinjection/`, and any additional test modules reside under `tests/`. Run `Get-ChildItem -Recurse -File -Filter *.py` from the repository root to list every Python file in your checkout.

---

## Module Responsibilities

| Path | Responsibility |
|---|---|
| `dbinjection/config.py` | Reads all 28 environment variables directly from `os.environ` (no `python-dotenv` dependency); enforces loopback-only hosts (`127.0.0.1`, `localhost`, `::1`); validates ports, control characters, and positive-integer timeouts; constructs PostgreSQL DSNs/timeout options and MongoDB URIs/timeouts. |
| `dbinjection/backends.py` | Manages PostgreSQL (`psycopg`) and MongoDB (`pymongo`) connections (`Backends`), implements resource cleanup via `close()`, and routes `dispatch` / `timed_dispatch` calls with configured timeouts. |
| `dbinjection/seed_data.py` | Validates loopback-only targets and dedicated lab database names (`--check-target`); polls readiness without fixed sleeps (`--wait-only`); generates deterministic synthetic `users` and `products` (`--num-users`); supports `--dry-run`; configures PostgreSQL roles (`PG_FULL_USER`, `PG_HARDENED_USER`), grants, and timeouts; provisions MongoDB `users`, `users_safe` view, and `products`. |
| `dbinjection/run_benchmark.py` | Primary benchmark CLI (`python -m dbinjection.run_benchmark`). Validates `--label`, `--perf-n`, `--perf-warmup`, `--skip-security`, and `--skip-performance`, runs security and/or performance suites, resets target state around security runs, and closes backends cleanly. |
| `dbinjection/security_benchmark.py` | Executes malicious and benign payloads across `(db_kind, config, operation)`, enforces baseline reset verification for mutating payloads, records driver/malformed/blank-status errors as `attack_success=None` and `prevention_verified=False` (without masking independently verified mutations), and writes security CSV outputs. |
| `dbinjection/performance_benchmark.py` | Builds equivalent cross-DB workloads from seeded `users` and `products`, runs unmeasured warm-ups (logging failures to `performance_warmup_failures_<label>.csv`), times only `dispatch(...)`, verifies responses and persisted `profile` mutations outside timing, restores baseline user state (aborting on restore failure), and computes latency/QPS summaries. |
| `dbinjection/metrics.py` | Classifies security records into mutually exclusive malicious and benign outcomes, computes counts and percentages (`abr`, `bpr`, `error_rate`, `inconclusive_rate`, `fpr`, `benign_ok_rate`, `benign_inconclusive_rate`), groups results by `(db_kind, config)`, and formats terminal summaries. |
| `dbinjection/verification.py` | Provides baseline loading (`fetch_expected_baselines`), user state inspection (`fetch_user_state`), expected product queries (`_fetch_expected_products`), target reset (`reset_target`), and verification helpers (`verify_benign_result`, `verify_mutating_attack`, `_is_verified_attack_prevention`). |
| `dbinjection/results_io.py` | Implements atomic CSV writing (`_write_csv_atomic`) and per-scale row replacement (`_upsert_scale_csv`). |
| `docker-compose.yaml` | Defines `postgres:16` (`dbinjection-postgres`) and `mongo:7.0` (`dbinjection-mongodb`) bound strictly to `127.0.0.1`, SCRAM-SHA-256 init args for PostgreSQL, and `pg_isready` / `mongosh` ping health checks. |
| `scripts/setup.sh` | Safely loads `.env` without `eval`, prepares `.venv`, blocks container startup on placeholder passwords, uses `docker compose up -d --wait` plus live `--wait-only` probing, and separates setup from benchmarking (`--env-only`, `--skip-seed`). |
| `Makefile` | Separates `install`, `setup-env`, `setup`, `check-target`, `up`, `wait`, `seed`, `seed-dry-run`, `test`, `benchmark`, `status`, `down`, and `down-volumes`. |

---

## Experimental Matrix

### Four Security Configurations (`a`–`d`)

| Config | Name | Description & Database Boundary |
|---|---|---|
| **a** | **Vulnerable** | Baseline vulnerable implementation without query parameterization or blocklist defense. PostgreSQL runs under `PG_FULL_USER`; MongoDB queries `users` and `products`. |
| **b** | **Parameterized/secure** | Uses parameterized SQL queries and structured/safe MongoDB queries. PostgreSQL runs under `PG_FULL_USER`; MongoDB queries `users` and `products`. |
| **c** | **Blocklist filtering** | Applies blocklist-based input filtering prior to query execution. PostgreSQL runs under `PG_FULL_USER`; MongoDB queries `users` and `products`. |
| **d** | **Hardened with access control** | Combines defensive query handling with least-privilege database access control and role-level timeouts. PostgreSQL runs under `PG_HARDENED_USER` (`SELECT` on `public.users` and `public.products`, `UPDATE (email)` only on `public.users`, plus per-role `statement_timeout` and `lock_timeout`); MongoDB uses the `users_safe` projection view (omitting `password`). |

### Four Operations

`PERF_OPERATIONS = ("login", "search", "lookup", "profile")`

| Operation | Target Entity | Logical Input (SQL / NoSQL) | Verified Expected Output (`request_ok=True`) |
|---|---|---|---|
| **`login`** | `users` (`users_safe` on read where applicable) | `(username, password)` | Dict with exact keys `{id|uid, username, role}` matching baseline user. |
| **`search`** | `products` | `(kw,)` / `({"keyword": kw},)` | List of product dicts matching baseline records exactly (`{id, name, category, price}` for SQL; `{name, category, price}` for NoSQL; order-insensitive). |
| **`lookup`** | `users` (`users_safe` on read where applicable) | `(sql_id,)` / `(nosql_uid,)` | Single-element list `[{id|uid, username, email, role}]` matching baseline user. |
| **`profile`** | `users` | `(sql_id, email)` / `(nosql_uid, {"email": email})` | `{"rows_affected": 1}` (SQL) or `{"matched": 1, "modified": 1}` (NoSQL), **plus** persisted DB state verification before baseline restore (both outside timing). |

### Three Dataset Scales

| Scale Label (`--label`) | Users (`--num-users`) | Products |
|---|---|---|
| **`1k`** | `1,000` | `100` |
| **`10k`** | `10,000` | `500` |
| **`100k`** | `100,000` | `5,000` |

---

## Security Outcome Classifications & Metrics

Implemented in `dbinjection/metrics.py`. Undefined rates (zero denominator) return `None` and print as `N/A` rather than `0.0`.

### Malicious Outcome Classifications (Denominator: `n_attack`, includes mutating categories)

Mutating categories are `stacked_query` and `mass_assignment`. Precedence is evaluated strictly in this order:

1. **`bypassed`** (`OUTCOME_BYPASSED`): `attack_success is True` (even if `status` is `error` or `blocked`, e.g., an independently verified state mutation).
2. **`error`** (`OUTCOME_ERROR`): `status == "error"` without verified attack success (includes handler exceptions, malformed/blank status responses, and mutating errors where state mutation was not verified).
3. **`blocked`** (`OUTCOME_BLOCKED`): `attack_success is False` AND (`prevention_verified is True`, OR `prevention_verified is None` and `status == "blocked"`).
4. **`inconclusive`**