#### `AGENTS.md`
```markdown
# AGENTS.md

Guidelines for contributors and AI assistants working on `db-injection-study`.

- **Preserve experimental integrity**: Do not alter handler logic (`dbinjection/handlers.py`), payload definitions (`dbinjection/payloads.py`), or seeding determinism (`SEED_RNG_SEED = 42`) unless explicitly planned in a phase.
- **No fabricated data**: Never generate synthetic/fictional benchmark CSVs or report numbers. All Section V results must come from actual runs against Dockerized PostgreSQL 16 and MongoDB 7.0.
- **Configuration**: Read all DSNs, URIs, and paths from `dbinjection/config.py`.
- **Verification**: Run `make check` and `make test` after any code change.