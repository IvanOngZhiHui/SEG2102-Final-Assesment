# Local-only laboratory workflow commands for dbinjection.
# Environment setup, seeding, testing, benchmarking, and shutdown are kept separate.

PYTHON ?= $(if $(wildcard .venv/Scripts/python.exe),.venv/Scripts/python.exe,$(if $(wildcard .venv/bin/python),.venv/bin/python,python3))
ENV_FILE ?= .env
COMPOSE ?= docker compose
WAIT_TIMEOUT ?= 60
BENCH_CMD ?=
BENCH_ARGS ?=

# POSIX /bin/sh helper: export KEY=VALUE entries from $(ENV_FILE) safely without eval.
# Caller-supplied environment variables take precedence over $(ENV_FILE).
define LOAD_ENV
if [ -f "$(ENV_FILE)" ]; then \
	while IFS= read -r line || [ -n "$$line" ]; do \
		line=$$(printf '%s' "$$line" | tr -d '\r'); \
		trimmed=$$(printf '%s' "$$line" | sed 's/^[[:space:]]*//'); \
		case "$$trimmed" in ''|'#'*) continue ;; *=*) ;; *) continue ;; esac; \
		key=$$(printf '%s' "$${trimmed%%=*}" | sed 's/[[:space:]]*$$//'); \
		val="$${trimmed#*=}"; \
		case "$$key" in ''|[!A-Za-z_]*|*[!A-Za-z0-9_]*) continue ;; esac; \
		if printenv "$$key" >/dev/null 2>&1; then continue; fi; \
		case "$$val" in \"*\") val=$${val#\"}; val=$${val%\"} ;; \'*\') val=$${val#\'}; val=$${val%\'} ;; esac; \
		export "$$key=$$val"; \
	done < "$(ENV_FILE)"; \
fi
endef

.PHONY: help setup-env setup check-target up wait seed seed-dry-run test benchmark status down down-volumes

help: ## Show available laboratory commands
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-14s %s\n", $$1, $$2}'

setup-env: ## Offline setup: create venv, prepare .env, validate lab targets (no Docker)
	bash scripts/setup.sh --env-only

setup: ## Full setup: env, start local DBs, wait for readiness, and seed (no benchmarks)
	bash scripts/setup.sh --wait-timeout "$(WAIT_TIMEOUT)"

check-target: ## Validate loopback-only config and dedicated lab DB targets offline
	@$(LOAD_ENV); "$(PYTHON)" -m dbinjection.seed_data --check-target

up: ## Start PostgreSQL 16 and MongoDB 7.0 bound to 127.0.0.1 and wait for health checks
	$(COMPOSE) --env-file "$(ENV_FILE)" up -d --wait --wait-timeout "$(WAIT_TIMEOUT)"

wait: ## Poll PostgreSQL and MongoDB until ready (no fixed sleeps)
	@$(LOAD_ENV); "$(PYTHON)" -m dbinjection.seed_data --wait-only --wait-timeout "$(WAIT_TIMEOUT)"

seed: wait ## Deterministically seed dedicated local lab databases and apply PG roles/grants
	@$(LOAD_ENV); "$(PYTHON)" -m dbinjection.seed_data --wait-timeout "$(WAIT_TIMEOUT)"

seed-dry-run: ## Verify target guards, synthetic data generation, and role DDL offline
	@$(LOAD_ENV); "$(PYTHON)" -m dbinjection.seed_data --dry-run

test: ## Run offline unit test suite
	"$(PYTHON)" -m unittest discover -s tests -p "test_*.py" -v

benchmark: wait ## Run benchmarks only (set BENCH_CMD if CLI script is not run_benchmark.py)
	@$(LOAD_ENV); \
	if [ -n "$(BENCH_CMD)" ]; then \
		$(BENCH_CMD) $(BENCH_ARGS); \
	elif [ -f run_benchmark.py ]; then \
		"$(PYTHON)" run_benchmark.py $(BENCH_ARGS); \
	else \
		echo "Error: benchmark entrypoint not found. Run: make benchmark BENCH_CMD=\"$(PYTHON) <path/to/cli.py>\" [BENCH_ARGS=\"...\"]" >&2; \
		exit 2; \
	fi

status: ## Show status and health of local lab containers
	$(COMPOSE) --env-file "$(ENV_FILE)" ps

down: ## Stop and remove lab containers while preserving database volumes
	$(COMPOSE) --env-file "$(ENV_FILE)" down --remove-orphans

down-volumes: ## Stop containers and delete local lab database volumes (destructive)
	$(COMPOSE) --env-file "$(ENV_FILE)" down -v --remove-orphans