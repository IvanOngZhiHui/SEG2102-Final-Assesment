#!/usr/bin/env bash
set -e

docker compose up -d
echo "Waiting for Postgres/Mongo to be ready..."
sleep 5

pip install -r requirements.txt

# Run once per scale point required by the methodology (1k / 10k / 100k).
# Each pair re-seeds fresh data then runs the full security + performance
# suite, tagging every output file with --label so nothing gets overwritten.

python -m dbinjection.seed_data --num-users 1000
python -m dbinjection.run_benchmark --label 1k

python -m dbinjection.seed_data --num-users 10000
python -m dbinjection.run_benchmark --label 10k

python -m dbinjection.seed_data --num-users 100000
python -m dbinjection.run_benchmark --label 100k

echo "Done. See results/security_results_all.csv and results/performance_summary.csv"