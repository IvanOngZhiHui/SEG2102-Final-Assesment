# Security comparison across 1k, 10k and 100k datasets

Rates pool the recorded test outcomes across all three scales; these are repeated test cases, not independent attack types.

| Database | Config | Attacks | Benign | ABR | BPR | Error rate | Inconclusive rate | FPR | Benign inconclusive |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| PostgreSQL | A | 33 | 21 | 0.00% | 81.82% | 18.18% | 0.00% | 0.00% | 0.00% |
| PostgreSQL | B | 33 | 21 | 100.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| PostgreSQL | C | 33 | 21 | 72.73% | 18.18% | 9.09% | 0.00% | 0.00% | 0.00% |
| PostgreSQL | D | 33 | 21 | 100.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| MongoDB | A | 30 | 21 | 0.00% | 80.00% | 20.00% | 0.00% | 0.00% | 0.00% |
| MongoDB | B | 30 | 21 | 100.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| MongoDB | C | 30 | 21 | 70.00% | 30.00% | 0.00% | 0.00% | 0.00% | 0.00% |
| MongoDB | D | 30 | 21 | 100.00% | 0.00% | 0.00% | 0.00% | 0.00% | 0.00% |

ABR, BPR, error rate and inconclusive rate divide their respective attack outcome counts by all attack attempts; they sum to 100% before rounding. FPR and benign inconclusive rate use benign attempts.
Errors are not counted as blocked attacks. Smoke-test rows are excluded.
