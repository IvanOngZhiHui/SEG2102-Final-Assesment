# HANDOVER — dbinjection Local Laboratory

**Project:** A Comparative Study of SQL and NoSQL Injection Attacks and Prevention Techniques  
**Course:** SEG2102 — Database Management  
**Current milestone:** Phase 7B documentation prepared; implementation, live experiments, evidence organization and README preview verified  
**Next milestone:** Phase 7C — Final verification and GitHub submission (pending)  
**Date updated:** 2026-12-24

> Local teaching laboratory only. Use synthetic data and dedicate both databases to `dbinjection_lab`. Keep ports bound to loopback and credentials outside Git. Do not deploy the intentionally vulnerable baseline or run the experiments against real systems.

## Project status

| Phase | Scope | Status | Evidence / note |
|---|---|---|---|
| 1 | Initial repository and laboratory implementation | Complete | Modular Python laboratory |
| 2 | Offline corrections, configuration, tests and documentation (2A–2F.3) | Complete | Regression checks passed |
| 3 | Live database verification | Complete | Healthy containers, Python readiness, seeding and schema/role/view checks |
| 4 | Smoke test | Complete | 140 security records and 320 successful measured requests |
| 5 | Final benchmark experiments | Complete | 1k, 10k and 100k datasets; 420 security executions and 96,000 measured requests |
| 6 | Result tables, figures and scalability charts | Complete | 22 PNG figures and 7 tables |
| 7A | Evidence organization | Complete | 27 screenshots and publication-ready table/figure layout |
| 7B.1 | Project README and GitHub-root README | Complete | Both sets of paths verified; root Markdown preview confirmed |
| 7B.2 | Handover and changelog | Prepared | Replace the two existing documentation files and review |
| 7C | Final repository verification and submission | Pending | Verify tracked files, local-secret exclusions, commit and remote GitHub display |
| 8 | Original roadmap scope not fully recorded in supplied history | Outside this coding handover | Academic results discussion and conclusion are assigned to another group member; share verified evidence with them |

Phases 3–6 were performed by the project owner in the Windows PowerShell environment. The counts below are recorded evidence, not results from a new run in this documentation pass.

## Verified environment and experiment design

| Item | Recorded value |
|---|---|
| OS | Windows 11 Pro, 64-bit |
| CPU | Intel Core i3-1115G4 @ 3.00 GHz, 2 physical cores |
| RAM | Approximately 7.8 GB |
| Python | 3.14.5 |
| Docker Engine / Compose | 29.10.2 / 5.8.1 |
| PostgreSQL | postgres:16 image; psql client 16.16 |
| MongoDB | mongo:7.0 image; mongod 7.0.50 |
| Local lab database | dbinjection_lab (both engines) |
| Seed | 42 |
| Configurations | A vulnerable, B secure query handling, C blocklist filtering, D hardened |
| Workload | login, search, lookup, profile |
| Measured requests per performance combination | 1,000 |
| Configured warm-up requests per combination | 10 (not counted in measured requests) |

| Dataset | Users | Products | Security cases | Measured requests |
|---|---:|---:|---:|---:|
| Smoke (separate) | 100 | 100 | 140 | 320 |
| 1k | 1,000 | 100 | 140 | 32,000 |
| 10k | 10,000 | 500 | 140 | 32,000 |
| 100k | 100,000 | 5,000 | 140 | 32,000 |
| **Final total (excludes smoke)** | — | — | **420** | **96,000** |

## Verification record

| Check | Result |
|---|---|
| Docker Compose config | Valid |
| PostgreSQL and MongoDB health checks | Both healthy, ports bound to 127.0.0.1 |
| Python readiness check | Both dedicated databases ready |
| Smoke schema and data | 100 users and 100 products in each database |
| MongoDB users_safe | View contained 100 smoke records; zero password fields exposed |
| PostgreSQL restricted role | Reported email update allowed; role and password update privileges denied |
| Offline regression test run | 67 tests passed and 262 subtests passed |
| Final security records | 420 = 252 attack executions + 168 benign executions |
| Final security outcomes | 171 blocked, 66 bypassed, 15 error, 0 inconclusive, 168 correct benign |
| Final performance | 96 combinations; 96,000 successful measured requests, 0 failed |
| Generated figures / tables | 22 PNG / 7 table files (4 CSV and 3 Markdown) |
| Screenshots | 27 files, correctly moved to docs/screenshots |
| README preview | Root README: all 10 embedded image paths present; owner confirmed images render |

The security rates pool repeated case executions over all three scales. Errors and inconclusive outcomes are not counted as verified prevention. Estimated QPS is 1,000 divided by mean latency in milliseconds, not measured concurrent throughput. The MongoDB projection view is not equivalent to PostgreSQL database-enforced least privilege. The checks listed here do not establish that every possible role permission or runtime timeout was independently tested.

## Repository and output locations

The actual Git repository root is one directory above the database-management project:

```text
SEG2102 Final Assesment/
├── README.md                        # GitHub landing page
└── SEG2102 database management/
    ├── README.md                    # Project documentation and reproduction commands
    ├── AGENTS.md
    ├── HANDOVER.md
    ├── CHANGELOG.md
    ├── .env.example
    ├── .gitignore
    ├── docker-compose.yaml
    ├── dbinjection/
    ├── tests/
    ├── scripts/
    ├── report-notes/
    ├── docs/
    │   └── screenshots/             # 27 PNG evidence files
    └── results/
        ├── final/
        │   ├── figures/             # 22 published charts
        │   └── tables/              # 7 published table files
        └── smoke/                   # Local-only smoke evidence
```

The nested project README uses paths relative to the project folder. The GitHub-root README uses the encoded project-directory prefix in asset/file links. When updating the project README, regenerate or synchronize the root copy so that their evidence and instructions do not diverge.

### Final processed outputs

- [Security summary](results/final/tables/security_summary.md), [security CSV](results/final/tables/security_summary.csv), [by-scale security CSV](results/final/tables/security_summary_by_scale.csv)
- [Performance comparison](results/final/tables/performance_comparison.md), [performance CSV](results/final/tables/performance_comparison.csv)
- [Scalability comparison](results/final/tables/scalability_summary.md), [scalability CSV](results/final/tables/scalability_summary.csv)
- [All final charts](results/final/figures/)
- [All execution screenshots](docs/screenshots/)

The working files `results/security_results_<label>.csv`, `results/security_results_all.csv`, `results/performance_results_<label>.csv` and `results/performance_summary.csv` are retained locally. The working `results/figures/` and `results/tables/` directories are also retained for regeneration. Only audited final processed figures and tables are intended for publication under `results/final/`. Keep smoke outputs separate.

## Reproduction and maintenance

Use the [project README](README.md) for the complete PowerShell workflow and POSIX equivalents, including the correct seeding flags, environment loading and CLI arguments. Installation, offline tests, database startup, seeding, benchmarks, chart generation and shutdown are separate steps.

- Offline test command: `python -m pytest tests -q` in the installed virtual environment.
- Live benchmarks require Docker and the configured local database instances. Offline testing and processing existing CSVs do not.
- Chart generators are in `scripts/generate_security_charts.py`, `scripts/generate_performance_charts.py` and `scripts/generate_scalability_charts.py`. They read the working benchmark data and write working figures/tables, not the final publication snapshot.
- Preserve the completed run data before any reseeding or repeated benchmark label. Reseeding rebuilds the lab data; a repeated scale label may replace corresponding working CSVs.
- Use `docker compose --env-file .env down` when finished with the laboratory to stop containers while preserving volumes. Do not delete volumes merely for documentation or submission.

No new live runs are necessary for Phase 7C.

## Historical Phase 2 record

The following Phase 2 sub-phase records and reconciled facts are preserved from the previous handover. Any reference to Phase 3 being pending describes the status **at that earlier milestone**, not the current project.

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

## Phase 7C — Final verification and submission checklist (pending)

Run the verification commands from the database-management project directory.

- [ ] Rerun offline tests on the submission checkout: `.\.venv\Scripts\python.exe -m pytest tests -q`. Record actual output; the historic baseline is 67 passed and 262 subtests passed.
- [ ] Verify Git tracks exactly 27 PNG screenshots: `@(git ls-files -- 'docs/screenshots/*.png').Count`.
- [ ] Verify Git tracks exactly 22 final PNG figures: `@(git ls-files -- 'results/final/figures/*.png').Count`.
- [ ] Verify Git tracks exactly 7 final table files: `@(git ls-files -- 'results/final/tables/*').Count`.
- [ ] Confirm both README previews render and relative links resolve; the root image preview was already confirmed in Phase 7B.1.
- [ ] Review all evidence that will be published for credentials or unnecessary sensitive personal identifiers. Do not read, print or commit the private .env file. Confirm .env, .venv, raw runs, caches and local database data are ignored and not already tracked.
- [ ] Review the tracked/staged changes using `git status --short` and `git diff --cached --stat`. Stage only intended files after review.
- [ ] Commit the intended documentation changes, verify the correct GitHub repository and branch, and push only when ready to submit.
- [ ] Open the remote repository landing page to confirm images/tables and project instructions display correctly.
- [ ] Share published processed outputs with the group member responsible for academic results, analysis and conclusion.

### Most recent reported Git status (before Phase 7B.2 replacement)

```text
 M README.md
?? ../README.md
```

The project owner subsequently confirmed the root README preview works. Replacing HANDOVER.md and CHANGELOG.md is expected to add their modifications to Git status. This is a historical status report, not a fresh verification of the local checkout.

