#!/bin/sh
set -e
# run migrations then seed (idempotent), then exec the given command
cd /app
python -m alembic upgrade head || true
python -m app.cli seed || true
exec "$@"
