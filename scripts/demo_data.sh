#!/usr/bin/env bash
# Load the synthetic sneaker store (data/sneaker_dataset) into the platform's PostgreSQL + pgvector
# and check the row counts. Usage from the repository root:
#
#   make demo-data                      # own fresh stack: compose project sme_platform_dataset
#   ENV_FILE=platform/.env make demo-data   # import into the stack described by an existing .env
#   FRESH=1 make demo-data              # drop that project's volumes first (fresh database)
#   OBJECT_STORE=s3 make demo-data      # require real R2 credentials from ENV_FILE
#
# Needs Docker and uv (uv only when the CSVs must be regenerated). The importer REPLACES every
# business in the target database with the sneaker store (it keeps the first owner and the
# integrations of --source-business-id), so do not point it at a database you want to keep.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="$ROOT/data/sneaker_dataset"
PLATFORM="$ROOT/platform"
ENV_FILE="${ENV_FILE:-$PLATFORM/.env.demo-data}"
OBJECT_STORE="${OBJECT_STORE:-auto}"
COMPOSE=(docker compose --env-file "$ENV_FILE" -f "$PLATFORM/infra/compose/compose.yaml")

if [[ ! -f "$DATA/products.csv" ]]; then
  echo "==> Generating sneaker store CSVs (seed 2026, ~1 min)"
  uv run --no-project --with numpy --with pandas python "$DATA/generate_sneaker_dataset.py" "$DATA"
fi

if [[ ! -f "$ENV_FILE" ]]; then
  echo "==> Writing $ENV_FILE (local-only random passwords, git-ignored, no R2 credentials)"
  rnd() { python3 -c "import secrets; print(secrets.token_hex(16))"; }
  umask 077
  cat >"$ENV_FILE" <<EOF
COMPOSE_PROJECT_NAME=sme_platform_dataset
POSTGRES_DB=sme_platform_dataset
POSTGRES_MIGRATOR_USER=platform_migrator
POSTGRES_MIGRATOR_PASSWORD=$(rnd)
POSTGRES_RUNTIME_USER=platform_runtime
POSTGRES_RUNTIME_PASSWORD=$(rnd)
REDIS_PASSWORD=$(rnd)
# No R2 here: the importer keeps document bytes in memory (embeddings still go to pgvector).
S3_ENDPOINT_URL=https://local-memory.invalid
S3_ACCESS_KEY_ID=local-memory
S3_SECRET_ACCESS_KEY=local-memory
S3_BUCKET=local-memory
KEYCLOAK_ADMIN=local_keycloak_admin
KEYCLOAK_ADMIN_PASSWORD=$(rnd)
KEYCLOAK_DB_PASSWORD=$(rnd)
EOF
fi

if [[ "${FRESH:-0}" == "1" ]]; then
  echo "==> FRESH=1: removing this compose project's containers and volumes"
  "${COMPOSE[@]}" --profile test down -v --remove-orphans
fi

echo "==> Building the db-tests image (backend code + embedding model)"
"${COMPOSE[@]}" build db-tests

RUN=("${COMPOSE[@]}" run --rm -T -v "$DATA:/data/sneaker_dataset:ro" db-tests)

echo "==> Importing (postgres + migrations start automatically)"
"${RUN[@]}" python -m platform_backend.demo.import_sneaker_store \
  --data-dir /data/sneaker_dataset --object-store "$OBJECT_STORE"

echo "==> Checking row counts"
"${RUN[@]}" python -m platform_backend.demo.check_sneaker_import --data-dir /data/sneaker_dataset
