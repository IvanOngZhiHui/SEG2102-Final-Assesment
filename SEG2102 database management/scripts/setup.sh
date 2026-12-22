#!/usr/bin/env bash
# Environment setup, DB readiness waiting, and seeding for local dbinjection lab.
# This script intentionally DOES NOT execute benchmarks.
#
# Usage:
#   bash scripts/setup.sh             # Full setup: venv, .env check, Compose up --wait, seed
#   bash scripts/setup.sh --env-only  # Offline setup: venv, .env check, target validation (no Docker)
#   bash scripts/setup.sh --skip-seed # Start and wait for databases without seeding

set -euo pipefail

ENV_ONLY=0
SKIP_SEED=0
WAIT_TIMEOUT_S="${WAIT_TIMEOUT_S:-60}"
ENV_FILE="${ENV_FILE:-.env}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --env-only)
      ENV_ONLY=1
      shift
      ;;
    --skip-seed)
      SKIP_SEED=1
      shift
      ;;
    --wait-timeout)
      WAIT_TIMEOUT_S="${2:?--wait-timeout requires a positive integer}"
      shift 2
      ;;
    -h|--help)
      sed -n '2,8p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

# Load KEY=VALUE entries safely without evaluating arbitrary shell syntax.
# Existing caller-provided environment variables take precedence over .env.
load_env_file() {
  local file="$1"
  local line trimmed key val
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%$'\r'}"
    trimmed="${line#"${line%%[![:space:]]*}"}"
    [[ -z "$trimmed" || "$trimmed" == \#* ]] && continue
    [[ "$trimmed" != *=* ]] && continue
    key="${trimmed%%=*}"
    val="${trimmed#*=}"
    key="${key%"${key##*[![:space:]]}"}"
    if [[ ! "$key" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
      echo "Skipping invalid env key in ${file}: ${key}" >&2
      continue
    fi
    if [[ -n "${!key+x}" ]]; then
      continue
    fi
    if [[ ${#val} -ge 2 ]]; then
      if [[ "${val:0:1}" == '"' && "${val: -1}" == '"' ]] || [[ "${val:0:1}" == "'" && "${val: -1}" == "'" ]]; then
        val="${val:1:${#val}-2}"
      fi
    fi
    export "${key}=${val}"
  done < "$file"
}

if [[ ! -f "${ENV_FILE}" ]]; then
  if [[ ! -f ".env.example" ]]; then
    echo "Error: neither ${ENV_FILE} nor .env.example exists." >&2
    exit 1
  fi
  cp .env.example "${ENV_FILE}"
  echo "Created ${ENV_FILE} from .env.example."
  if [[ "${ENV_ONLY}" -eq 0 ]]; then
    echo "Replace the placeholder passwords in ${ENV_FILE}, then re-run scripts/setup.sh." >&2
    exit 1
  fi
  echo "Note: replace the placeholder passwords in ${ENV_FILE} before starting Docker."
fi

load_env_file "${ENV_FILE}"

# Create or reuse local virtual environment (supports Linux/macOS and Git Bash on Windows).
if [[ -n "${PYTHON_BIN:-}" ]]; then
  PY="${PYTHON_BIN}"
elif [[ -x ".venv/bin/python" ]]; then
  PY=".venv/bin/python"
elif [[ -x ".venv/Scripts/python.exe" ]]; then
  PY=".venv/Scripts/python.exe"
else
  BASE_PY="$(command -v python3 || command -v python || true)"
  if [[ -z "${BASE_PY}" ]]; then
    echo "Error: python3/python not found in PATH." >&2
    exit 1
  fi
  "${BASE_PY}" -m venv .venv
  if [[ -x ".venv/bin/python" ]]; then
    PY=".venv/bin/python"
  else
    PY=".venv/Scripts/python.exe"
  fi
fi

if [[ -f "requirements.txt" ]]; then
  "${PY}" -m pip install --disable-pip-version-check -r requirements.txt
fi

# Validate loopback-only config and dedicated lab DB targets offline.
"${PY}" -m dbinjection.seed_data --check-target

if [[ "${ENV_ONLY}" -eq 1 ]]; then
  echo "Environment-only setup complete (Docker skipped). Run benchmarks separately."
  exit 0
fi

# Refuse to start containers with unset or placeholder PostgreSQL passwords.
for var in PG_ADMIN_PASSWORD PG_FULL_PASSWORD PG_HARDENED_PASSWORD; do
  val="${!var:-}"
  if [[ -z "${val}" || "${val}" == replace-with-local-* ]]; then
    echo "Error: ${var} is unset or still uses a placeholder in ${ENV_FILE}." >&2
    exit 1
  fi
done

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: Docker CLI not found. Install Docker, or run: bash scripts/setup.sh --env-only" >&2
  exit 1
fi

if [[ ! "${WAIT_TIMEOUT_S}" =~ ^[1-9][0-9]*$ ]]; then
  echo "Error: WAIT_TIMEOUT_S must be a positive integer, got '${WAIT_TIMEOUT_S}'." >&2
  exit 1
fi

echo "Starting local lab containers and waiting for health checks (timeout ${WAIT_TIMEOUT_S}s)..."
docker compose --env-file "${ENV_FILE}" up -d --wait --wait-timeout "${WAIT_TIMEOUT_S}"

echo "Verifying database readiness via live queries..."
"${PY}" -m dbinjection.seed_data --wait-only --wait-timeout "${WAIT_TIMEOUT_S}"

if [[ "${SKIP_SEED}" -eq 0 ]]; then
  echo "Seeding dedicated local lab databases..."
  "${PY}" -m dbinjection.seed_data --wait-timeout "${WAIT_TIMEOUT_S}"
else
  echo "Skipping database seeding (--skip-seed)."
fi

echo "Setup complete. Run benchmarks separately (e.g., make benchmark BENCH_CMD=\"...\")."