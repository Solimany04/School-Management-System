#!/usr/bin/env bash
# Run a manage.py command against the deployed (Neon) database from your own machine.
#
#   export NEON_DIRECT_URL='postgres://...'   # Neon's DIRECT (unpooled) string, DATABASE_URL_UNPOOLED
#   backend/scripts/manage_remote.sh migrate
#   DEMO_PASSWORD='...' backend/scripts/manage_remote.sh seed_demo --yes-really
#
# Why the direct URL: schema changes should not go through PgBouncer's transaction pooling.
# Never put the URL in a file inside the repo. Run from anywhere; needs the backend venv active.
set -euo pipefail

: "${NEON_DIRECT_URL:?Set NEON_DIRECT_URL to the unpooled Neon connection string}"
case "$NEON_DIRECT_URL" in
  *-pooler*) echo "Refusing: that looks like the POOLED url (host contains -pooler)." >&2; exit 1 ;;
esac

cd "$(dirname "$0")/.."
# DEBUG=False so the command sees production settings; SECRET_KEY is irrelevant for these commands.
DEBUG=False \
SECRET_KEY="${SECRET_KEY:-local-management-command-only-not-for-serving-0123456789}" \
DATABASE_URL="$NEON_DIRECT_URL" \
DB_SSLMODE="${DB_SSLMODE:-require}" \
exec python manage.py "$@"
