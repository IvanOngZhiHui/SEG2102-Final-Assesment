.PHONY: up down install check test seed-1k bench-1k clean

up:
	docker compose up -d

down:
	docker compose down

install:
	pip install -e ".[dev]"

check:
	python -m py_compile dbinjection/*.py tests/*.py

test:
	python -m tests.test_offline_sql_strings
	python -m tests.test_offline_mongo

seed-1k:
	python -m dbinjection.seed_data --num-users 1000

bench-1k:
	python -m dbinjection.run_benchmark --label 1k

clean:
	rm -rf __pycache__ dbinjection/__pycache__ tests/__pycache__ .pytest_cache