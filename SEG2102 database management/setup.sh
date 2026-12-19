#!/usr/bin/env bash
set -e

docker compose up -d
echo "Waiting for Postgres/Mongo to be ready..."
sleep 5

pip install "psycopg[binary]" pymongo pandas matplotlib

# Run once per scale point required by the methodology (1k / 10k / 100k).
# Each pair re-seeds fresh data then runs the full security + performance
# suite, tagging every output file with --label so nothing gets overwritten.

python seed_data.py --num-users 1000
python run_benchmark.py --label 1k

python seed_data.py --num-users 10000
python run_benchmark.py --label 10k

python seed_data.py --num-users 100000
python run_benchmark.py --label 100k

echo "Done. See results/security_results_all.csv and results/performance_summary.csv"
