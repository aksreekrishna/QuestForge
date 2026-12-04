#!/usr/bin/env bash
# Logical backup of the PostgreSQL database: scripts/backup_db.sh [output_dir]
# Needs pg_dump (postgresql-client) and QF_DATABASE_URL. Keeps the newest $KEEP backups (default 14).
# Run it from cron or a scheduled job and copy the files off the machine. Test restores with restore_check.sh.
set -euo pipefail
url="${QF_DATABASE_URL:?set QF_DATABASE_URL}"
url="${url/postgresql+psycopg:\/\//postgresql://}"   # pg_dump does not know the SQLAlchemy driver suffix
dir="${1:-backups}"
keep="${KEEP:-14}"
mkdir -p "$dir"
file="$dir/questforge-$(date -u +%Y%m%dT%H%M%SZ)-$$.sql.gz"   # PID suffix: two runs in one second never collide
pg_dump --no-owner --no-privileges --format=plain "$url" | gzip -9 > "$file.tmp"
gzip -t "$file.tmp"            # refuse to keep a truncated file
mv "$file.tmp" "$file"         # only complete backups ever have the final name
ls -1t "$dir"/questforge-*.sql.gz | tail -n +"$((keep + 1))" | xargs -r rm -f
echo "$file"
