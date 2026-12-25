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
- [Results and Discussion](#11-results-and-discussion)
- [Conclusion and Future Work](#12-conclusion-and-future-work)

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
│   ├── screenshots/                 # 27 experiment evidence images
│   └── report-figures/              # 3 figures from the group report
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
| 3 supplementary report figures | [docs/report-figures/](SEG2102%20database%20management/docs/report-figures/) |

Working CSVs are generated locally under `results/` during the experiment:

- `security_results_<label>.csv`: individual security case outcomes by scale.
- `security_results_all.csv`: consolidated security records.
- `performance_results_<label>.csv`: individual measured performance records by scale.
- `performance_summary.csv`: latency and estimated QPS summaries.

The working CSVs and intermediate outputs are ignored by Git; the committed final tables and figures are the publication-ready snapshot. Smoke-test outputs are kept separate from final runs. To regenerate the figures from a fresh checkout, first reproduce the benchmark CSVs using the steps above. Newly generated figures and tables go to the working output folders, not the published snapshot. Preserve the existing final artifacts unless intentionally publishing a newly verified experiment.

The results are descriptive measurements of a synthetic workload in a local environment, with a finite set of security test cases. They are not a guarantee of universal attack prevention or a general database performance ranking.

## 11. Results and Discussion

> Concise summary of the group assessment report. Its table, figure and citation numbers are retained; refer to the full academic report for the complete discussion and bibliography.

Across the three dataset sizes, the experiment recorded 420 security executions (252 attack attempts and 168 benign requests) and 96,000 successful measured performance requests.

### Security Results

Security outcomes were consistent at 1k, 10k and 100k users. Configurations B and D blocked all 21 distinct tested attacks across both databases. Configuration C still permitted 18.18% of PostgreSQL attacks and 30% of MongoDB attacks. Errors are reported separately rather than counted as prevention. No false positives were observed in the seven benign cases per database and configuration.

**Table III: Security Outcomes Pooled over Three Dataset Sizes**

| Database | Config | Attempts | Blocked | Bypassed | Error | ABR |
|---|---|---|---|---|---|---|
| PostgreSQL | A | 33 | 0 | 27 | 6 | 0% |
| PostgreSQL | B | 33 | 33 | 0 | 0 | 100% |
| PostgreSQL | C | 33 | 24 | 6 | 3 | 72.73% |
| PostgreSQL | D | 33 | 33 | 0 | 0 | 100% |
| MongoDB | A | 30 | 0 | 24 | 6 | 0% |
| MongoDB | B | 30 | 30 | 0 | 0 | 100% |
| MongoDB | C | 30 | 21 | 9 | 0 | 70% |
| MongoDB | D | 30 | 30 | 0 | 0 | 100% |

![Attack outcomes by database and configuration](SEG2102%20database%20management/docs/report-figures/report-figure-02-attack-outcomes.png)

*Fig. 2. Attack outcomes by database and configuration.*

Table IV identifies the cases that the blocklist missed or that produced errors in the vulnerable and filtering configurations.

**Table IV: Outcome of Each Attack Payload under A and C (B and D Blocked All)**

| Attack payload | A | C |
|---|---|---|
| SQL login: comment truncation (2 variants) | Bypass | Blocked |
| SQL login: numeric OR with comment | Bypass | Blocked |
| SQL login: ' OR '1'='1 | Bypass | Bypass |
| SQL login: OR 'a'='a | Bypass | Bypass |
| SQL login: UNION, wrong column count | Error | Blocked |
| SQL search: UNION password extraction | Bypass | Blocked |
| SQL lookup: 0 OR 1=1 | Bypass | Blocked |
| SQL lookup: 0 OR 'a'='a (unclosed quote) | Error | Error |
| SQL lookup: time-based blind | Bypass | Blocked |
| SQL profile: stacked role change | Bypass | Blocked |
| NoSQL login: \$ne, \$gt, \$regex (4 variants) | Bypass | Blocked |
| NoSQL login: \$ne nested in \$in | Error | Blocked |
| NoSQL login: \$exists | Bypass | Bypass |
| NoSQL search: \$where with sleep | Error | Blocked |
| NoSQL lookup: \$gt | Bypass | Blocked |
| NoSQL lookup: \$exists | Bypass | Bypass |
| NoSQL profile: role mass assignment | Bypass | Bypass |

### Performance Results

PostgreSQL recorded lower median latency for login, search and lookup in all 36 comparisons; MongoDB recorded lower median latency for profile updates in all 12 comparisons. PostgreSQL's update-log persistence is one possible explanation, but it was not tested independently. Median latency is less sensitive to unusually slow requests; estimated QPS is derived from mean latency and is not measured concurrent throughput.

**Table V: Median Latency (ms) at 100,000 Users (PG = PostgreSQL, MG = MongoDB)**

| Operation | DB | A | B | C | D | P95 (B) | QPS (B) |
|---|---|---|---|---|---|---|---|
| Login | PG | 0.77 | 0.81 | 0.83 | 0.75 | 1.93 | 950 |
| Login | MG | 1.33 | 1.67 | 1.34 | 1.46 | 5.00 | 415 |
| Search | PG | 4.76 | 5.37 | 4.44 | 4.20 | 16.58 | 139 |
| Search | MG | 7.15 | 6.88 | 6.91 | 8.53 | 13.11 | 126 |
| Lookup | PG | 0.73 | 0.83 | 0.96 | 1.05 | 1.57 | 1022 |
| Lookup | MG | 1.83 | 1.72 | 1.46 | 1.77 | 2.50 | 548 |
| Profile update | PG | 2.19 | 2.29 | 2.29 | 2.28 | 3.72 | 383 |
| Profile update | MG | 1.55 | 1.60 | 1.57 | 1.62 | 3.45 | 462 |

![Change in median latency against Configuration A](SEG2102%20database%20management/docs/report-figures/report-figure-03-median-latency-change.png)

*Fig. 3. Change in median latency against Configuration A. The shaded band is the variation measured between identical code paths.*

For MongoDB login, search and profile updates, configurations B and D use the same query paths. Their measured differences ranged from −19.2% to +24.0%; 59 of the 72 protected-versus-A comparisons fell within this empirical variation band. This suggests that no consistent slowdown was established, not that security has zero overhead. PostgreSQL lookup was consistently slower under B–D than A, by up to 42.3%, but the absolute increase was at most 0.31 ms.

### Scalability Results

![Median latency of Configuration B as the dataset grows](SEG2102%20database%20management/docs/report-figures/report-figure-04-scalability-config-b.png)

*Fig. 4. Median latency of Configuration B as the dataset grows.*

Median search latency increased approximately 3.2–5.5 times between the smallest and largest datasets, while the other operations remained comparatively stable. Indexed single-user operations scale differently from substring product searches, which may examine many entries. Both user and product counts grew together (from 1,000 to 100,000 users and 100 to 5,000 products), so the increase cannot be attributed to user count alone. Search latency increased across all configurations, including A.

### Comparative Analysis and Discussion

- **Secure query construction:** PostgreSQL parameter binding and MongoDB input-type validation and allowed-field lists separate user input from query structure. B blocked every tested attack without relying on known attack signatures.
- **Blocklist limitations:** C missed quoted SQL tautologies, the MongoDB `$exists` operator and role mass assignment. The malformed PostgreSQL case that passed the filter but returned an error also suggests that the measured bypass rate may understate weaknesses.
- **Defense in depth:** Both role-change attacks succeeded under A; only the MongoDB variant succeeded under C. Neither succeeded under B or D. D adds PostgreSQL column-level privilege restrictions, while MongoDB's password-excluding view is not enforced by a restricted database role. Equal observed block rates do not make these additional controls unnecessary.

The comparison with previous approaches is qualitative: studies use different datasets and metrics, so their reported percentages are not directly comparable.

**Table VI: Proposed Approach Compared with Existing Solutions**

| Approach | Strength | Weakness |
|---|---|---|
| Proposed: secure construction with least privilege (B, D) | Blocked all 21 distinct payloads on two database models. Needs no training data. Overhead within measurement variation. | Must be applied to every query. Does not detect or log attacks. Validation rules are written per operation. |
| Signature filtering (C); validation and firewall [12] | Can be added in front of existing code without rewriting queries. | Missed quoted tautologies, \$exists and mass assignment in our tests. Needs constant updating. |
| Machine learning detection [16], [18], [19] | Learns varied patterns. [18] reports 99% accuracy. [19] also ranks attacks by priority. | [18] reports 97% recall, so some attacks are missed. Depends on training data. Evaluated on SQL injection only. |
| Encrypted queries [13] | Protects stored data as well as the query. | Adds key management. Not shown to suit NoSQL queries. |
| Dynamic testing [14] | Finds vulnerable parameters using many generated attack variants. | Finds flaws but does not block attacks at run time. |

The findings support parameterized queries, input validation and database-specific controls recommended in the literature [2], [4], [5], [24]. Fixed rules can miss changed patterns [11], [25]. Detection and dynamic testing complement secure queries, but cannot replace them. The lack of a consistent slowdown here is not directly comparable to the overhead of more complex hybrid or machine-learning systems [8].

## 12. Conclusion and Future Work

### Summary of Key Findings and Objectives

The study met its three objectives: demonstrate injection effects on intentionally vulnerable systems, implement four operations across four configurations in both databases, and compare security and performance at three dataset sizes. Secure query construction (B) and defense in depth (D) achieved 100% observed blocking with no false positives in the test suite; filtering (C) was less effective. No consistent security-related slowdown was established, although search became slower as the datasets grew.

### Contributions and Implications for Practice

The study provides a reproducible SQL–NoSQL comparison using the same operations and measures, differentiating verified prevention from errors. Use parameterized queries and restricted roles in PostgreSQL, and structured queries, type validation and allowed fields in MongoDB. Treat blocklists and detection tools as supplementary controls and improve search efficiency rather than removing security checks.

### Limitations

- The fixed attack corpus and synthetic benign inputs limit generalization. A real benign query such as “Student Union” may trigger C's blocklist despite the observed 0% false-positive rate.
- Performance was measured once on one laptop, with a fixed A–D order and no concurrent clients. Timing variation and order effects limit conclusions about precise security overhead.
- MongoDB's safe view did not implement database-enforced role restrictions comparable to PostgreSQL. Plaintext synthetic passwords were used only for the local laboratory and are unsuitable for production.

### Recommendations for Future Research

Expand automated attack and realistic benign-input coverage [14]; repeat runs in randomized order and test concurrent workloads. Evaluate MongoDB database roles, search-specific indexes and complementary attack detection or prioritization tools [19].

**Conclusion:** Treat user input as data, not executable query structure. In this laboratory, secure construction was more effective than blocklist filtering and did not establish a consistent performance penalty. These findings apply to the tested workloads and attack cases, not to every possible deployment.
