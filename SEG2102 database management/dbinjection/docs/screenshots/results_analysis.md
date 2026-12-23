# Experimental results and discussion

## Scope and validation

This study compares PostgreSQL and MongoDB using four implementations (A: vulnerable baseline; B: secure queries and input validation; C: naïve blocklist; D: hardened defense-in-depth implementation) across three synthetic dataset sizes. The datasets contain 1,000, 10,000, and 100,000 users and 100, 500, and 5,000 products, respectively. All results are from the dedicated local laboratory; smoke-test records are excluded.

The final security data contain 420 test executions: 252 attack attempts and 168 benign controls. The 35 distinct test cases are repeated across four configurations and three dataset sizes, not 420 distinct cases. All 96,000 measured benign performance requests succeeded, covering 96 database/configuration/operation/size combinations with 1,000 measured requests each. Ten warm-up requests were configured per combination and excluded from measured request counts. All 48 recorded mutation-state verification and restoration pairs were successful.

## Security effectiveness

| Database | Configuration | Attack attempts | Blocked | Bypassed | Errors | Inconclusive | ABR | BPR | Error rate | FPR |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PostgreSQL | A | 33 | 0 | 27 | 6 | 0 | 0% | 81.82% | 18.18% | 0% |
| PostgreSQL | B | 33 | 33 | 0 | 0 | 0 | 100% | 0% | 0% | 0% |
| PostgreSQL | C | 33 | 24 | 6 | 3 | 0 | 72.73% | 18.18% | 9.09% | 0% |
| PostgreSQL | D | 33 | 33 | 0 | 0 | 0 | 100% | 0% | 0% | 0% |
| MongoDB | A | 30 | 0 | 24 | 6 | 0 | 0% | 80% | 20% | 0% |
| MongoDB | B | 30 | 30 | 0 | 0 | 0 | 100% | 0% | 0% | 0% |
| MongoDB | C | 30 | 21 | 9 | 0 | 0 | 70% | 30% | 0% | 0% |
| MongoDB | D | 30 | 30 | 0 | 0 | 0 | 100% | 0% | 0% | 0% |

Each database/configuration combination also has 21 benign controls. All 168 benign controls behaved as expected. Across all configurations, 171 attack attempts were blocked, 66 bypassed, and 15 resulted in errors. No attack or benign control was inconclusive. Attack blocking rate (ABR), bypass rate (BPR), error rate, and inconclusive rate use the attack count as the denominator. False positive rate (FPR) uses the benign control count. Errors are not treated as verified prevention.

![Attack blocking rate](../results/figures/attack_blocking_rate.png)

![Attack outcome distribution](../results/figures/attack_outcome_distribution.png)

Security outcomes were identical at all three dataset sizes. B and D blocked all recorded attack attempts without false positives in the tested suite. C demonstrated partial effectiveness: 72.73% ABR for PostgreSQL and 70% for MongoDB. A showed no verified prevention; not all attempts bypassed it because some returned errors.

B and D achieved the same observed prevention rate. D adds restrictions intended to limit exposure and unauthorized actions, but this suite does not establish an incremental security benefit beyond B. The MongoDB projection view is an application-level restriction in this laboratory, not a demonstration of full database-enforced role-based access control.

## Performance comparison

Latency and estimated QPS are calculated from successful measured requests. P95 describes the 95th-percentile response time. Estimated QPS is 1,000 divided by mean latency in milliseconds; it is not measured concurrent throughput.

For each operation there are 12 matched PostgreSQL/MongoDB comparisons (four configurations at three dataset sizes).

| Operation | PostgreSQL lower mean latency | MongoDB lower mean latency |
|---|---:|---:|
| Login | 9/12 | 3/12 |
| Search | 12/12 | 0/12 |
| Lookup | 10/12 | 2/12 |
| Profile update | 0/12 | 12/12 |

PostgreSQL had lower mean latency in 31 of 48 matched comparisons, while MongoDB had lower mean latency in 17. The counts are descriptive, not tests of statistical significance. The results demonstrate workload-specific differences rather than a universal ranking.

![Mean latency at 100k](../results/figures/mean_latency_100k.png)

![P95 latency at 100k](../results/figures/p95_latency_100k.png)

At 100,000 users, the secure configuration B and hardened configuration D show different performance patterns depending on the operation. For hardened search, PostgreSQL's mean latency was 5.542 ms (P95 12.687 ms), while MongoDB's was 13.145 ms (P95 30.626 ms). For hardened profile update, MongoDB's mean latency was 1.908 ms compared with PostgreSQL's 2.473 ms. Observed changes from the vulnerable baseline do not isolate the causal cost of security because runtime variation and implementation differences may contribute.

## Scalability

Search mean latency increased between the 1k and 100k datasets in all eight database/configuration combinations, by approximately 2.55 to 5.87 times. Other operations had more varied trends.

| Hardened search (D) | 1k mean (ms) | 10k mean (ms) | 100k mean (ms) | 100k/1k ratio | 100k P95 (ms) | 100k estimated QPS |
|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | 1.358 | 1.420 | 5.542 | 4.08x | 12.687 | 180.4 |
| MongoDB | 2.389 | 2.538 | 13.145 | 5.50x | 30.626 | 76.1 |

![Scalability across all operations](../results/figures/scalability_mean_latency.png)

![Hardened search scalability](../results/figures/scalability_hardened_search.png)

The observed increase in hardened MongoDB search latency was greater than that in hardened PostgreSQL search. Both user and product populations change across the three datasets, so this finding reflects the combined dataset scaling and the tested implementation. It does not establish that increasing user count alone caused the search latency increase.

## Limitations

- The study uses a fixed, finite collection of injection and benign test cases with synthetic records.
- Three dataset sizes repeat the same security test cases; the executions are not independent attack types.
- PostgreSQL and MongoDB implementations differ in query mechanisms, access restrictions, and workload behavior.
- Measured performance is specific to the local hardware, container environment, direct Python workload, query implementation, and recorded runs. Independent repetitions, confidence intervals, and concurrent load testing were not established by this experiment.
- Estimated QPS is derived from mean latency, not directly measured throughput.
- The hardened configuration is defense-in-depth for the laboratory, not proof of complete production security.

## Conclusion

Within this controlled study, secure query construction and validation (B) and the hardened configuration (D) achieved full observed prevention with no recorded false positives, whereas a naïve blocklist did not. Performance varied by database, operation, configuration, and dataset size. Search was especially sensitive to dataset growth, while profile updates favored MongoDB in the matched mean-latency comparisons. The findings support choosing robust input handling and appropriate access restrictions while testing performance against the application's actual workload.

## Reproducible evidence

- [Security results table](../results/tables/security_summary.md)
- [Security results by scale](../results/tables/security_summary_by_scale.csv)
- [Performance comparison](../results/tables/performance_comparison.md)
- [Scalability comparison](../results/tables/scalability_summary.md)
- [Raw consolidated security results](../results/security_results_all.csv)
- [Performance summary](../results/performance_summary.csv)
