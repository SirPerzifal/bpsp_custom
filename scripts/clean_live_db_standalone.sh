#!/usr/bin/env bash
set -euo pipefail

# Self-contained Backup + Cleanup script for live BPSP Odoo 19 database.
# Usage:
#   ./clean_live_db_standalone.sh <DB_NAME> <ODOO_CONF> [ODOO_DIR] [PYTHON_BIN]
#
# Example:
#   ./clean_live_db_standalone.sh BPSP_LIVE /etc/odoo/odoo.conf /opt/odoo19 python3
#
# Optional env vars for pg_dump: PGHOST, PGPORT, PGUSER, PGPASSWORD, BACKUP_DIR

if [ "$#" -lt 2 ]; then
    echo "Usage: $0 <DB_NAME> <ODOO_CONF> [ODOO_DIR] [PYTHON_BIN]"
    exit 1
fi

DB_NAME="$1"
ODOO_CONF="$2"
ODOO_DIR="${3:-$(pwd)}"
PYTHON_BIN="${4:-python3}"
BACKUP_DIR="${BACKUP_DIR:-$ODOO_DIR/db_backups}"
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

echo "=== [2/2] Running cleanup on '$DB_NAME' ==="
cd "$ODOO_DIR"
"$PYTHON_BIN" ./odoo-bin shell -c "$ODOO_CONF" -d "$DB_NAME" --no-http <<'PYEOF'
cr = env.cr

def table_exists(table_name):
    cr.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = %s",
        (table_name,),
    )
    return bool(cr.fetchone())

def column_exists(table_name, column_name):
    cr.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
        "AND table_name = %s AND column_name = %s",
        (table_name, column_name),
    )
    return bool(cr.fetchone())

print("=== STARTING BPSP LIVE DATABASE CLEANUP ===")

transactional_tables = [
    'project_rab_line',
    'construction_spk_material',
    'construction_spk_labor',
    'construction_spk_line',
    'construction_spk_addendum',
    'construction_spk',
    'account_partial_reconcile',
    'account_full_reconcile',
    'account_payment',
    'account_bank_statement_line',
    'account_bank_statement',
    'account_move_line',
    'account_move',
    'purchase_order_line',
    'purchase_order',
    'mrp_workorder',
    'mrp_unbuild',
    'mrp_production',
    'mrp_bom_line',
    'mrp_bom',
    'stock_valuation_layer',
    'stock_scrap',
    'stock_move_line',
    'stock_move',
    'stock_picking',
    'stock_quant',
    'stock_warehouse_orderpoint',
]

for tbl in transactional_tables:
    if table_exists(tbl):
        cr.execute(f'DELETE FROM "{tbl}";')
        print(f"  Cleared {tbl} ({cr.rowcount} rows)")

for tbl in ('project_task', 'project_project', 'account_analytic_line'):
    if table_exists(tbl):
        cr.execute(f'DELETE FROM "{tbl}";')
        print(f"  Cleared {tbl} ({cr.rowcount} rows)")

if table_exists('account_analytic_account'):
    cr.execute("""
        DELETE FROM account_analytic_account
        WHERE id NOT IN (
            SELECT res_id FROM ir_model_data
            WHERE model = 'account.analytic.account' AND module IN ('base', 'analytic', 'account')
        );
    """)
    print(f"  Cleared account_analytic_account ({cr.rowcount} rows)")

if table_exists('stock_location') and column_exists('stock_location', 'is_site_location'):
    if table_exists('stock_rule'):
        cr.execute("""
            DELETE FROM stock_rule
            WHERE location_dest_id IN (SELECT id FROM stock_location WHERE is_site_location = true)
               OR location_src_id IN (SELECT id FROM stock_location WHERE is_site_location = true);
        """)
    cr.execute("DELETE FROM stock_location WHERE is_site_location = true;")
    print(f"  Cleared site stock_location ({cr.rowcount} rows)")

if table_exists('product_supplierinfo'):
    cr.execute("DELETE FROM product_supplierinfo;")
    print(f"  Cleared product_supplierinfo ({cr.rowcount} rows)")

if table_exists('product_product') and table_exists('product_template'):
    core_modules = ('base', 'product', 'account', 'stock', 'purchase', 'uom', 'mail')
    cr.execute("""
        DELETE FROM product_product
        WHERE product_tmpl_id NOT IN (
            SELECT res_id FROM ir_model_data
            WHERE model = 'product.template' AND module IN %s
        )
        AND id NOT IN (
            SELECT res_id FROM ir_model_data
            WHERE model = 'product.product' AND module IN %s
        );
    """, (core_modules, core_modules))
    print(f"  Cleared product_product ({cr.rowcount} rows)")

    cr.execute("""
        DELETE FROM product_template
        WHERE id NOT IN (
            SELECT res_id FROM ir_model_data
            WHERE model = 'product.template' AND module IN %s
        )
        AND id NOT IN (SELECT DISTINCT product_tmpl_id FROM product_product WHERE product_tmpl_id IS NOT NULL);
    """, (core_modules,))
    print(f"  Cleared product_template ({cr.rowcount} rows)")

protected_partner_subqueries = [
    "SELECT partner_id FROM res_company WHERE partner_id IS NOT NULL",
    "SELECT partner_id FROM res_users WHERE partner_id IS NOT NULL",
    "SELECT partner_id FROM res_partner_bank WHERE company_id IS NOT NULL AND partner_id IS NOT NULL",
    "SELECT res_id FROM ir_model_data WHERE model = 'res.partner' AND module IN ('base', 'mail', 'account', 'stock')",
]
if table_exists('hr_employee') and column_exists('hr_employee', 'work_contact_id'):
    protected_partner_subqueries.append(
        "SELECT work_contact_id FROM hr_employee WHERE work_contact_id IS NOT NULL"
    )
protected_union = " UNION ".join(protected_partner_subqueries)

cr.execute(f"""
    DELETE FROM res_partner
    WHERE id NOT IN ({protected_union})
      AND (commercial_partner_id IS NULL OR commercial_partner_id NOT IN ({protected_union}));
""")
print(f"  Cleared dummy/customer/vendor res_partner ({cr.rowcount} rows)")

cleaned_models = (
    'construction.spk',
    'construction.spk.addendum',
    'account.move',
    'account.payment',
    'purchase.order',
    'stock.picking',
    'stock.quant',
    'mrp.production',
    'mrp.bom',
    'project.project',
    'project.task',
    'product.template',
    'product.product',
)
if table_exists('mail_activity'):
    cr.execute("DELETE FROM mail_activity;")
    print(f"  Cleared mail_activity ({cr.rowcount} rows)")
if table_exists('mail_followers'):
    cr.execute("DELETE FROM mail_followers WHERE res_model IN %s;", (cleaned_models,))
    print(f"  Cleared mail_followers ({cr.rowcount} rows)")
if table_exists('mail_message'):
    cr.execute("DELETE FROM mail_message WHERE model IN %s;", (cleaned_models,))
    print(f"  Cleared mail_message ({cr.rowcount} rows)")
if table_exists('ir_attachment'):
    cr.execute("DELETE FROM ir_attachment WHERE res_model IN %s;", (cleaned_models,))
    print(f"  Cleared ir_attachment ({cr.rowcount} rows)")

if table_exists('ir_sequence_date_range'):
    cr.execute("DELETE FROM ir_sequence_date_range;")
    print(f"  Reset ir_sequence_date_range ({cr.rowcount} rows)")
if table_exists('ir_sequence'):
    cr.execute("""
        UPDATE ir_sequence
        SET number_next = 1
        WHERE code ILIKE 'purchase.%'
           OR code ILIKE 'construction.%'
           OR code ILIKE 'bpsp.%'
           OR code ILIKE 'account.%'
           OR code ILIKE 'stock.%';
    """)
    print(f"  Reset ir_sequence counters ({cr.rowcount} sequences)")

env.cr.commit()
print("=== CLEANUP COMPLETE ===")
PYEOF

echo "=== DONE ==="
echo "Backup saved at: $BACKUP_FILE"
