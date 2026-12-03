#!/bin/sh
# Nightly backup:  DATABASE_URL=postgresql://user:pass@host/db ./scripts/backup.sh [folder]
# Keeps 14 days. Schedule with cron:  15 2 * * *  /path/to/scripts/backup.sh /var/backups/partyplay
set -eu
DEST="${1:-./backups}"; mkdir -p "$DEST"
URL=$(printf '%s' "${DATABASE_URL:?set DATABASE_URL}" | sed 's#postgresql+psycopg#postgresql#')
FILE="$DEST/partyplay-$(date +%Y%m%d-%H%M%S).dump"
pg_dump --format=custom --no-owner --file="$FILE" "$URL"
echo "backup written: $FILE ($(du -h "$FILE" | cut -f1))"
find "$DEST" -name 'partyplay-*.dump' -mtime +14 -delete
