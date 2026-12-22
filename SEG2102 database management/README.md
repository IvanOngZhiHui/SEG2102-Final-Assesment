# db-injection-study

SEG2102 Database Management Systems — **A Comparative Study of SQL and NoSQL Injection Attacks and Prevention Techniques**.

Evaluates four security configurations (**A**: vulnerable, **B**: parameterized/allow-listed, **C**: naive blocklist filter, **D**: hardened + least-privilege access control) across four application operations (`login`, `search`, `lookup`, `profile`) on **PostgreSQL 16** and **MongoDB 7.0** at 1k, 10k, and 100k user scales.

## Repository Structure

```text
db-injection-study/
├── dbinjection/          # Core package (config, handlers, payloads, seeder, benchmark)
├── docs/screenshots/     # Report figures and evidence screenshots
├── report-notes/         # Draft notes for report alignment (report docx kept intact)
├── results/              # Generated CSV outputs (gitignored except .gitkeep)
├── scripts/              # End-to-end orchestration scripts
├── tests/                # Offline handler verification tests
├── docker-compose.yaml   # PostgreSQL 16 + MongoDB 7.0 lab services
├── .env.example          # Environment variable template
├── Makefile              # Common dev/test/benchmark commands
├── pyproject.toml        # Package metadata and dependencies
└── requirements.txt      # Pip dependency list