# A Comparative Study of SQL and NoSQL Injection Attacks and Prevention Techniques

**SEG2102 — Database Management | Final Assessment**

This project is a reproducible, local database security and performance laboratory comparing PostgreSQL (SQL) and MongoDB (NoSQL). A Python benchmark harness evaluates four security configurations across four database operations and three synthetic dataset sizes. The repository contains the implementation, offline tests, experiment workflow, verified screenshots, and final charts and tables.

> **Local laboratory only.** Configuration A intentionally includes vulnerable behavior for controlled educational testing. Both databases are bound to loopback addresses (127.0.0.1). Use only the dedicated synthetic `dbinjection_lab` databases. Do not expose this environment to a LAN or the internet, target real systems, or use real user data. Keep local credentials out of Git.

## Contents

- [Project overview](#1-project-overview)
- [Repository structure](#2-repository-structure)
- [Experimental design](#3-experimental-design)
- [Environment and setup](#4-environment-and-setup)
- [Running the experiments](#5-running-the-experiments)
- [Verification and screenshots](#6-verification-and-screenshots)
- [Security benchmark results](#7-security-benchmark-results)
- [Performance benchmark results](#8-performance-benchmark-results)
- [Scalability benchmark results](#9-scalability-benchmark-results)
- [Output files and reproducibility](#10-output-files-and-reproducibility)

## 1. Project overview

The laboratory provides a consistent application-level workload for examining the effects of injection-prevention techniques on security outcomes and response latency.

| Component | Technology / purpose |
|---|---|
| SQL database | PostgreSQL 16 |
| NoSQL database | MongoDB 7.0 |
| Experiment harness | Python, psycopg and PyMongo |
| Test suite | pytest and offline mocks |
| Data | Deterministically generated synthetic users and products |
| Database deployment | Docker Compose with localhost-only ports and health checks |
| Visualizations | Matplotlib and CSV-derived comparison tables |

**Experiment status:** live database readiness, deterministic seeding, offline regression tests, smoke testing, full benchmark runs and chart generation have been completed. The final benchmark covers 420 security case executions and 96,000 measured performance requests. The published artifacts exclude smoke-test data.

## 2. Repository structure

```text
SEG2102 database management/
├── dbinjection/
│   ├── __init__.py
│   ├── config.py
│   ├── backends.py
│   ├── handlers.py
│   ├── payloads.py
│   ├── seed_data.py
│   ├── run_benchmark.py
│   ├── security_benchmark.py
│   ├── performance_benchmark.py
│   ├── verification.py
│   ├── metrics.py
│   └── results_io.py
├── tests/
│   └── test_*.py
├── scripts/
│   ├── setup.sh
│   ├── generate_security_charts.py
│   ├── generate_performance_charts.py
│   └── generate_scalability_charts.py
├── docs/
│   └── screenshots/                 # 27 experiment evidence images
├── report-notes/
│   └── README.md
├── results/
│   └── final/
│       ├── figures/                 # 22 generated PNG charts
│       └── tables/                  # 4 CSV and 3 Markdown tables
├── .env.example
├── .gitignore
├── AGENTS.md
├── CHANGELOG.md
├── HANDOVER.md
├── docker-compose.yaml
├── Makefile
├── pyproject.toml
├── requirements.txt
└── README.md
```

The tree shows the principal project files and publication-ready outputs. Local environment files, virtual environments, database volumes, smoke runs and working benchmark CSVs are omitted.

| Module | Responsibility |
|---|---|
| `config.py`, `backends.py` | Environment configuration, safe local connections, timeouts and database dispatch |
| `handlers.py`, `payloads.py` | Operation implementations and controlled test cases |
| `seed_data.py` | Target validation, readiness, synthetic data, PostgreSQL roles and MongoDB safe view |
| `run_benchmark.py` | Benchmark CLI and orchestration |
| `security_benchmark.py`, `verification.py` | Test execution, verification of outcomes and state restoration |
| `performance_benchmark.py` | Warm-up, measured requests, correctness checks and latency statistics |
| `metrics.py`, `results_io.py` | Outcome aggregation and CSV storage |
| `scripts/generate_*_charts.py` | Offline chart and table generation |

## 3. Experimental design

### Security configurations

| Configuration | Prevention technique | PostgreSQL | MongoDB |
|---|---|---|---|
| A | Vulnerable baseline | Intentionally unsafe query construction | Intentionally unsafe query construction |
| B | Secure query handling | Parameterized queries | Structured queries and input validation |
| C | Blocklist filtering | Input filtering | Input filtering |
| D | Hardened defense-in-depth | Secure queries, restricted database role and role-level timeouts | Secure queries and a password-excluding view for applicable reads |

PostgreSQL uses an unrestricted-for-the-test application role for A–C and a restricted role for D; the hardened role can update email but cannot update role or password columns. MongoDB's `users_safe` projection view excludes passwords; it is not evidence of equivalent database-enforced role restrictions.

### Operations

| Operation | Purpose |
|---|---|
| Login | Authenticate a synthetic user |
| Search | Find products matching a keyword |
| Lookup | Retrieve a user record |
| Profile update (`profile`) | Update an allowed user field and verify persisted state |

### Dataset sizes and workload

| Scale label | Synthetic users | Synthetic products | Security executions | Measured performance requests |
|---|---:|---:|---:|---:|
| 1k | 1,000 | 100 | 140 | 32,000 |
| 10k | 10,000 | 500 | 140 | 32,000 |
| 100k | 100,000 | 5,000 | 140 | 32,000 |
| **Total** | — | — | **420** | **96,000** |

- Deterministic seeding uses the default seed of 42.
- Each scale repeats the same test cases for all four configurations: 11 attack and 7 benign cases for PostgreSQL, and 10 attack and 7 benign cases for MongoDB.
- The final security dataset therefore contains 252 attack executions and 168 benign executions.
- Performance: 2 databases × 4 configurations × 4 operations × 3 dataset scales = 96 combinations.
- Each performance combination uses 10 configured warm-up requests and 1,000 measured requests. Warm-ups are excluded from measured results.
- Performance measurements time operation dispatch. Correctness and applicable persisted-state checks and restoration take place outside the measured interval.

### Metrics

| Metric | Definition |
|---|---|
| Attack blocking rate (ABR) | Verified blocked attack executions / all attack executions × 100% |
| Bypass rate (BPR) | Verified successful attack executions / all attack executions × 100% |
| Error rate | Attack executions classified as errors / all attack executions × 100% |
| Inconclusive rate | Inconclusive attack executions / all attack executions × 100% |
| False positive rate (FPR) | Benign executions classified as false positives / all benign executions × 100% |
| Mean / median latency | Mean / median duration of successful measured requests, in ms |
| P95 latency | 95th percentile duration of successful measured requests, in ms |
| Estimated QPS | 1,000 / mean latency in ms; a reciprocal-latency estimate, not measured concurrent throughput |

Attack outcomes are mutually exclusive. Errors and inconclusive outcomes are not counted as verified prevention. Rate denominators and the number of attempts are retained in the final tables.

## 4. Environment and setup

### Recorded experiment environment

| Item | Recorded value |
|---|---|
| OS | Windows 11 Pro, 64-bit |
| CPU | 11th Gen Intel Core i3-1115G4 @ 3.00 GHz (2 physical cores) |
| RAM | Approximately 7.8 GB |
| Python | 3.14.5 |
| Docker Engine | 29.10.2 |
| Docker Compose | 5.8.1 |
| PostgreSQL | `postgres:16` Docker image; psql client reported 16.16 |
| MongoDB | `mongo:7.0` Docker image; mongod reported 7.0.50 |

### Prerequisites

- Python and the packages in [requirements.txt](SEG2102%20database%20management/requirements.txt).
- Docker Desktop with Docker Compose on Windows, or a working Docker Engine and Compose installation on Linux/macOS, **for live database experiments only**.
- Offline unit tests and processing existing benchmark data do not require running database containers.

Run all commands from the `SEG2102 database management/` subdirectory, which contains `docker-compose.yaml`.

### Windows PowerShell setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

On a new installation, replace the three PostgreSQL password placeholders in `.env` with distinct local passwords. Keep the dedicated database name `dbinjection_lab` and loopback hosts. Retain the configured laboratory role names; leave optional full-URI overrides commented out unless deliberately configured. Never commit or share `.env`. For an existing database volume use the credentials with which it was initialized; editing an environment variable does not automatically change stored database credentials.

### Offline tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

The recorded offline test run passed **67 tests and 262 subtests**.

### Start and verify the local databases

Open Docker Desktop and wait for the engine to start. Then run:

```powershell
docker compose --env-file .env config --quiet
docker compose --env-file .env up -d --wait --wait-timeout 120
docker compose --env-file .env ps
```

The expected services are `dbinjection-postgres` and `dbinjection-mongodb`, both healthy, with ports 5432 and 27017 respectively bound to 127.0.0.1.

Validate configuration and actual Python database connectivity:

```powershell
.\.venv\Scripts\python.exe -c "from dotenv import load_dotenv; load_dotenv('.env', override=True); from dbinjection.seed_data import main; raise SystemExit(main(['--check-target']))"
.\.venv\Scripts\python.exe -c "from dotenv import load_dotenv; load_dotenv('.env', override=True); from dbinjection.seed_data import main; raise SystemExit(main(['--wait-only','--wait-timeout','60']))"
```

The explicit dotenv calls load the local configuration before importing the benchmark modules. Use a clean terminal without conflicting environment overrides when starting Docker Compose.

## 5. Running the experiments

### Example: 1k dataset

> Reseeding rebuilds the dedicated synthetic lab data. Only run these commands against the local laboratory databases. Preserve any existing run CSVs before reproducing a scale. The benchmark writer may replace results for an existing scale label.

Seed the dataset:

```powershell
.\.venv\Scripts\python.exe -c "from dotenv import load_dotenv; load_dotenv('.env', override=True); from dbinjection.seed_data import main; raise SystemExit(main(['--num-users','1000','--products','100','--wait-timeout','60']))"
```

Run the controlled security benchmark:

```powershell
.\.venv\Scripts\python.exe -c "from dotenv import load_dotenv; load_dotenv('.env', override=True); from dbinjection.run_benchmark import main; main()" --label 1k --skip-performance
```

Run the performance benchmark separately:

```powershell
.\.venv\Scripts\python.exe -c "from dotenv import load_dotenv; load_dotenv('.env', override=True); from dbinjection.run_benchmark import main; main()" --label 1k --skip-security --perf-n 1000 --perf-warmup 10
```

Repeat these three steps, changing the dataset sizes and both benchmark labels as specified below. Verify successful seeding before benchmarking each scale.

| Run | `--num-users` | `--products` | `--label` | Readiness timeout (seconds) |
|---|---:|---:|---|---:|
| 1k | 1000 | 100 | 1k | 60 |
| 10k | 10000 | 500 | 10k | 60 |
| 100k | 100000 | 5000 | 100k | 120 |

Use the same `--perf-n 1000 --perf-warmup 10` for each final scale. A separate smoke test used 100 users, 100 products and label `smoke`, with 10 measured requests per performance combination. It is excluded from the final tables and charts.

### Generate tables and figures

Once all three final scales are present in the local `results/` directory:

```powershell
.\.venv\Scripts\python.exe scripts/generate_security_charts.py
.\.venv\Scripts\python.exe scripts/generate_performance_charts.py
.\.venv\Scripts\python.exe scripts/generate_scalability_charts.py
```

These scripts read benchmark CSVs and produce working outputs in `results/figures/` and `results/tables/`. They do not need running database containers when the required CSV inputs already exist.

### Stop the laboratory

```powershell
docker compose --env-file .env down
```

This preserves the database volumes. Do not use volume-deleting options unless you intend to erase the dedicated laboratory data.

<details>
<summary>Linux / macOS (POSIX shell equivalents)</summary>

From the project directory:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
[ -f .env ] || cp .env.example .env
# Edit .env locally as described above before starting Docker.
.venv/bin/python -m pytest tests -q
docker compose --env-file .env config --quiet
docker compose --env-file .env up -d --wait --wait-timeout 120
docker compose --env-file .env ps
.venv/bin/python -c "from dotenv import load_dotenv; load_dotenv('.env', override=True); from dbinjection.seed_data import main; raise SystemExit(main(['--check-target']))"
.venv/bin/python -c "from dotenv import load_dotenv; load_dotenv('.env', override=True); from dbinjection.seed_data import main; raise SystemExit(main(['--wait-only','--wait-timeout','60']))"
```

For each scale, use the seed/benchmark commands from the Windows workflow with `.venv/bin/python` in place of `.\.venv\Scripts\python.exe`. Use the same arguments and verify each step before proceeding.

```bash
.venv/bin/python scripts/generate_security_charts.py
.venv/bin/python scripts/generate_performance_charts.py
.venv/bin/python scripts/generate_scalability_charts.py
docker compose --env-file .env down
```

The repository also provides [Makefile](SEG2102%20database%20management/Makefile) and [setup.sh](SEG2102%20database%20management/scripts/setup.sh) for POSIX workflows; use `make help` to list targets. The recorded experiment used Windows PowerShell, not POSIX.

</details>

## 6. Verification and screenshots

### Database deployment and connectivity

Both local database containers reached healthy status.

![Healthy PostgreSQL and MongoDB containers](SEG2102%20database%20management/docs/screenshots/01-database-containers.png)

The Python readiness check confirmed connectivity to both dedicated laboratory databases.

![Successful database readiness checks](SEG2102%20database%20management/docs/screenshots/02-database-connectivity.png)

### Schema, access control and offline tests

![Synthetic schema and access control checks](SEG2102%20database%20management/docs/screenshots/04-schema-access-control.png)

![Offline regression test results](SEG2102%20database%20management/docs/screenshots/05-offline-tests.png)

### Experiment evidence index

All 27 terminal screenshots are available in [docs/screenshots/](SEG2102%20database%20management/docs/screenshots/).

| Stage | Evidence |
|---|---|
| Environment setup | [Containers](SEG2102%20database%20management/docs/screenshots/01-database-containers.png), [connectivity](SEG2102%20database%20management/docs/screenshots/02-database-connectivity.png), [initial seeding](SEG2102%20database%20management/docs/screenshots/03-dataset-seeding.png), [schema and access control](SEG2102%20database%20management/docs/screenshots/04-schema-access-control.png), [offline tests](SEG2102%20database%20management/docs/screenshots/05-offline-tests.png) |
| Smoke test | [Security](SEG2102%20database%20management/docs/screenshots/06-security-smoke-test.png), [PostgreSQL performance](SEG2102%20database%20management/docs/screenshots/07-postgresql-performance-smoke.png), [MongoDB performance](SEG2102%20database%20management/docs/screenshots/08-mongodb-performance-smoke.png), [validation](SEG2102%20database%20management/docs/screenshots/09-performance-smoke-validation.png) |
| 1k experiment | [Seeding](SEG2102%20database%20management/docs/screenshots/10-dataset-seeding-1k.png), [security](SEG2102%20database%20management/docs/screenshots/11-security-results-1k.png), [PostgreSQL performance](SEG2102%20database%20management/docs/screenshots/12-postgresql-performance-1k.png), [MongoDB performance](SEG2102%20database%20management/docs/screenshots/13-mongodb-performance-1k.png), [validation](SEG2102%20database%20management/docs/screenshots/14-performance-validation-1k.png) |
| 10k experiment | [Seeding](SEG2102%20database%20management/docs/screenshots/15-dataset-seeding-10k.png), [security](SEG2102%20database%20management/docs/screenshots/16-security-results-10k.png), [PostgreSQL performance](SEG2102%20database%20management/docs/screenshots/17-postgresql-performance-10k.png), [MongoDB performance](SEG2102%20database%20management/docs/screenshots/18-mongodb-performance-10k.png), [validation](SEG2102%20database%20management/docs/screenshots/19-performance-validation-10k.png) |
| 100k experiment | [Seeding](SEG2102%20database%20management/docs/screenshots/20-dataset-seeding-100k.png), [security](SEG2102%20database%20management/docs/screenshots/21-security-results-100k.png), [PostgreSQL performance](SEG2102%20database%20management/docs/screenshots/22-postgresql-performance-100k.png), [MongoDB performance](SEG2102%20database%20management/docs/screenshots/23-mongodb-performance-100k.png), [validation](SEG2102%20database%20management/docs/screenshots/24-performance-validation-100k.png) |
| Chart and table generation | [Security](SEG2102%20database%20management/docs/screenshots/25-security-analysis-generation.png), [performance](SEG2102%20database%20management/docs/screenshots/26-performance-analysis-generation.png), [scalability](SEG2102%20database%20management/docs/screenshots/27-scalability-analysis-generation.png) |

## 7. Security benchmark results

### Final outcome counts

| Recorded outcome | Executions |
|---|---:|
| Verified blocked attacks | 171 |
| Successful bypasses | 66 |
| Attack errors | 15 |
| Inconclusive attacks | 0 |
| Correct benign outcomes | 168 |
| False positives | 0 |
| **Total** | **420** |

### Security comparison (pooled 1k, 10k and 100k)

| Database | Config | Attack attempts | Benign attempts | ABR | BPR | Error rate | Inconclusive rate | FPR |
|---|:---:|---:|---:|---:|---:|---:|---:|---:|
| PostgreSQL | A | 33 | 21 | 0.00% | 81.82% | 18.18% | 0.00% | 0.00% |
| PostgreSQL | B | 33 | 21 | 100.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| PostgreSQL | C | 33 | 21 | 72.73% | 18.18% | 9.09% | 0.00% | 0.00% |
| PostgreSQL | D | 33 | 21 | 100.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| MongoDB | A | 30 | 21 | 0.00% | 80.00% | 20.00% | 0.00% | 0.00% |
| MongoDB | B | 30 | 21 | 100.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| MongoDB | C | 30 | 21 | 70.00% | 30.00% | 0.00% | 0.00% | 0.00% |
| MongoDB | D | 30 | 21 | 100.00% | 0.00% | 0.00% | 0.00% | 0.00% |

Percentages pool recorded executions over the three dataset scales. These are repeated test cases, not independent attack types. A 100% observed blocking rate refers to this specific test suite only.

### Attack blocking rate

![Attack blocking rate by database and security configuration](SEG2102%20database%20management/results/final/figures/attack_blocking_rate.png)

### Attack outcome distribution

![Attack outcome distribution across three dataset scales](SEG2102%20database%20management/results/final/figures/attack_outcome_distribution.png)

Additional charts: [bypass rate](SEG2102%20database%20management/results/final/figures/bypass_rate.png) · [error and inconclusive rates](SEG2102%20database%20management/results/final/figures/error_inconclusive_rates.png) · [false positive rate](SEG2102%20database%20management/results/final/figures/false_positive_rate.png).

Full tables: [Security summary (Markdown)](SEG2102%20database%20management/results/final/tables/security_summary.md) · [Security summary (CSV)](SEG2102%20database%20management/results/final/tables/security_summary.csv) · [Security summary by scale (CSV)](SEG2102%20database%20management/results/final/tables/security_summary_by_scale.csv).

## 8. Performance benchmark results

| Verification | Recorded value |
|---|---:|
| Experimental combinations | 96 |
| Measured requests | 96,000 |
| Successful measured requests | 96,000 |
| Failed measured requests | 0 |
| Request success rate | 100% |

### Mean latency at 100k users

![Mean latency by operation and configuration at 100k users](SEG2102%20database%20management/results/final/figures/mean_latency_100k.png)

### P95 latency at 100k users

![P95 latency by operation and configuration at 100k users](SEG2102%20database%20management/results/final/figures/p95_latency_100k.png)

### Figures by dataset size

| Metric | 1k | 10k | 100k |
|---|---|---|---|
| Mean latency | [Chart](SEG2102%20database%20management/results/final/figures/mean_latency_1k.png) | [Chart](SEG2102%20database%20management/results/final/figures/mean_latency_10k.png) | [Chart](SEG2102%20database%20management/results/final/figures/mean_latency_100k.png) |
| Median latency | [Chart](SEG2102%20database%20management/results/final/figures/median_latency_1k.png) | [Chart](SEG2102%20database%20management/results/final/figures/median_latency_10k.png) | [Chart](SEG2102%20database%20management/results/final/figures/median_latency_100k.png) |
| P95 latency | [Chart](SEG2102%20database%20management/results/final/figures/p95_latency_1k.png) | [Chart](SEG2102%20database%20management/results/final/figures/p95_latency_10k.png) | [Chart](SEG2102%20database%20management/results/final/figures/p95_latency_100k.png) |
| Estimated QPS | [Chart](SEG2102%20database%20management/results/final/figures/estimated_qps_1k.png) | [Chart](SEG2102%20database%20management/results/final/figures/estimated_qps_10k.png) | [Chart](SEG2102%20database%20management/results/final/figures/estimated_qps_100k.png) |

Full performance comparison: [Markdown table](SEG2102%20database%20management/results/final/tables/performance_comparison.md) · [CSV table (96 rows)](SEG2102%20database%20management/results/final/tables/performance_comparison.csv).

## 9. Scalability benchmark results

### Mean latency across dataset sizes

![Mean latency across 1k, 10k and 100k user datasets](SEG2102%20database%20management/results/final/figures/scalability_mean_latency.png)

### Hardened search (configuration D)

![Mean search latency for configuration D](SEG2102%20database%20management/results/final/figures/scalability_hardened_search.png)

The scale label refers to the user count; the product count also grows as shown in the experimental design. Latency figures describe the recorded local workload and environment.

Additional charts: [median latency](SEG2102%20database%20management/results/final/figures/scalability_median_latency.png) · [P95 latency](SEG2102%20database%20management/results/final/figures/scalability_p95_latency.png) · [estimated QPS](SEG2102%20database%20management/results/final/figures/scalability_estimated_qps.png).

Full scalability comparison: [Markdown table](SEG2102%20database%20management/results/final/tables/scalability_summary.md) · [CSV table (32 rows)](SEG2102%20database%20management/results/final/tables/scalability_summary.csv).

## 10. Output files and reproducibility

The repository publishes the processed experiment evidence under [results/final/](SEG2102%20database%20management/results/final/):

| Output | Location |
|---|---|
| 5 security charts, 12 performance charts and 5 scalability charts | [figures/](SEG2102%20database%20management/results/final/figures/) |
| 4 CSV and 3 Markdown tables | [tables/](SEG2102%20database%20management/results/final/tables/) |
| 27 execution screenshots | [docs/screenshots/](SEG2102%20database%20management/docs/screenshots/) |

Working CSVs are generated locally under `results/` during the experiment:

- `security_results_<label>.csv`: individual security case outcomes by scale.
- `security_results_all.csv`: consolidated security records.
- `performance_results_<label>.csv`: individual measured performance records by scale.
- `performance_summary.csv`: latency and estimated QPS summaries.

The working CSVs and intermediate outputs are ignored by Git; the committed final tables and figures are the publication-ready snapshot. Smoke-test outputs are kept separate from final runs. To regenerate the figures from a fresh checkout, first reproduce the benchmark CSVs using the steps above. Newly generated figures and tables go to the working output folders, not the published snapshot. Preserve the existing final artifacts unless intentionally publishing a newly verified experiment.

The results are descriptive measurements of a synthetic workload in a local environment, with a finite set of security test cases. They are not a guarantee of universal attack prevention or a general database performance ranking.

For academic discussion and conclusions, refer to the accompanying group assessment report.

