#!/bin/sh
# Release step: apply database migrations, then load the original seed content
# (seed is idempotent: it skips rows that already exist).
# Fails loudly: a failed migration must stop the deploy, never be ignored.
#   Render:  preDeployCommand: /app/release.sh
#   Compose: called by docker-entrypoint.sh before the API starts
set -eu
cd /app
alembic upgrade head   # NOT `python -m alembic`: ./alembic/ (migrations, has __init__.py) shadows the package
python -m app.cli seed
