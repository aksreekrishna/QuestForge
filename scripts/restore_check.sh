#!/usr/bin/env bash
# Prove a backup restores: scripts/restore_check.sh BACKUP.sql.gz SCRATCH_DATABASE_URL
# The scratch database must be EMPTY and disposable. Prints row counts of the main tables.
set -euo pipefail
backup="${1:?backup file}"; url="${2:?scratch database url}"
url="${url/postgresql+psycopg:\/\//postgresql://}"
gzip -dc "$backup" | psql --quiet --set ON_ERROR_STOP=1 "$url" > /dev/null
for t in users quests quest_versions chat_sessions chat_messages jobs; do
  printf '%s: ' "$t"; psql --tuples-only --no-align "$url" -c "select count(*) from $t"
done
