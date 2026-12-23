# Performance comparison

Measured successful requests only contribute to latency and estimated QPS.
Estimated QPS is 1,000 / mean latency in milliseconds, not measured throughput.
Mean change vs A is an observed relative difference against the same database,
operation and dataset size; it does not isolate the causal cost of a defence.

## 1k users

| Database | Config | Operation | Successful / measured | Mean (ms) | Median (ms) | P95 (ms) | Est. QPS | Mean change vs A |
|---|---|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | A | Login | 1000/1000 | 2.177 | 1.035 | 6.529 | 459.3 | +0.0% |
| PostgreSQL | B | Login | 1000/1000 | 0.889 | 0.779 | 1.369 | 1125.2 | -59.2% |
| PostgreSQL | C | Login | 1000/1000 | 0.955 | 0.777 | 1.678 | 1047.4 | -56.1% |
| PostgreSQL | D | Login | 1000/1000 | 1.052 | 0.818 | 2.206 | 950.7 | -51.7% |
| PostgreSQL | A | Search | 1000/1000 | 1.461 | 1.014 | 3.413 | 684.4 | +0.0% |
| PostgreSQL | B | Search | 1000/1000 | 1.225 | 0.971 | 2.212 | 816.1 | -16.2% |
| PostgreSQL | C | Search | 1000/1000 | 1.202 | 0.973 | 2.194 | 831.8 | -17.7% |
| PostgreSQL | D | Search | 1000/1000 | 1.358 | 1.070 | 2.745 | 736.2 | -7.0% |
| PostgreSQL | A | Lookup | 1000/1000 | 0.911 | 0.821 | 1.331 | 1097.8 | +0.0% |
| PostgreSQL | B | Lookup | 1000/1000 | 0.937 | 0.838 | 1.375 | 1067.2 | +2.9% |
| PostgreSQL | C | Lookup | 1000/1000 | 0.992 | 0.839 | 1.505 | 1008.3 | +8.9% |
| PostgreSQL | D | Lookup | 1000/1000 | 1.266 | 0.917 | 3.188 | 790.0 | +39.0% |
| PostgreSQL | A | Profile update | 1000/1000 | 3.640 | 2.437 | 4.639 | 274.8 | +0.0% |
| PostgreSQL | B | Profile update | 1000/1000 | 3.054 | 2.593 | 4.915 | 327.5 | -16.1% |
| PostgreSQL | C | Profile update | 1000/1000 | 2.792 | 2.509 | 3.841 | 358.2 | -23.3% |
| PostgreSQL | D | Profile update | 1000/1000 | 3.324 | 2.667 | 5.872 | 300.8 | -8.7% |
| MongoDB | A | Login | 1000/1000 | 1.611 | 1.363 | 2.587 | 620.8 | +0.0% |
| MongoDB | B | Login | 1000/1000 | 1.936 | 1.379 | 3.336 | 516.4 | +20.2% |
| MongoDB | C | Login | 1000/1000 | 2.002 | 1.533 | 4.040 | 499.6 | +24.3% |
| MongoDB | D | Login | 1000/1000 | 2.254 | 1.455 | 4.468 | 443.6 | +39.9% |
| MongoDB | A | Search | 1000/1000 | 3.374 | 2.261 | 5.583 | 296.4 | +0.0% |
| MongoDB | B | Search | 1000/1000 | 2.001 | 1.701 | 3.067 | 499.6 | -40.7% |
| MongoDB | C | Search | 1000/1000 | 1.866 | 1.722 | 2.681 | 536.0 | -44.7% |
| MongoDB | D | Search | 1000/1000 | 2.389 | 1.929 | 3.763 | 418.5 | -29.2% |
| MongoDB | A | Lookup | 1000/1000 | 1.940 | 1.624 | 3.361 | 515.5 | +0.0% |
| MongoDB | B | Lookup | 1000/1000 | 1.876 | 1.558 | 3.244 | 533.1 | -3.3% |
| MongoDB | C | Lookup | 1000/1000 | 2.150 | 1.810 | 4.108 | 465.0 | +10.8% |
| MongoDB | D | Lookup | 1000/1000 | 2.201 | 1.849 | 3.858 | 454.4 | +13.5% |
| MongoDB | A | Profile update | 1000/1000 | 2.378 | 1.706 | 4.508 | 420.6 | +0.0% |
| MongoDB | B | Profile update | 1000/1000 | 1.838 | 1.709 | 2.759 | 544.1 | -22.7% |
| MongoDB | C | Profile update | 1000/1000 | 1.721 | 1.473 | 2.606 | 581.1 | -27.6% |
| MongoDB | D | Profile update | 1000/1000 | 1.641 | 1.452 | 2.407 | 609.5 | -31.0% |

## 10k users

| Database | Config | Operation | Successful / measured | Mean (ms) | Median (ms) | P95 (ms) | Est. QPS | Mean change vs A |
|---|---|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | A | Login | 1000/1000 | 2.069 | 1.032 | 6.029 | 483.4 | +0.0% |
| PostgreSQL | B | Login | 1000/1000 | 1.279 | 1.020 | 2.427 | 782.0 | -38.2% |
| PostgreSQL | C | Login | 1000/1000 | 2.410 | 1.122 | 7.039 | 415.0 | +16.5% |
| PostgreSQL | D | Login | 1000/1000 | 1.414 | 1.045 | 2.934 | 707.3 | -31.7% |
| PostgreSQL | A | Search | 1000/1000 | 1.885 | 1.277 | 3.033 | 530.4 | +0.0% |
| PostgreSQL | B | Search | 1000/1000 | 1.368 | 1.215 | 1.992 | 730.8 | -27.4% |
| PostgreSQL | C | Search | 1000/1000 | 1.498 | 1.196 | 2.427 | 667.7 | -20.5% |
| PostgreSQL | D | Search | 1000/1000 | 1.420 | 1.266 | 2.252 | 704.2 | -24.7% |
| PostgreSQL | A | Lookup | 1000/1000 | 1.122 | 0.786 | 2.225 | 891.1 | +0.0% |
| PostgreSQL | B | Lookup | 1000/1000 | 1.279 | 0.880 | 2.274 | 781.8 | +14.0% |
| PostgreSQL | C | Lookup | 1000/1000 | 2.035 | 1.012 | 4.508 | 491.4 | +81.4% |
| PostgreSQL | D | Lookup | 1000/1000 | 1.146 | 1.006 | 1.871 | 872.8 | +2.1% |
| PostgreSQL | A | Profile update | 1000/1000 | 2.971 | 2.466 | 5.197 | 336.6 | +0.0% |
| PostgreSQL | B | Profile update | 1000/1000 | 2.960 | 2.325 | 4.194 | 337.9 | -0.4% |
| PostgreSQL | C | Profile update | 1000/1000 | 2.483 | 2.247 | 3.329 | 402.7 | -16.4% |
| PostgreSQL | D | Profile update | 1000/1000 | 2.834 | 2.276 | 4.228 | 352.9 | -4.6% |
| MongoDB | A | Login | 1000/1000 | 1.845 | 1.459 | 3.167 | 541.9 | +0.0% |
| MongoDB | B | Login | 1000/1000 | 1.560 | 1.412 | 2.256 | 641.1 | -15.4% |
| MongoDB | C | Login | 1000/1000 | 1.616 | 1.471 | 2.415 | 618.8 | -12.4% |
| MongoDB | D | Login | 1000/1000 | 1.843 | 1.652 | 2.871 | 542.6 | -0.1% |
| MongoDB | A | Search | 1000/1000 | 2.312 | 1.921 | 3.875 | 432.6 | +0.0% |
| MongoDB | B | Search | 1000/1000 | 4.481 | 2.631 | 11.945 | 223.2 | +93.8% |
| MongoDB | C | Search | 1000/1000 | 2.697 | 2.074 | 5.688 | 370.8 | +16.7% |
| MongoDB | D | Search | 1000/1000 | 2.538 | 2.126 | 4.859 | 393.9 | +9.8% |
| MongoDB | A | Lookup | 1000/1000 | 2.612 | 1.940 | 5.825 | 382.9 | +0.0% |
| MongoDB | B | Lookup | 1000/1000 | 1.784 | 1.480 | 3.194 | 560.4 | -31.7% |
| MongoDB | C | Lookup | 1000/1000 | 1.909 | 1.658 | 3.384 | 523.7 | -26.9% |
| MongoDB | D | Lookup | 1000/1000 | 2.203 | 1.810 | 4.226 | 453.9 | -15.7% |
| MongoDB | A | Profile update | 1000/1000 | 1.774 | 1.560 | 2.927 | 563.6 | +0.0% |
| MongoDB | B | Profile update | 1000/1000 | 2.147 | 1.599 | 3.210 | 465.8 | +21.0% |
| MongoDB | C | Profile update | 1000/1000 | 1.674 | 1.476 | 2.504 | 597.3 | -5.6% |
| MongoDB | D | Profile update | 1000/1000 | 1.716 | 1.501 | 2.791 | 582.8 | -3.3% |

## 100k users

| Database | Config | Operation | Successful / measured | Mean (ms) | Median (ms) | P95 (ms) | Est. QPS | Mean change vs A |
|---|---|---|---:|---:|---:|---:|---:|---:|
| PostgreSQL | A | Login | 1000/1000 | 1.292 | 0.773 | 3.371 | 774.0 | +0.0% |
| PostgreSQL | B | Login | 1000/1000 | 1.053 | 0.813 | 1.934 | 950.1 | -18.5% |
| PostgreSQL | C | Login | 1000/1000 | 1.105 | 0.831 | 2.264 | 904.7 | -14.5% |
| PostgreSQL | D | Login | 1000/1000 | 0.858 | 0.748 | 1.318 | 1165.0 | -33.6% |
| PostgreSQL | A | Search | 1000/1000 | 5.900 | 4.760 | 12.400 | 169.5 | +0.0% |
| PostgreSQL | B | Search | 1000/1000 | 7.189 | 5.370 | 16.580 | 139.1 | +21.8% |
| PostgreSQL | C | Search | 1000/1000 | 5.547 | 4.444 | 10.800 | 180.3 | -6.0% |
| PostgreSQL | D | Search | 1000/1000 | 5.542 | 4.201 | 12.687 | 180.4 | -6.1% |
| PostgreSQL | A | Lookup | 1000/1000 | 0.829 | 0.735 | 1.274 | 1206.3 | +0.0% |
| PostgreSQL | B | Lookup | 1000/1000 | 0.978 | 0.829 | 1.572 | 1022.4 | +18.0% |
| PostgreSQL | C | Lookup | 1000/1000 | 1.221 | 0.963 | 2.291 | 818.7 | +47.3% |
| PostgreSQL | D | Lookup | 1000/1000 | 2.275 | 1.046 | 7.628 | 439.5 | +174.4% |
| PostgreSQL | A | Profile update | 1000/1000 | 2.372 | 2.190 | 3.347 | 421.6 | +0.0% |
| PostgreSQL | B | Profile update | 1000/1000 | 2.613 | 2.292 | 3.720 | 382.7 | +10.2% |
| PostgreSQL | C | Profile update | 1000/1000 | 2.519 | 2.290 | 3.479 | 396.9 | +6.2% |
| PostgreSQL | D | Profile update | 1000/1000 | 2.473 | 2.280 | 3.291 | 404.4 | +4.3% |
| MongoDB | A | Login | 1000/1000 | 1.692 | 1.332 | 2.495 | 591.0 | +0.0% |
| MongoDB | B | Login | 1000/1000 | 2.411 | 1.666 | 5.004 | 414.7 | +42.5% |
| MongoDB | C | Login | 1000/1000 | 1.455 | 1.343 | 2.073 | 687.3 | -14.0% |
| MongoDB | D | Login | 1000/1000 | 1.586 | 1.464 | 2.417 | 630.6 | -6.3% |
| MongoDB | A | Search | 1000/1000 | 8.590 | 7.151 | 15.782 | 116.4 | +0.0% |
| MongoDB | B | Search | 1000/1000 | 7.950 | 6.879 | 13.107 | 125.8 | -7.5% |
| MongoDB | C | Search | 1000/1000 | 7.817 | 6.914 | 12.161 | 127.9 | -9.0% |
| MongoDB | D | Search | 1000/1000 | 13.145 | 8.532 | 30.626 | 76.1 | +53.0% |
| MongoDB | A | Lookup | 1000/1000 | 2.314 | 1.827 | 4.715 | 432.2 | +0.0% |
| MongoDB | B | Lookup | 1000/1000 | 1.825 | 1.716 | 2.498 | 547.9 | -21.1% |
| MongoDB | C | Lookup | 1000/1000 | 1.595 | 1.459 | 2.272 | 627.1 | -31.1% |
| MongoDB | D | Lookup | 1000/1000 | 1.982 | 1.774 | 3.360 | 504.6 | -14.3% |
| MongoDB | A | Profile update | 1000/1000 | 1.830 | 1.553 | 2.906 | 546.6 | +0.0% |
| MongoDB | B | Profile update | 1000/1000 | 2.163 | 1.602 | 3.453 | 462.3 | +18.2% |
| MongoDB | C | Profile update | 1000/1000 | 1.937 | 1.571 | 2.868 | 516.3 | +5.8% |
| MongoDB | D | Profile update | 1000/1000 | 1.908 | 1.621 | 3.125 | 524.0 | +4.3% |
