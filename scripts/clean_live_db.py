"""Clean dummy/training transactional & master data from a live BPSP Odoo 19 DB.

KEEPS:
- All users (res.users), access groups, employees, and user/company partners
- All module configurations (Settings, ir.config_parameter, crons, views, menus)
- Chart of Accounts (account.account), Journals, Taxes, Fiscal Positions
- Warehouses, Picking Types, non-site Stock Locations, UoMs, Product Categories
- Work Disciplines (construction.discipline), Unit Types, etc.

DELETES:
- Construction SPKs, Addendums, SPK Lines/Materials/Labor, Project RAB Lines
- Accounting Moves (Invoices, Vendor Bills, Journal Entries), Payments, Reconciliations
- Purchase Orders & Lines
- Stock Pickings, Stock Moves, Move Lines, Quants, Scraps, Valuation Layers, BoMs, MOs
- Projects, Tasks, Analytic Accounts & Analytic Lines, auto-created Site Locations
- Non-core Products & Vendor Pricelists (product.template, product.product, product.supplierinfo)
- Customer & Vendor Partners (res.partner excluding Company, Users, and base/mail records)
- Chatter messages, Activities, Followers & Attachments for the cleaned models
- Resets document sequences (number_next = 1) and monthly sequence date ranges

Usage (prefer running via clean_live_db.sh which takes a pg_dump backup first):
    ./odoo-bin shell -c /etc/odoo/odoo.conf -d LIVE_DB --no-http < addons_custom/bpsp_custom/scripts/clean_live_db.py
"""
import logging

_logger = logging.getLogger(__name__)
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

# 1. Transactional tables in strict child-to-parent order
transactional_tables = [
    # Construction / SPK / RAB
    'project_rab_line',
    'construction_spk_material',
    'construction_spk_labor',
    'construction_spk_line',
    'construction_spk_addendum',
    'construction_spk',
    # Accounting & Payments
    'account_partial_reconcile',
    'account_full_reconcile',
    'account_payment',
    'account_bank_statement_line',
    'account_bank_statement',
    'account_move_line',
    'account_move',
    # Purchase
    'purchase_order_line',
    'purchase_order',
    # Manufacturing & Inventory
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

# 2. Projects, Tasks & Analytic Accounts (keep project_task_type / stages if configured)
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

# 3. Auto-created project site stock locations (keep warehouse/system locations)
if table_exists('stock_location') and column_exists('stock_location', 'is_site_location'):
    if table_exists('stock_rule'):
        cr.execute("""
            DELETE FROM stock_rule
            WHERE location_dest_id IN (SELECT id FROM stock_location WHERE is_site_location = true)
               OR location_src_id IN (SELECT id FROM stock_location WHERE is_site_location = true);
        """)
    cr.execute("DELETE FROM stock_location WHERE is_site_location = true;")
    print(f"  Cleared site stock_location ({cr.rowcount} rows)")

# 4. Products & Vendor Pricelists (preserve core/seed products from base/product/account/stock/purchase)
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

# 5. Customer & Vendor Partners (keep Company, Users, Bank partners, and base/mail seed partners)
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

# 6. Chatter, Activities, Followers & Business Attachments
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

# 7. Reset numbering sequences back to 1 (PO, SPK, Payment, Invoice, Picking)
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
print("=== CLEANUP COMPLETE (Users, COA, Journals & Module Settings Preserved) ===")
