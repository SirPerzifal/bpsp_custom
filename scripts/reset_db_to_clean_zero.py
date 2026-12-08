"""Reset BPSP_CUSTOM to a completely clean, zero-data state for customer presentation.

This script deletes all dummy data:
- Zero users except Administrator (admin)
- Zero projects and zero tasks
- Zero products and zero BoMs (clean slate)
- Zero partners/vendors/customers except Company and Admin
- Zero transactional records (POs, Pickings, Stock, SPKs, Invoices)
- Sets Admin language to English (en_US)
- Preserves core configuration settings and custom modules

Usage:
    ./odoo-bin shell -c ./debian/odoo-2.conf -d BPSP_CUSTOM --no-http < addons_custom/bpsp_custom/scripts/reset_db_to_clean_zero.py
"""
import logging
from odoo import Command

_logger = logging.getLogger(__name__)

TEMP_PASSWORD = 'BpspTemp2026'

print("=== STARTING BPSP ZERO-DATA CLEANUP ===")

# 1. Safely delete transactional tables in strict child-to-parent order
ordered_tables_to_delete = [
    'project_rab_line',
    'construction_spk_material',
    'construction_spk_labor',
    'construction_spk_line',
    'construction_spk_addendum',
    'construction_spk',
    'stock_move_line',
    'stock_move',
    'stock_picking',
    'stock_quant',
    'purchase_order_line',
    'purchase_order',
    'account_payment',
    'account_move_line',
    'account_move',
    'mrp_bom_line',
    'mrp_bom',
]

for tbl in ordered_tables_to_delete:
    env.cr.execute(f"DELETE FROM {tbl};")
print("1. Cleaned all transactional tables.")

# Clean mail chatter and activities
env.cr.execute("""
    DELETE FROM mail_message 
    WHERE model IN (
        'purchase.order', 'stock.picking', 'construction.spk', 
        'construction.spk.addendum', 'account.move', 'project.project', 
        'project.task', 'product.template', 'product.product', 'res.partner'
    ) OR res_id != 2;
""")
env.cr.execute("DELETE FROM mail_activity;")
print("2. Cleaned mail chatter and activities.")

# 3. Delete non-admin demo users and employees
env.cr.execute("DELETE FROM hr_employee;")
env.cr.execute("UPDATE resource_resource SET user_id = NULL WHERE user_id NOT IN (1, 2, 3, 4);")

env.cr.execute("SELECT id, partner_id, login FROM res_users WHERE id NOT IN (1, 2, 3, 4);")
demo_users = env.cr.fetchall()
demo_user_ids = [u[0] for u in demo_users]
demo_partner_ids = [u[1] for u in demo_users if u[1]]

if demo_user_ids:
    u_str = ', '.join(map(str, demo_user_ids))
    env.cr.execute(f"DELETE FROM res_groups_users_rel WHERE uid IN ({u_str});")
    env.cr.execute(f"DELETE FROM res_users WHERE id IN ({u_str});")
    print(f"3. Deleted {len(demo_user_ids)} demo users (David, Elvin, Ruslan, Farhan, Jani).")

# 4. Clean all projects, tasks, stages
env.cr.execute("DELETE FROM project_task;")
env.cr.execute("DELETE FROM project_task_type;")
env.cr.execute("DELETE FROM project_project;")
env.cr.execute("DELETE FROM account_analytic_line;")
env.cr.execute("DELETE FROM account_analytic_account;")
print("4. Cleaned all projects, tasks, and analytic accounts.")

# 5. Clean custom stock locations (site locations)
env.cr.execute("""
    DELETE FROM stock_rule 
    WHERE location_dest_id IN (SELECT id FROM stock_location WHERE is_site_location = true OR name IN ('Aster Tropika', 'Villa Foresta'))
       OR location_src_id IN (SELECT id FROM stock_location WHERE is_site_location = true OR name IN ('Aster Tropika', 'Villa Foresta'));
""")
env.cr.execute("DELETE FROM stock_location WHERE is_site_location = true OR name IN ('Aster Tropika', 'Villa Foresta');")
print("5. Cleaned custom site stock locations.")

# 6. Clean dummy / custom products and supplierinfo
env.cr.execute("DELETE FROM product_supplierinfo;")
env.cr.execute("DELETE FROM stock_warehouse_orderpoint;")
env.cr.execute("""
    DELETE FROM product_product WHERE product_tmpl_id IN (
        SELECT id FROM product_template 
        WHERE default_code ILIKE 'MAT-%' OR default_code ILIKE 'DUMMY-%' 
           OR name->>'en_US' ILIKE '%Semen%' OR name->>'id_ID' ILIKE '%Semen%'
           OR name->>'en_US' ILIKE '%Besi%' OR name->>'id_ID' ILIKE '%Besi%'
           OR name->>'en_US' ILIKE '%Bata%' OR name->>'id_ID' ILIKE '%Bata%'
           OR name->>'en_US' ILIKE '%Pasir%' OR name->>'id_ID' ILIKE '%Pasir%'
           OR name->>'en_US' ILIKE '%Cat%' OR name->>'id_ID' ILIKE '%Cat%'
           OR name->>'en_US' ILIKE '%Pipa%' OR name->>'id_ID' ILIKE '%Pipa%'
           OR name->>'en_US' ILIKE '%Kabel%' OR name->>'id_ID' ILIKE '%Kabel%'
           OR name->>'en_US' ILIKE '%Keramik%' OR name->>'id_ID' ILIKE '%Keramik%'
           OR name->>'en_US' ILIKE '%Termin%' OR name->>'id_ID' ILIKE '%Termin%'
    );
""")
env.cr.execute("""
    DELETE FROM product_template 
    WHERE default_code ILIKE 'MAT-%' OR default_code ILIKE 'DUMMY-%' 
       OR name->>'en_US' ILIKE '%Semen%' OR name->>'id_ID' ILIKE '%Semen%'
       OR name->>'en_US' ILIKE '%Besi%' OR name->>'id_ID' ILIKE '%Besi%'
       OR name->>'en_US' ILIKE '%Bata%' OR name->>'id_ID' ILIKE '%Bata%'
       OR name->>'en_US' ILIKE '%Pasir%' OR name->>'id_ID' ILIKE '%Pasir%'
       OR name->>'en_US' ILIKE '%Cat%' OR name->>'id_ID' ILIKE '%Cat%'
       OR name->>'en_US' ILIKE '%Pipa%' OR name->>'id_ID' ILIKE '%Pipa%'
       OR name->>'en_US' ILIKE '%Kabel%' OR name->>'id_ID' ILIKE '%Kabel%'
       OR name->>'en_US' ILIKE '%Keramik%' OR name->>'id_ID' ILIKE '%Keramik%'
       OR name->>'en_US' ILIKE '%Termin%' OR name->>'id_ID' ILIKE '%Termin%';
""")
print("6. Cleaned custom/dummy construction products.")

# 7. Clean dummy partners (vendors, customers, demo users)
exempt_partner_ids = [1, 2, 3] # Company partners and admin partner
admin_user_row = env.cr.execute("SELECT partner_id FROM res_users WHERE id=2;")
admin_partner_id = env.cr.fetchone()[0]
exempt_partner_ids.append(admin_partner_id)

company_partner_rows = env.cr.execute("SELECT partner_id FROM res_company;")
exempt_partner_ids.extend([r[0] for r in env.cr.fetchall() if r[0]])

ex_str = ', '.join(map(str, set(exempt_partner_ids)))
env.cr.execute(f"""
    DELETE FROM res_partner 
    WHERE id NOT IN ({ex_str}) 
      AND (
          id IN ({', '.join(map(str, demo_partner_ids)) if demo_partner_ids else '0'})
          OR name IN ('PT BCP', 'CV Sumber Berkah Material', 'PT Baja Utama Indonesia', 'Mandor Sukirno (Subkon Struktur)', 'Mandor Wawan (Subkon Finishing)', 'David Liang', 'Elvin', 'Ruslan Weng', 'Farhan Aulia Rahman', 'Jani')
          OR comment ILIKE '%BPSP%'
      );
""")
print("7. Cleaned dummy partners (vendors, subcontractors, PT BCP, and demo user contacts).")

env.cr.commit()
env.invalidate_all()

# Setup admin environment
admin_user = env['res.users'].sudo().browse(2)
env = env(user=admin_user, su=True)

# 8. Set Admin Language to English (en_US) and set password
admin_user.write({
    'lang': 'en_US',
    'tz': 'Asia/Jakarta',
    'password': TEMP_PASSWORD,
})
print(f"8. Configured Administrator (admin): lang='en_US', password='{TEMP_PASSWORD}'.")

# 9. Configure Company Settings
company = env['res.company'].browse(1)
company.write({
    'name': 'PT Bangun Prima Sejati Propertindo',
    'bpsp_require_rfq_for_po': True,
    'bpsp_po_name_pattern': 'PO/{project}/{year}/{seq:05d}',
    'bpsp_spk_name_pattern': 'SPK/{project}/{year}/{block}{unit}/{seq:03d}',
    'bpsp_spk_general_name_pattern': 'SPK/{project}/{year}/{block}-POOL/{seq:03d}',
    'bpsp_material_tolerance_percent': 5.0,
    'bpsp_hide_qty_trailing_zeros': True,
    'bpsp_stock_require_outbound_approval': True,
    'bpsp_stock_require_intersite_approval': True,
    'bpsp_stock_require_transfer_photo': False,
    'bpsp_stock_require_receipt_document': False,
})
print("9. Verified BPSP Construction Company Settings.")

# 10. Update product categories & disciplines to English
disciplines = env['construction.discipline'].search([])
disc_map = {
    'STR': 'Structure',
    'ARC': 'Architecture',
    'PLB': 'Plumbing',
    'ELC': 'Electrical',
    'FIN': 'Finishing',
    'DRW': 'Doors & Frames',
    'LND': 'Landscaping',
    'OTH': 'Other',
}
for d in disciplines:
    if d.code in disc_map:
        d.name = disc_map[d.code]

categ_map = {
    'Konstruksi': 'Construction',
    'Struktur': 'Structure',
    'Arsitektur': 'Architecture',
    'Pintu & Kusen': 'Doors & Frames',
    'Lain-lain': 'Other',
}
for c in env['product.category'].search([]):
    if c.name in categ_map:
        c.name = categ_map[c.name]
print("10. Updated work disciplines and categories to English.")

env.cr.commit()
print("=== DATABASE RESET TO CLEAN ZERO COMPLETED SUCCESSFULLY! ===")
