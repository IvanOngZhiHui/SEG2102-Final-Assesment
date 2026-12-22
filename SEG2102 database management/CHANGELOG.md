# Changelog

## Phase 1 — Repository Organization

- Organized flat scripts into the `dbinjection/` Python package (`config.py`, `handlers.py`, `payloads.py`, `seed_data.py`, `run_benchmark.py`).
- Centralized PostgreSQL/MongoDB connection settings and paths in `dbinjection/config.py` with `.env.example`.
- Extracted payload definitions into `dbinjection/payloads.py` without modifying payload contents or verification logic.
- Moved offline checks to `tests/test_offline_mongo.py` and `tests/test_offline_sql_strings.py`, and moved `setup.sh` to `scripts/setup.sh`.
- Added repository scaffolding (`pyproject.toml`, `requirements.txt`, `Makefile`, `README.md`, `AGENTS.md`, `HANDOVER.md`, `.gitignore`).

---

# What changed from the original Gemini-generated files

## The bug fix

`handlers.py` (original) caught any database exception inside
`pg_login_vulnerable` and returned `False` — identical to a query that ran
fine and legitimately found no match. `run_benchmark.py`'s `run_security()`
then counted both as "blocked." A payload that merely crashes the query
(e.g. `' UNION SELECT 1 --` against a 3-column SELECT, a genuine column-count
mismatch) was never actually *prevented by design* — it just happened not to
work — so counting it as "blocked" overstated the vulnerable configuration's
apparent security.

**Fix**: every handler now returns `{"status": ..., "data": ...}` with three
distinct outcomes instead of a bool — `"ok"` / `"auth_failed"` / `"blocked"`
/ `"not_found"` / `"error"` — and `run_benchmark.py`'s summary reports Attack
Block Rate, Bypass Rate, and Error Rate as three separate numbers (see the
`sql_login_union_mismatched_cols` payload, kept specifically to demonstrate
this).

## Structural additions (to match the methodology)

| Added | Why |
|---|---|
| Configs **C** (naive filter) and **D** (hardened + access control) | the methodology commits to four configurations, not two |
| Operations **search**, **lookup-by-id**, **profile-update** | the methodology commits to four operations, not just login |
| `email` column (Postgres) / field (Mongo) | needed for the profile-update operation |
| `uid` field (Mongo) | a stable integer id so Mongo's "lookup" operation parallels Postgres's `id`, instead of relying on `ObjectId` |
| `products` table/collection | needed for the search operation (and for the UNION-exfiltration SQLi payload, which targets it) |
| `app_full` / `app_hardened` Postgres roles with column-level `GRANT`s | config D's access-control claim — `app_hardened` can `UPDATE (email)` but not `role`, enforced by Postgres itself |
| `users_safe` Mongo view (password projected out) | config D's read-side equivalent, since MongoDB Community has no built-in column-level ACL |
| Two mutation-verifying payloads (`sql_profile_stacked_privesc`, `nosql_profile_mass_assignment_role`) | these check the database **directly** after the request (not just the HTTP-less return value), then reset state, so a stacked-query/mass-assignment attack that silently succeeds doesn't go unnoticed |
| `--label` on `run_benchmark.py`, scale-tagged + append-mode CSVs | the original `security_results.csv`/`performance_results.csv` were overwritten every run, losing the 1k results the moment you reseeded to 10k |

## Two findings this setup is specifically built to surface

1. **Config C (signature/blocklist filtering) is not equivalent to
   parameterization/type-checking.** It catches the textbook payloads
   (`UNION`, numeric `OR 1=1`, `$ne`, `$where`) but is expected to miss:
   `sql_lookup_boolean_string_evades_filter` (`OR 'a'='a'`, no digits),
   `nosql_login_exists_evades_filter` / `nosql_lookup_exists_evades_filter`
   (`$exists` isn't in the operator blocklist), and
   `nosql_profile_mass_assignment_role` (`role` isn't a `$`-prefixed
   operator at all — a blocklist built around operator syntax has nothing
   to catch here).
2. **Type-checking/allow-listing (B/D) stops all of the above uniformly**,
   because it rejects the *mechanism* (wrong type, disallowed field) rather
   than pattern-matching known *syntax*. This is the empirical version of
   the "detection vs. prevention" gap your literature review already
   describes for SQL injection — the lab extends it concretely to a
   NoSQL-specific failure mode (mass assignment) your SQL-only sources
   wouldn't have predicted.

## Verified without a live Postgres/MongoDB

`tests/test_offline_mongo.py` and `tests/test_offline_sql_strings.py` exercise
the handler logic above using `mongomock` and a fake cursor, respectively.
Run them with `python -m tests.test_offline_mongo` and
`python -m tests.test_offline_sql_strings`; both should print all-`PASS`.

## Deliberately left unchanged (say this in your Limitations)

- **Plaintext passwords.** Kept as-is from the original files. The
  comparison here is about query-construction technique (concatenation vs.
  parameterization vs. filtering vs. allow-listing), not credential
  storage, so this was a scope call to avoid a larger rewrite under your
  deadline.
- **No MongoDB `--auth`.** Config D's Mongo side enforces access control
  at the application layer (type/field checks) plus a projection view,
  not true database-level RBAC. This asymmetry between Postgres's mature
  column-level grants and MongoDB Community's weaker out-of-the-box
  access control is itself a legitimate, citable comparative finding.