# Dataset scalability comparison

Measurements at 1,000, 10,000 and 100,000 users are compared for the same database, configuration and operation.
Products also increase from 100 to 500 to 5,000, so the study measures combined dataset scaling, not the isolated effect of user count.
Ratios greater than 1 indicate an increase; a higher latency is worse.
Estimated QPS is a reciprocal-latency estimate, not measured throughput.
Results are descriptive observations from the recorded runs.

| Database | Config | Operation | Mean 1k (ms) | Mean 10k (ms) | Mean 100k (ms) | Mean ratio (100k/1k) | P95 ratio | Est. QPS ratio |
|---|---|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | A | Login | 2.177 | 2.069 | 1.292 | 0.59x | 0.52x | 1.69x |
| PostgreSQL | A | Search | 1.461 | 1.885 | 5.900 | 4.04x | 3.63x | 0.25x |
| PostgreSQL | A | Lookup | 0.911 | 1.122 | 0.829 | 0.91x | 0.96x | 1.10x |
| PostgreSQL | A | Profile update | 3.640 | 2.971 | 2.372 | 0.65x | 0.72x | 1.53x |
| PostgreSQL | B | Login | 0.889 | 1.279 | 1.053 | 1.18x | 1.41x | 0.84x |
| PostgreSQL | B | Search | 1.225 | 1.368 | 7.189 | 5.87x | 7.50x | 0.17x |
| PostgreSQL | B | Lookup | 0.937 | 1.279 | 0.978 | 1.04x | 1.14x | 0.96x |
| PostgreSQL | B | Profile update | 3.054 | 2.960 | 2.613 | 0.86x | 0.76x | 1.17x |
| PostgreSQL | C | Login | 0.955 | 2.410 | 1.105 | 1.16x | 1.35x | 0.86x |
| PostgreSQL | C | Search | 1.202 | 1.498 | 5.547 | 4.61x | 4.92x | 0.22x |
| PostgreSQL | C | Lookup | 0.992 | 2.035 | 1.221 | 1.23x | 1.52x | 0.81x |
| PostgreSQL | C | Profile update | 2.792 | 2.483 | 2.519 | 0.90x | 0.91x | 1.11x |
| PostgreSQL | D | Login | 1.052 | 1.414 | 0.858 | 0.82x | 0.60x | 1.23x |
| PostgreSQL | D | Search | 1.358 | 1.420 | 5.542 | 4.08x | 4.62x | 0.25x |
| PostgreSQL | D | Lookup | 1.266 | 1.146 | 2.275 | 1.80x | 2.39x | 0.56x |
| PostgreSQL | D | Profile update | 3.324 | 2.834 | 2.473 | 0.74x | 0.56x | 1.34x |
| MongoDB | A | Login | 1.611 | 1.845 | 1.692 | 1.05x | 0.96x | 0.95x |
| MongoDB | A | Search | 3.374 | 2.312 | 8.590 | 2.55x | 2.83x | 0.39x |
| MongoDB | A | Lookup | 1.940 | 2.612 | 2.314 | 1.19x | 1.40x | 0.84x |
| MongoDB | A | Profile update | 2.378 | 1.774 | 1.830 | 0.77x | 0.64x | 1.30x |
| MongoDB | B | Login | 1.936 | 1.560 | 2.411 | 1.25x | 1.50x | 0.80x |
| MongoDB | B | Search | 2.001 | 4.481 | 7.950 | 3.97x | 4.27x | 0.25x |
| MongoDB | B | Lookup | 1.876 | 1.784 | 1.825 | 0.97x | 0.77x | 1.03x |
| MongoDB | B | Profile update | 1.838 | 2.147 | 2.163 | 1.18x | 1.25x | 0.85x |
| MongoDB | C | Login | 2.002 | 1.616 | 1.455 | 0.73x | 0.51x | 1.38x |
| MongoDB | C | Search | 1.866 | 2.697 | 7.817 | 4.19x | 4.54x | 0.24x |
| MongoDB | C | Lookup | 2.150 | 1.909 | 1.595 | 0.74x | 0.55x | 1.35x |
| MongoDB | C | Profile update | 1.721 | 1.674 | 1.937 | 1.13x | 1.10x | 0.89x |
| MongoDB | D | Login | 2.254 | 1.843 | 1.586 | 0.70x | 0.54x | 1.42x |
| MongoDB | D | Search | 2.389 | 2.538 | 13.145 | 5.50x | 8.14x | 0.18x |
| MongoDB | D | Lookup | 2.201 | 2.203 | 1.982 | 0.90x | 0.87x | 1.11x |
| MongoDB | D | Profile update | 1.641 | 1.716 | 1.908 | 1.16x | 1.30x | 0.86x |
