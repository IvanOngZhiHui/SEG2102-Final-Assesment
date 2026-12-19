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

`_offline_check_mongo.py` and `_offline_check_sql_strings.py` (prefixed
with `_` so they're obviously not part of the deliverable) exercise the
handler logic above using `mongomock` and a fake cursor, respectively.
They're optional — useful for confirming the logic on a machine without
Docker running yet — not required for your submission or your report.
Run them with `python _offline_check_mongo.py` and
`python _offline_check_sql_strings.py`; both should print all-`PASS`.

## Deliberately left unchanged (say this in your Limitations)

- **Plaintext passwords.** Kept as-is from the original files. The
  comparison here is about query-construction technique (concatenation vs.
  parameterization vs. filtering vs. allow-listing), not credential
  storage, so this was a scope call to avoid a larger rewrite under your
  deadline. If you'd rather add bcrypt hashing for configs B/D, say so and
  it can be added — it would need `seed_data.py` to compute hashes (reuse
  one hash for all synthetic users, since bcrypt is deliberately slow and
  recomputing it 100,000 times takes a long time for no benefit, as all
  synthetic users share the same password anyway).
- **No MongoDB `--auth`.** Config D's Mongo side enforces access control
  at the application layer (type/field checks) plus a projection view,
  not true database-level RBAC. This asymmetry between Postgres's mature
  column-level grants and MongoDB Community's weaker out-of-the-box
  access control is itself a legitimate, citable comparative finding —
  mention it explicitly rather than treating it as an oversight.
