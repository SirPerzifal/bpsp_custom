"""Clean and prepare a fresh demo database for UAT presentation.

This script resets transactional records (POs, Pickings, SPKs, Invoices)
while keeping all master data (users, roles, projects, BoMs, products, Indonesian UoMs)
in a sparkling clean, ready-to-present state.

Usage:
    ./odoo-bin shell -c ./debian/odoo-2.conf -d BPSP_CUSTOM --no-http < addons_custom/bpsp_custom/scripts/clean_and_prepare_demo_db.py
"""
import logging
from odoo import Command

_logger = logging.getLogger(__name__)

TEMP_PASSWORD = 'BpspTemp2026'

print("=== STARTING BPSP CLEAN DATABASE PREPARATION ===")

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
]

for tbl in ordered_tables_to_delete:
    env.cr.execute(f"DELETE FROM {tbl};")
print("Cleaned all transactional tables successfully.")

# Clean up any leftover transactional chatter
env.cr.execute("""
    DELETE FROM mail_message 
    WHERE model IN (
        'purchase.order', 'stock.picking', 'construction.spk', 
        'construction.spk.addendum', 'account.move'
    );
""")
env.cr.execute("""
    DELETE FROM mail_activity 
    WHERE res_model IN (
        'purchase.order', 'stock.picking', 'construction.spk', 
        'construction.spk.addendum', 'account.move'
    );
""")
print("Cleaned transactional mail messages & activities.")

# 2. Clean dummy or extra test projects / tasks
env.cr.execute("""
    DELETE FROM project_task 
    WHERE name ILIKE '%PJT%' OR name ILIKE '%PCT%' OR name ILIKE '%UOM%' 
       OR name ILIKE '%PLR%' OR name ILIKE '%PKL%' OR name ILIKE '%PRR%' 
       OR name ILIKE '%PAD%' OR name ILIKE '%PALT%';
""")
env.cr.execute("""
    DELETE FROM project_project 
    WHERE bpsp_code NOT IN ('Astro', 'VF');
""")
env.cr.commit()
env.invalidate_all()
print("Cleaned test projects and test tasks.")

# Setup superuser environment
admin_user = env['res.users'].sudo().browse(2)
env = env(user=admin_user, su=True)

# 3. Configure Company Settings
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
print("Configured company settings for BPSP Construction.")

# 4. Verify and configure Users & Roles
def ensure_user(name, login, phone_num, group_xmlids):
    user = env['res.users'].search([('login', '=', login)], limit=1)
    groups = env['res.groups'].browse([env.ref(xmlid).id for xmlid in group_xmlids if env.ref(xmlid, raise_if_not_found=False)])
    vals = {
        'name': name,
        'login': login,
        'email': login if not login.endswith('.invalid') else False,
        'phone': phone_num,
        'lang': 'id_ID',
        'tz': 'Asia/Jakarta',
        'group_ids': [Command.link(g.id) for g in groups],
    }
    if user:
        user.write(vals)
    else:
        vals['password'] = TEMP_PASSWORD
        user = env['res.users'].with_context(no_reset_password=True).create(vals)
    user.write({'password': TEMP_PASSWORD})
    return user

david = ensure_user('David Liang', 'vidz991@gmail.com', '082133886698', [
    'project.group_project_manager',
    'bpsp_custom.group_spk_manager',
    'purchase.group_purchase_manager',
    'bpsp_custom.group_rfq_manager',
    'bpsp_custom.group_stock_approver',
    'stock.group_stock_manager',
    'analytic.group_analytic_accounting',
])

elvin = ensure_user('Elvin', 'elvin.procurement@bpsp.invalid', '082268318899', [
    'purchase.group_purchase_user',
    'bpsp_custom.group_admin_project',
    'bpsp_custom.group_product_manager',
    'stock.group_stock_user',
    'bpsp_custom.group_spk_user',
])

ruslan = ensure_user('Ruslan Weng', 'wengcizhen@gmail.com', '085264418488', [
    'project.group_project_manager',
    'bpsp_custom.group_spk_manager',
    'analytic.group_analytic_accounting',
])

farhan = ensure_user('Farhan Aulia Rahman', 'farhan.aulia@bpsp.invalid', '082241160075', [
    'project.group_project_manager',
    'bpsp_custom.group_spk_manager',
])

jani = ensure_user('Jani', 'jani.finance@bpsp.invalid', '081276507077', [
    'account.group_account_invoice',
    'analytic.group_analytic_accounting',
    'purchase.group_purchase_user',
])

# Ensure admin password is known
admin = env.ref('base.user_admin')
admin.write({'password': TEMP_PASSWORD, 'lang': 'id_ID'})
print("Users configured with password:", TEMP_PASSWORD)

# 5. Warehouses & Site Locations
warehouse = env.ref('stock.warehouse0')
warehouse.name = 'Gudang Utama'
parent = warehouse.view_location_id

def ensure_location(name):
    loc = env['stock.location'].search([
        ('name', '=', name),
        ('location_id', '=', parent.id),
    ], limit=1)
    if not loc:
        loc = env['stock.location'].create({
            'name': name,
            'usage': 'internal',
            'location_id': parent.id,
            'company_id': company.id,
            'is_site_location': True,
        })
    else:
        loc.write({'is_site_location': True})
    return loc

loc_astro = ensure_location('Aster Tropika')
loc_vf = ensure_location('Villa Foresta')
print("Site locations verified: Aster Tropika & Villa Foresta.")

# 6. Projects & Units
def setup_project(name, code):
    proj = env['project.project'].search([('bpsp_code', '=', code)], limit=1)
    if not proj:
        proj = env['project.project'].create({
            'name': name,
            'bpsp_code': code,
            'allow_timesheets': True,
            'bpsp_material_tolerance_percent': 5.0,
        })
    else:
        proj.write({
            'name': name,
            'allow_timesheets': True,
            'bpsp_material_tolerance_percent': 5.0,
        })
    if not proj.account_id and hasattr(proj, '_create_analytic_account'):
        proj._create_analytic_account()

    # Stages (Blok A, Blok B)
    stages = {}
    for seq, blk in ((1, 'Blok A'), (2, 'Blok B')):
        stg = env['project.task.type'].search([
            ('name', '=', blk),
            ('project_ids', 'in', proj.id),
        ], limit=1)
        if not stg:
            stg = env['project.task.type'].create({
                'name': blk,
                'sequence': seq,
                'project_ids': [Command.link(proj.id)],
            })
        stages[blk] = stg

    # Units
    unit_configs = [
        ('A', '01', 'a', 'Blok A'),
        ('A', '02', 'a', 'Blok A'),
        ('A', '03', 'a', 'Blok A'),
        ('A', '04', 'a', 'Blok A'),
        ('A', '05', 'a', 'Blok A'),
        ('B', '01', 'b', 'Blok B'),
        ('B', '02', 'b', 'Blok B'),
        ('B', '03', 'b', 'Blok B'),
    ]
    for block, number, unit_type, stg_name in unit_configs:
        task_name = f"{block}-{number}"
        task = env['project.task'].search([
            ('project_id', '=', proj.id),
            ('bpsp_block', '=', block),
            ('bpsp_unit', '=', number),
        ], limit=1)
        values = {
            'name': task_name,
            'project_id': proj.id,
            'bpsp_block': block,
            'bpsp_unit': number,
            'bpsp_unit_type': unit_type,
            'stage_id': stages[stg_name].id,
            'description': f"Pembangunan Rumah Unit {block}-{number} (Type {unit_type.upper()})",
        }
        if task:
            task.write(values)
        else:
            env['project.task'].create(values)
    return proj

proj_astro = setup_project('Aster Tropika', 'Astro')
proj_vf = setup_project('Villa Foresta', 'VF')
print("Projects setup complete with Blok A (Unit 01-05) and Blok B (Unit 01-03).")

# 7. Products and Materials (with UoM)
uom_sak_50 = env.ref('bpsp_custom.uom_sak_50', raise_if_not_found=False)
uom_batang = env.ref('bpsp_custom.uom_batang', raise_if_not_found=False)
uom_ikat_50 = env.ref('bpsp_custom.uom_ikat_50', raise_if_not_found=False)
uom_unit = env.ref('uom.product_uom_unit')
cat_str = env.ref('bpsp_custom.product_category_str')
cat_arc = env.ref('bpsp_custom.product_category_arc')
cat_plb = env.ref('bpsp_custom.product_category_plb')
cat_elc = env.ref('bpsp_custom.product_category_elc')
cat_fin = env.ref('bpsp_custom.product_category_fin')

def ensure_product(code, name, categ, base_uom, sec_uom, price):
    prod = env['product.product'].with_user(admin).search([('default_code', '=', code)], limit=1)
    vals = {
        'name': name,
        'default_code': code,
        'type': 'consu',
        'is_storable': True,
        'purchase_ok': True,
        'sale_ok': False,
        'categ_id': categ.id,
        'uom_id': base_uom.id,
        'standard_price': price,
    }
    if sec_uom:
        vals['uom_ids'] = [Command.set([sec_uom.id])]
    if prod:
        prod.write(vals)
    else:
        prod = env['product.product'].with_user(admin).create(vals)
    return prod

semen = ensure_product('MAT-SMN-50', 'Semen Tiga Roda 50kg', cat_str, uom_sak_50 or uom_unit, False, 68000)
besi10 = ensure_product('MAT-BESI-10', 'Besi Beton 10mm SNI', cat_str, uom_batang or uom_unit, uom_ikat_50, 85000)
bata = ensure_product('MAT-BATA-MRH', 'Bata Merah Standar', cat_str, uom_unit, False, 900)
pasir = ensure_product('MAT-PASIR-TRK', 'Pasir Pasang Cor', cat_str, uom_unit, False, 250000)
cat_tembok = ensure_product('MAT-CAT-WHT', 'Cat Tembok Putih Weathercoat', cat_fin, uom_unit, False, 185000)
pipa_pvc = ensure_product('MAT-PIPA-34', 'Pipa PVC AW 3/4 Inch', cat_plb, uom_unit, False, 42000)
kabel_nym = ensure_product('MAT-KBL-2X15', 'Kabel NYM 2x1.5mm', cat_elc, uom_unit, False, 12500)
keramik = ensure_product('MAT-KRM-60', 'Keramik Granit 60x60 Polished', cat_arc, uom_unit, False, 145000)
print("Standard construction products ensured with Indonesian UoMs.")

# 8. Setup Approved RAB on Aster Tropika
rab_lines = [
    (semen, 500.0, 68000, "Alokasi semen untuk pondasi & struktur Blok A & B"),
    (besi10, 400.0, 85000, "Alokasi pembesian kolom & balok"),
    (bata, 15000.0, 900, "Dinding bata merah"),
    (pasir, 80.0, 250000, "Pasir cor struktur"),
    (cat_tembok, 50.0, 185000, "Pengecatan dasar & finishing"),
    (pipa_pvc, 120.0, 42000, "Instalasi air bersih & kotor"),
    (kabel_nym, 20.0, 12500, "Instalasi elektrikal unit"),
    (keramik, 250.0, 145000, "Lantai utama"),
]

for idx, (prod, qty, est_price, notes) in enumerate(rab_lines, 1):
    env['project.rab.line'].create({
        'sequence': idx,
        'project_id': proj_astro.id,
        'product_id': prod.id,
        'uom_id': prod.uom_id.id,
        'approved_qty': qty,
        'estimated_price': est_price,
        'notes': notes,
    })
print("Aster Tropika Approved RAB lines populated successfully.")

# 9. Setup Initial Stock in Gudang Utama (WH/Stock)
# We seed realistic stock in WH/Stock so that when users test SPK material issue to site, stock is available!
stock_loc = warehouse.lot_stock_id
initial_quantities = [
    (semen, 300.0),
    (besi10, 250.0),
    (bata, 8000.0),
    (pasir, 40.0),
    (cat_tembok, 30.0),
    (pipa_pvc, 80.0),
]

for prod, qty in initial_quantities:
    env['stock.quant']._update_available_quantity(prod, stock_loc, qty)
print("Initial stock quantities placed in Gudang Utama (WH/Stock).")

# 10. Pre-seed Partners (Developer, Vendors, Subcontractors)
# Developer
bcp = env['res.partner'].search([('name', '=', 'PT BCP')], limit=1)
if not bcp:
    bcp = env['res.partner'].create({
        'name': 'PT BCP',
        'is_company': True,
        'customer_rank': 1,
        'street': 'Jl. Jenderal Sudirman Kav. 52-53',
        'city': 'Jakarta Selatan',
        'comment': 'Developer / Pemberi Kerja Proyek Perumahan PT BPSP',
    })

# Vendors / Subcontractors
vendors_data = [
    ('CV Sumber Berkah Material', 'Supplier semen, pasir, dan batu split', 'Pak Joko (08123456789)'),
    ('PT Baja Utama Indonesia', 'Distributor besi beton SNI & wiremesh', 'Ibu Maya (08129876543)'),
    ('Mandor Sukirno (Subkon Struktur)', 'Subkontraktor pembesian, bekisting & cor', 'Pak Sukirno (08137788990)'),
    ('Mandor Wawan (Subkon Finishing)', 'Subkontraktor pasangan bata, plester & aci', 'Pak Wawan (08135544332)'),
]

for vname, vnote, vcontact in vendors_data:
    p = env['res.partner'].search([('name', '=', vname)], limit=1)
    if not p:
        env['res.partner'].create({
            'name': vname,
            'supplier_rank': 1,
            'is_company': True,
            'comment': f"{vnote}. Kontak: {vcontact}",
        })
print("Partners (Developer PT BCP, Vendors, Subcontractors) verified.")

env.cr.commit()
print("=== FRESH DEMO DATABASE PREPARATION COMPLETED SUCCESSFULLY! ===")
