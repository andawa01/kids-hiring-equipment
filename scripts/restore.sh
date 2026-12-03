#!/bin/sh
# Restore a backup INTO AN EMPTY DATABASE (practise this on a scratch database, see docs/RUNBOOK.md):
#   DATABASE_URL=postgresql://user:pass@host/scratch_db ./scripts/restore.sh backups/partyplay-XXXX.dump
set -eu
URL=$(printf '%s' "${DATABASE_URL:?set DATABASE_URL}" | sed 's#postgresql+psycopg#postgresql#')
pg_restore --no-owner --clean --if-exists --dbname="$URL" "${1:?give the .dump file}"
echo "restore finished. Next: cd backend && alembic current   (should show the latest revision)"
