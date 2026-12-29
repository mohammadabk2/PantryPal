#!/bin/bash

# Bring the database up to date: apply new migrations, then load the ingredients and recipes.
# Run it after a pull. Safe to run again. Works from any folder:
#   bash scripts/update_db.sh

set -e  # stop at the first error, so the seed never runs on an old schema
cd "$(dirname "${BASH_SOURCE[0]}")/../backend"

if [ ! -x .venv/bin/python ]; then
  echo "backend/.venv is missing. Set it up first (see backend/README.md)." >&2
  exit 1
fi

if [ "$(docker inspect -f '{{.State.Running}}' pantrypal-db 2>/dev/null)" != "true" ]; then
  echo "The database isn't running. Start it from the repo root: docker compose up -d" >&2
  exit 1
fi

until docker exec pantrypal-db pg_isready -U pantrypal -d pantrypal >/dev/null 2>&1; do
  echo "waiting for the database to be ready..."
  sleep 1
done

echo "Applying migrations..."
.venv/bin/python -m alembic upgrade head

echo "Loading the seed..."
.venv/bin/python -m app.seed
