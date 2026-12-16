#!/bin/sh
# Local Docker Compose entrypoint for the API: run the release step
# (migrations + idempotent seed), then exec the given command.
# Any migration failure stops the container instead of starting on a stale schema.
set -e
/app/release.sh
exec "$@"
