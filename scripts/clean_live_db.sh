#!/usr/bin/env bash
set -euo pipefail

# Backup + Cleanup script for live BPSP Odoo 19 database.
# Usage:
#   ./addons_custom/bpsp_custom/scripts/clean_live_db.sh <DB_NAME> <ODOO_CONF> [PYTHON_BIN]
#
# Optional environment variables:
#   PGHOST, PGPORT, PGUSER, BACKUP_DIR (default: ./db_backups)

if [ "$#" -lt 2 ]; then
    echo "Usage: $0 <DB_NAME> <ODOO_CONF> [PYTHON_BIN]"
    exit 1
fi

DB_NAME="$1"
ODOO_CONF="$2"
PYTHON_BIN="${3:-python3}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$REPO_ROOT/db_backups}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_FILE="$BACKUP_DIR/${DB_NAME}_pre_clean_${TIMESTAMP}.dump"

mkdir -p "$BACKUP_DIR"

echo "=== [1/2] Backing up database '$DB_NAME' to $BACKUP_FILE ==="
pg_dump -Fc -f "$BACKUP_FILE" "$DB_NAME"
if [ ! -s "$BACKUP_FILE" ]; then
    echo "ERROR: Backup file is missing or empty. Aborting cleanup."
    exit 1
fi
echo "Backup succeeded: $BACKUP_FILE ($(du -h "$BACKUP_FILE" | cut -f1))"

echo "=== [2/2] Running cleanup script on '$DB_NAME' ==="
cd "$REPO_ROOT"
"$PYTHON_BIN" ./odoo-bin shell -c "$ODOO_CONF" -d "$DB_NAME" --no-http < "$SCRIPT_DIR/clean_live_db.py"

echo "=== DONE ==="
echo "Backup saved at: $BACKUP_FILE"
