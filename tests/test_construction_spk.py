from odoo import Command
from odoo.exceptions import AccessError, RedirectWarning, UserError, ValidationError
from odoo.tests import HttpCase, tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestBpspQtyFormat(TransactionCase):

    def test_qweb_float_strips_trailing_zeros(self):
        self.env.company.bpsp_hide_qty_trailing_zeros = True
        html = self.env['ir.qweb.field.float'].value_to_html(10.0, {'precision': 2})
        self.assertEqual(html.replace('\u200b', ''), '10')
        html = self.env['ir.qweb.field.float'].value_to_html(10.5, {'precision': 2})
        self.assertIn('10', html)
        self.assertNotIn('00', html.replace('10', '', 1))


@tagged('post_install', '-at_install')
class TestConstructionSPK(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.bpsp_require_spk_4_signatures = False
        cls.project = cls.env['project.project'].create({
            'name': 'Test Aster',
            'bpsp_code': 'AT',
        })
        cls.task = cls.env['project.task'].create({
            'name': 'A-01',
            'project_id': cls.project.id,
            'bpsp_block': 'A',
            'bpsp_unit': '01',
            'bpsp_unit_type': 'a',
        })
        cls.discipline = cls.env.ref('bpsp_custom.discipline_str')
        cls.partner = cls.env['res.partner'].create({'name': 'CV Test Subkon'})

    def test_spk_number_and_totals(self):
        spk = self.env['construction.spk'].create({
            'project_id': self.project.id,
            'task_id': self.task.id,
            'discipline_id': self.discipline.id,
            'partner_id': self.partner.id,
            'date_start': '2026-09-12',
            'date_end': '2026-09-30',
            'line_ids': [(0, 0, {
                'name': 'Pasang bata',
                'qty': 2,
                'price_bahan': 100000,
            })],
        })
        self.assertEqual(spk.block, 'A')
        self.assertEqual(spk.unit, '01')
        self.assertEqual(spk.total_work_value, 200000)
        spk.action_confirm()
        self.assertTrue(spk.name.startswith('SPK/AT/'))
        self.assertIn('A01', spk.name)

    def test_bom_wizard_loads_materials(self):
        finished = self.env['product.product'].create({'name': 'Rumah Test', 'type': 'consu'})
        component = self.env['product.product'].create({
            'name': 'Bata Test',
            'type': 'consu',
            'is_storable': True,
            'standard_price': 1500,
        })
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': finished.product_tmpl_id.id,
            'product_qty': 1,
            'bom_line_ids': [(0, 0, {'product_id': component.id, 'product_qty': 10})],
        })
        spk = self.env['construction.spk'].create({
            'project_id': self.project.id,
            'task_id': self.task.id,
            'discipline_id': self.discipline.id,
            'partner_id': self.partner.id,
            'date_start': '2026-09-12',
            'date_end': '2026-09-30',
            'line_ids': [(0, 0, {'name': 'Kerja', 'qty': 1, 'unit_price': 1})],
        })
        wizard = self.env['spk.bom.wizard'].create({
            'spk_id': spk.id,
            'bom_id': bom.id,
            'quantity': 2,
        })
        wizard.action_load_materials()
        self.assertEqual(len(spk.material_ids), 1)
        self.assertEqual(spk.material_ids.planned_qty, 20)

    def test_issue_materials_links_stock_move(self):
        product = self.env['product.product'].create({
            'name': 'Semen Test',
            'type': 'consu',
            'is_storable': True,
            'standard_price': 50000,
        })
        site = self.env.ref('bpsp_custom.stock_location_site')
        spk = self.env['construction.spk'].create({
            'project_id': self.project.id,
            'task_id': self.task.id,
            'discipline_id': self.discipline.id,
            'partner_id': self.partner.id,
            'date_start': '2026-09-12',
            'date_end': '2026-09-30',
            'site_location_id': site.id,
            'line_ids': [(0, 0, {'name': 'Kerja', 'qty': 1, 'price_bahan': 1})],
            'material_ids': [(0, 0, {
                'product_id': product.id,
                'planned_qty': 5,
                'uom_id': product.uom_id.id,
                'unit_cost': 50000,
            })],
        })
        spk.action_confirm()
        action = spk.action_issue_materials()
        self.assertEqual(action['res_model'], 'stock.picking')
        self.assertTrue(spk.material_ids.move_id)
        picking = self.env['stock.picking'].browse(action['res_id'])
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
        picking.button_validate()
        self.assertEqual(spk.material_ids.actual_qty, 5)


@tagged('post_install', '-at_install')
class TestProductCreateACL(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.bpsp_require_spk_4_signatures = False
        group_user = cls.env.ref('base.group_user')
        group_purchase_user = cls.env.ref('purchase.group_purchase_user')
        group_product_manager = cls.env.ref('product.group_product_manager')
        group_admin_project = cls.env.ref('bpsp_custom.group_admin_project')

        cls.user_procurement = cls.env['res.users'].create({
            'name': 'Procurement Test User',
            'login': 'procurement_test_user@bpsp.invalid',
            'email': 'procurement_test_user@bpsp.invalid',
            'group_ids': [Command.set([group_user.id, group_purchase_user.id, group_product_manager.id])],
        })

        cls.user_admin_project = cls.env['res.users'].create({
            'name': 'Admin Project Test User',
            'login': 'admin_project_test_user@bpsp.invalid',
            'email': 'admin_project_test_user@bpsp.invalid',
            'group_ids': [Command.set([group_user.id, group_admin_project.id])],
        })

    def test_procurement_cannot_create_product_template(self):
        self.assertFalse(
            self.env['product.template'].with_user(self.user_procurement).has_access('create')
        )
        with self.assertRaises(AccessError):
            self.env['product.template'].with_user(self.user_procurement).create({
                'name': 'Bata Merah Non Admin',
                'type': 'consu',
            })

    def test_procurement_cannot_create_product_product(self):
        self.assertFalse(
            self.env['product.product'].with_user(self.user_procurement).has_access('create')
        )
        with self.assertRaises(AccessError):
            self.env['product.product'].with_user(self.user_procurement).create({
                'name': 'Pasir Pasang Non Admin',
                'type': 'consu',
            })

    def test_admin_project_can_create_product(self):
        self.assertTrue(
            self.env['product.template'].with_user(self.user_admin_project).has_access('create')
        )
        tmpl = self.env['product.template'].with_user(self.user_admin_project).create({
            'name': 'Semen Gresik Admin Project',
            'type': 'consu',
        })
        self.assertTrue(tmpl.id)
        self.assertTrue(tmpl.product_variant_id)


@tagged('post_install', '-at_install')
class TestBpspPurchaseApproval(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.bpsp_require_spk_4_signatures = False
        group_user = cls.env.ref('base.group_user')
        group_purchase_user = cls.env.ref('purchase.group_purchase_user')
        group_rfq_manager = cls.env.ref('bpsp_custom.group_rfq_manager')
        group_admin_project = cls.env.ref('bpsp_custom.group_admin_project')

        cls.user_procurement = cls.env['res.users'].create({
            'name': 'Procurement Staff',
            'login': 'procurement_approval_test@bpsp.invalid',
            'email': 'procurement_approval_test@bpsp.invalid',
            'group_ids': [Command.set([group_user.id, group_purchase_user.id])],
        })

        cls.user_rfq_manager = cls.env['res.users'].create({
            'name': 'David Manager',
            'login': 'david_manager_approval_test@bpsp.invalid',
            'email': 'david_manager_approval_test@bpsp.invalid',
            'group_ids': [Command.set([group_user.id, group_rfq_manager.id])],
        })

        cls.user_admin_project = cls.env['res.users'].create({
            'name': 'Elvin Admin Project',
            'login': 'elvin_admin_approval_test@bpsp.invalid',
            'email': 'elvin_admin_approval_test@bpsp.invalid',
            'group_ids': [Command.set([group_user.id, group_admin_project.id])],
        })

        cls.vendor = cls.env['res.partner'].create({'name': 'Vendor Approval Test'})
        cls.product = cls.env['product.product'].create({
            'name': 'Besi Beton Approval Test',
            'type': 'consu',
            'is_storable': True,
            'standard_price': 85000,
        })
        cls.env.company.bpsp_require_rfq_for_po = True

    def _create_test_rfq(self, user=None):
        env = self.env if user is None else self.env(user=user)
        return env['purchase.order'].create({
            'partner_id': self.vendor.id,
            'order_line': [(0, 0, {
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': 10,
                'price_unit': 85000,
            })],
        })

    def test_01_procurement_cannot_confirm_rfq_directly(self):
        po = self._create_test_rfq(self.user_procurement)
        self.assertEqual(po.state, 'draft')
        with self.assertRaises(UserError):
            po.with_user(self.user_procurement).button_confirm()

    def test_02_procurement_cannot_approve_rfq(self):
        po = self._create_test_rfq(self.user_procurement)
        with self.assertRaises(AccessError):
            po.with_user(self.user_procurement).action_bpsp_approve_rfq()

    def test_03_rfq_manager_can_approve_rfq(self):
        po = self._create_test_rfq(self.user_procurement)
        po.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        self.assertEqual(po.state, 'to approve')
        self.assertTrue(po.bpsp_rfq_approved)
        self.assertEqual(po.bpsp_rfq_approved_by, self.user_rfq_manager)
        self.assertFalse(po.bpsp_po_approved)

    def test_04_rfq_manager_cannot_approve_po(self):
        po = self._create_test_rfq(self.user_procurement)
        po.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        self.assertEqual(po.state, 'to approve')
        with self.assertRaises(AccessError):
            po.with_user(self.user_rfq_manager).button_approve()

    def test_05_admin_project_can_approve_po_and_confirm(self):
        po = self._create_test_rfq(self.user_procurement)
        po.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        self.assertEqual(po.state, 'to approve')
        po.with_user(self.user_admin_project).button_approve()
        self.assertEqual(po.state, 'purchase')
        self.assertTrue(po.bpsp_po_approved)
        self.assertEqual(po.bpsp_po_approved_by, self.user_admin_project)
        self.assertTrue(po.picking_ids)

    def test_06_button_draft_resets_approvals(self):
        po = self._create_test_rfq(self.user_procurement)
        po.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        self.assertEqual(po.state, 'to approve')
        po.button_cancel()
        po.button_draft()
        self.assertEqual(po.state, 'draft')
        self.assertFalse(po.bpsp_rfq_approved)
        self.assertFalse(po.bpsp_po_approved)

    def test_07_direct_po_creation_blocked(self):
        with self.assertRaises(UserError):
            self.env['purchase.order'].with_user(self.user_procurement).create({
                'partner_id': self.vendor.id,
                'state': 'purchase',
                'order_line': [(0, 0, {
                    'name': self.product.name,
                    'product_id': self.product.id,
                    'product_qty': 5,
                    'price_unit': 85000,
                })],
            })

    def test_08_po_number_pattern_generation(self):
        project_at = self.env['project.project'].create({
            'name': 'Aster Tropika Pattern Test',
            'bpsp_code': 'AT',
        })
        po1 = self.env['purchase.order'].with_user(self.user_procurement).create({
            'partner_id': self.vendor.id,
            'project_id': project_at.id,
            'order_line': [(0, 0, {
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': 2,
                'price_unit': 85000,
            })],
        })
        po1.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        year = (po1.date_order or fields.Datetime.now()).year
        self.assertTrue(po1.name.startswith(f"PO/AT/{year}/"))
        self.assertTrue(po1.name.endswith("00001"))

        po2 = self.env['purchase.order'].with_user(self.user_procurement).create({
            'partner_id': self.vendor.id,
            'project_id': project_at.id,
            'order_line': [(0, 0, {
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': 3,
                'price_unit': 85000,
            })],
        })
        po2.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        self.assertTrue(po2.name.startswith(f"PO/AT/{year}/"))
        self.assertTrue(po2.name.endswith("00002"))

    def test_09_po_number_pattern_custom_settings(self):
        self.env.company.bpsp_po_name_pattern = 'PO/BPSP/{year}/{seq:04d}'
        po = self.env['purchase.order'].with_user(self.user_procurement).create({
            'partner_id': self.vendor.id,
            'order_line': [(0, 0, {
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': 1,
                'price_unit': 85000,
            })],
        })
        po.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        year = (po.date_order or fields.Datetime.now()).year
        self.assertTrue(po.name.startswith(f"PO/BPSP/{year}/"))
        self.assertTrue(po.name.endswith("0001"))

    def test_10_project_rab_lines_and_purchase_cap(self):
        project = self.env['project.project'].create({
            'name': 'Proyek RAB Cap Test',
            'bpsp_code': 'RAB',
        })
        rab_line = self.env['project.rab.line'].create({
            'project_id': project.id,
            'product_id': self.product.id,
            'approved_qty': 100.0,
            'estimated_price': 85000,
        })
        self.assertEqual(rab_line.remaining_qty, 100.0)

        # 1. PO 1: Request 60 units (valid)
        po1 = self.env['purchase.order'].with_user(self.user_procurement).create({
            'partner_id': self.vendor.id,
            'project_id': project.id,
            'order_line': [(0, 0, {
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': 60,
                'price_unit': 85000,
            })],
        })
        po1.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        self.assertEqual(po1.state, 'to approve')

        # Check RAB usage
        rab_line.invalidate_recordset()
        self.assertEqual(rab_line.purchased_qty, 60.0)
        self.assertEqual(rab_line.remaining_qty, 40.0)

        # 2. PO 2: Request 50 units (exceeds remaining 40) -> must raise ValidationError
        with self.assertRaises(ValidationError):
            self.env['purchase.order'].with_user(self.user_procurement).create({
                'partner_id': self.vendor.id,
                'project_id': project.id,
                'order_line': [(0, 0, {
                    'name': self.product.name,
                    'product_id': self.product.id,
                    'product_qty': 50,
                    'price_unit': 85000,
                })],
            })

        # 3. PO 2: Request 40 units (exact remaining quota) -> valid
        po2 = self.env['purchase.order'].with_user(self.user_procurement).create({
            'partner_id': self.vendor.id,
            'project_id': project.id,
            'order_line': [(0, 0, {
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': 40,
                'price_unit': 85000,
            })],
        })
        po2.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        rab_line.invalidate_recordset()
        self.assertEqual(rab_line.purchased_qty, 100.0)
        self.assertEqual(rab_line.remaining_qty, 0.0)

    def test_11_project_rab_unlisted_product_blocked(self):
        project = self.env['project.project'].create({
            'name': 'Proyek Unlisted Product Test',
            'bpsp_code': 'UNL',
        })
        self.env['project.rab.line'].create({
            'project_id': project.id,
            'product_id': self.product.id,
            'approved_qty': 50.0,
        })
        other_product = self.env['product.product'].create({
            'name': 'Cat Minyak Unlisted Test',
            'type': 'consu',
        })
        with self.assertRaises(ValidationError):
            self.env['purchase.order'].with_user(self.user_procurement).create({
                'partner_id': self.vendor.id,
                'project_id': project.id,
                'order_line': [(0, 0, {
                    'name': other_product.name,
                    'product_id': other_product.id,
                    'product_qty': 10,
                    'price_unit': 120000,
                })],
            })

    def test_12_project_rab_cancel_restores_quota(self):
        project = self.env['project.project'].create({
            'name': 'Proyek Cancel Restores Quota Test',
            'bpsp_code': 'CRQ',
        })
        rab_line = self.env['project.rab.line'].create({
            'project_id': project.id,
            'product_id': self.product.id,
            'approved_qty': 80.0,
        })
        po = self.env['purchase.order'].with_user(self.user_procurement).create({
            'partner_id': self.vendor.id,
            'project_id': project.id,
            'order_line': [(0, 0, {
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': 50,
                'price_unit': 85000,
            })],
        })
        po.with_user(self.user_rfq_manager).action_bpsp_approve_rfq()
        rab_line.invalidate_recordset()
        self.assertEqual(rab_line.remaining_qty, 30.0)

        # Cancel the PO
        po.button_cancel()
        rab_line.invalidate_recordset()
        self.assertEqual(rab_line.purchased_qty, 0.0)
        self.assertEqual(rab_line.remaining_qty, 80.0)

    def test_13_spk_tenaga_subkon_tracking_only(self):
        """P1-B04: Tenaga subkon is tracking only; amount is excluded from budget cost calculations."""
        project = self.env['project.project'].create({
            'name': 'Proyek Subkon Test',
            'bpsp_code': 'SBK',
        })
        task = self.env['project.task'].create({
            'name': 'Unit Test 01',
            'project_id': project.id,
        })
        discipline = self.env.ref('bpsp_custom.discipline_str')
        uom_unit = self.env.ref('uom.product_uom_unit')
        spk = self.env['construction.spk'].create({
            'project_id': project.id,
            'task_id': task.id,
            'discipline_id': discipline.id,
            'partner_id': self.vendor.id,
            'date_start': '2026-11-16',
            'date_end': '2026-11-30',
            'line_ids': [(0, 0, {
                'name': 'Pekerjaan Pondasi Sloof',
                'qty': 10.0,
                'uom_id': uom_unit.id,
                'price_upah': 500000.0,
            })],
            'material_ids': [(0, 0, {
                'product_id': self.product.id,
                'planned_qty': 20.0,
                'actual_qty': 10.0,
                'unit_cost': 85000.0,
            })],
        })
        # Check initial budget & actual
        self.assertEqual(spk.budget_total, 5000000.0 + (20.0 * 85000.0))
        self.assertEqual(spk.actual_material_cost, 10.0 * 85000.0)
        self.assertEqual(spk.actual_total, spk.actual_material_cost)

        # Add labor subkon tracking line with an amount
        self.env['construction.spk.labor'].create({
            'spk_id': spk.id,
            'partner_id': self.vendor.id,
            'worker_name': 'Pak Budi (Tukang)',
            'hours': 8.0,
            'amount': 250000.0,
        })
        spk.invalidate_recordset()

        # labor amount must NOT inflate actual_total (tracking only)
        self.assertEqual(spk.actual_total, spk.actual_material_cost)
        self.assertEqual(spk.budget_variance, spk.budget_total - spk.actual_material_cost)

    def test_14_purchase_order_line_project_and_grouping(self):
        """P1-B07: Purchase order line inherits project_id and action/menu exists with groupby_product."""
        project = self.env['project.project'].create({
            'name': 'Proyek POL Test',
            'bpsp_code': 'POL',
        })
        po = self.env['purchase.order'].with_user(self.user_procurement).create({
            'partner_id': self.vendor.id,
            'project_id': project.id,
            'order_line': [(0, 0, {
                'name': self.product.name,
                'product_id': self.product.id,
                'product_qty': 5,
                'price_unit': 85000,
            })],
        })
        line = po.order_line[0]
        self.assertEqual(line.project_id, project)

        # Verify action exists and has search_default_groupby_product
        action = self.env.ref('bpsp_custom.action_purchase_order_line_by_product')
        self.assertEqual(action.res_model, 'purchase.order.line')
        self.assertIn("'search_default_groupby_product': 1", action.context)

        # Verify menu item exists
        menu = self.env.ref('bpsp_custom.menu_purchase_order_line_by_product')
        self.assertEqual(menu.action.id, action.id)

    def test_15_stock_export_templates_available(self):
        """P1-B09: Saved export template for stock.quant and product.product are loaded in system."""
        tmpl_quant = self.env.ref('bpsp_custom.export_stock_quant_on_hand_template')
        self.assertEqual(tmpl_quant.resource, 'stock.quant')
        quant_fields = tmpl_quant.export_fields.mapped('name')
        self.assertIn('product_id', quant_fields)
        self.assertIn('location_id', quant_fields)
        self.assertIn('quantity', quant_fields)
        self.assertIn('available_quantity', quant_fields)

        tmpl_prod = self.env.ref('bpsp_custom.export_product_stock_template')
        self.assertEqual(tmpl_prod.resource, 'product.product')
        prod_fields = tmpl_prod.export_fields.mapped('name')
        self.assertIn('default_code', prod_fields)
        self.assertIn('qty_available', prod_fields)

    def test_16_spk_addendum_creation_and_history(self):
        """P1-B06: Addendum creation via wizard increments sequence, preserves history, and updates end date & totals."""
        from datetime import date, timedelta
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        project = self.env['project.project'].create({'name': 'Project Addendum Test', 'bpsp_code': 'PAD'})
        task = self.env['project.task'].create({
            'name': 'Unit PAD-01',
            'project_id': project.id,
            'bpsp_block': 'P',
            'bpsp_unit': '01',
        })
        spk = self.env['construction.spk'].create({
            'project_id': project.id,
            'task_id': task.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-10-01',
            'date_end': '2026-10-20',
            'line_ids': [(0, 0, {
                'name': 'Pekerjaan Utama',
                'qty': 1,
                'price_bahan': 10000000,
            })],
        })
        spk.action_confirm()
        self.assertEqual(spk.total_work_value, 10000000)
        self.assertEqual(spk.grand_total, 10000000)
        self.assertEqual(spk.addendum_count, 0)
        initial_end = spk.date_end

        # Create Addendum #01 via wizard
        wizard1 = self.env['spk.addendum.wizard'].create({
            'spk_id': spk.id,
            'date': '2026-10-15',
            'subject': 'Pekerjaan Tambahan Pondasi',
            'description': 'Penambahan kedalaman bore pile dan waktu pengerjaan 5 hari.',
            'amount_change': 2000000,
            'days_change': 5,
        })
        res1 = wizard1.action_create_addendum()
        addendum1 = self.env['construction.spk.addendum'].browse(res1['res_id'])

        self.assertEqual(addendum1.name, 'Addendum #01')
        self.assertEqual(addendum1.sequence, 1)
        self.assertEqual(addendum1.spk_id, spk)
        self.assertEqual(addendum1.project_id, project)
        self.assertEqual(addendum1.amount_change, 2000000)
        self.assertEqual(addendum1.days_change, 5)
        self.assertEqual(addendum1.previous_amount, 10000000)
        self.assertEqual(addendum1.new_amount, 12000000)
        self.assertEqual(spk.date_end, initial_end + timedelta(days=5))
        self.assertEqual(spk.addendum_count, 1)
        self.assertEqual(spk.addendum_amount, 2000000)
        self.assertEqual(spk.grand_total, 12000000)
        self.assertEqual(spk.budget_total, 12000000)

        # Create Addendum #02 via wizard
        wizard2 = self.env['spk.addendum.wizard'].create({
            'spk_id': spk.id,
            'date': '2026-10-22',
            'subject': 'Pekerjaan Dinding Tambahan',
            'description': 'Pemasangan dinding bata tambahan di area belakang.',
            'amount_change': 1500000,
            'days_change': 3,
        })
        res2 = wizard2.action_create_addendum()
        addendum2 = self.env['construction.spk.addendum'].browse(res2['res_id'])

        self.assertEqual(addendum2.name, 'Addendum #02')
        self.assertEqual(addendum2.sequence, 2)
        self.assertEqual(spk.date_end, initial_end + timedelta(days=8))
        self.assertEqual(spk.addendum_count, 2)
        self.assertEqual(spk.addendum_amount, 3500000)
        self.assertEqual(spk.grand_total, 13500000)

    def test_17_project_spk_addenda_lines(self):
        """P1-B06: Addenda records are visible as lines on project.project with proper counts."""
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        project = self.env['project.project'].create({'name': 'Project Addendum Lines Test', 'bpsp_code': 'PALT'})
        task = self.env['project.task'].create({
            'name': 'Unit PALT-01',
            'project_id': project.id,
            'bpsp_block': 'B',
            'bpsp_unit': '05',
        })
        spk = self.env['construction.spk'].create({
            'project_id': project.id,
            'task_id': task.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-30',
            'line_ids': [(0, 0, {'name': 'Scope 1', 'qty': 1, 'price_bahan': 5000000})],
        })
        spk.action_confirm()

        self.assertEqual(project.spk_addendum_count, 0)
        self.assertFalse(project.spk_addendum_ids)

        addendum = self.env['construction.spk.addendum'].create({
            'spk_id': spk.id,
            'date': '2026-11-10',
            'subject': 'Scope adjustment',
            'description': 'Additional material specs.',
            'amount_change': 500000,
            'days_change': 2,
        })

        self.assertEqual(project.spk_addendum_count, 1)
        self.assertIn(addendum, project.spk_addendum_ids)
        self.assertEqual(addendum.block, 'B')
        self.assertEqual(addendum.unit, '05')

        # Test project action
        action = project.action_view_spk_addenda()
        self.assertEqual(action['res_model'], 'construction.spk.addendum')
        self.assertIn(('project_id', '=', project.id), action['domain'])

    def test_18_spk_addendum_report_render(self):
        """P1-B06: SPK Addendum PDF report renders cleanly without QWeb evaluation errors."""
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        project = self.env['project.project'].create({'name': 'Project Report Test', 'bpsp_code': 'PRT'})
        task = self.env['project.task'].create({
            'name': 'Unit PRT-01',
            'project_id': project.id,
            'bpsp_block': 'C',
            'bpsp_unit': '03',
        })
        spk = self.env['construction.spk'].create({
            'project_id': project.id,
            'task_id': task.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'line_ids': [(0, 0, {'name': 'Scope A', 'qty': 1, 'price_bahan': 2000000})],
        })
        spk.action_confirm()

        addendum = self.env['construction.spk.addendum'].create({
            'spk_id': spk.id,
            'date': '2026-11-10',
            'subject': 'Scope Revision 1',
            'description': 'Detailed clause and specification change.',
            'amount_change': 300000,
            'days_change': 4,
        })

        report_action = self.env.ref('bpsp_custom.action_report_spk_addendum')
        html = report_action._render_qweb_html('bpsp_custom.report_spk_addendum', addendum.ids)[0]
        self.assertIn('ADDENDUM SURAT PERINTAH KERJA', str(html))
        self.assertIn('Addendum #01', str(html))
        self.assertIn('Scope Revision 1', str(html))
        self.assertIn('Detailed clause and specification change.', str(html))



    def test_19_general_spk_pool_creation(self):
        """P1-A01: Create and confirm General SPK (Pool) without unit task."""
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        project = self.env['project.project'].create({'name': 'Project Aster Pool', 'bpsp_code': 'ASTRO'})

        # Creating unit SPK without task raises UserError
        with self.assertRaises(UserError):
            self.env['construction.spk'].create({
                'spk_type': 'unit',
                'project_id': project.id,
                'discipline_id': discipline.id,
                'partner_id': partner.id,
                'date_start': '2026-11-01',
                'date_end': '2026-11-30',
                'line_ids': [(0, 0, {'name': 'Scope Pool', 'qty': 10, 'unit_price': 1000000})],
            })

        # Creating General SPK (Pool) without task succeeds
        gen_spk = self.env['construction.spk'].create({
            'spk_type': 'general',
            'project_id': project.id,
            'block': 'A',
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-30',
            'line_ids': [(0, 0, {'name': 'Master Structure Scope', 'qty': 10, 'unit_price': 1000000})],
        })

        self.assertEqual(gen_spk.spk_type, 'general')
        self.assertFalse(gen_spk.task_id)
        self.assertEqual(gen_spk.grand_total, 10000000)
        self.assertEqual(gen_spk.allocated_amount, 0)
        self.assertEqual(gen_spk.unallocated_amount, 10000000)

        # Confirm general SPK
        gen_spk.action_confirm()
        self.assertEqual(gen_spk.state, 'confirmed')
        self.assertTrue(gen_spk.name.startswith('SPK/ASTRO/2026/A-POOL/'))

    def test_20_spk_breakdown_wizard(self):
        """P1-A01: Break down General SPK to Unit SPKs across multiple units."""
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        project = self.env['project.project'].create({'name': 'Project Pool Breakdown', 'bpsp_code': 'BDN'})

        tasks = self.env['project.task']
        for unit_no in ['01', '02', '03']:
            tasks |= self.env['project.task'].create({
                'name': f'Unit A-{unit_no}',
                'project_id': project.id,
                'bpsp_block': 'A',
                'bpsp_unit': unit_no,
                'bpsp_unit_type': 'a',
            })

        gen_spk = self.env['construction.spk'].create({
            'spk_type': 'general',
            'project_id': project.id,
            'block': 'A',
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-30',
            'line_ids': [(0, 0, {'name': 'Structure Concrete', 'qty': 30, 'unit_price': 100000})],
        })
        gen_spk.action_confirm()
        self.assertEqual(gen_spk.grand_total, 3000000)

        # Launch wizard
        wizard = self.env['spk.breakdown.wizard'].create({
            'spk_id': gen_spk.id,
            'block': 'A',
            'allocation_method': 'equal',
            'load_bom': False,
            'auto_confirm': True,
        })
        wizard._onchange_block()
        self.assertEqual(len(wizard.task_ids), 3)

        # Execute breakdown
        res = wizard.action_breakdown()
        self.assertEqual(res['res_model'], 'construction.spk')

        # Verify child SPKs
        child_spks = gen_spk.child_spk_ids
        self.assertEqual(len(child_spks), 3)
        self.assertEqual(gen_spk.child_spk_count, 3)

        for child in child_spks:
            self.assertEqual(child.spk_type, 'unit')
            self.assertEqual(child.parent_spk_id, gen_spk)
            self.assertEqual(child.state, 'confirmed')
            self.assertTrue(child.name.startswith('SPK/BDN/2026/A'))
            # Each unit gets 30 / 3 = 10 qty
            self.assertEqual(len(child.line_ids), 1)
            self.assertEqual(child.line_ids[0].qty, 10)
            self.assertEqual(child.line_ids[0].subtotal, 1000000)
            self.assertEqual(child.grand_total, 1000000)

        # Allocated totals
        self.assertEqual(gen_spk.allocated_amount, 3000000)
        self.assertEqual(gen_spk.unallocated_amount, 0)

    def test_21_spk_breakdown_conflict_prevention(self):
        """P1-A01: Re-running breakdown on occupied units raises UserError."""
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        project = self.env['project.project'].create({'name': 'Project Conflict Test', 'bpsp_code': 'CFT'})

        task1 = self.env['project.task'].create({
            'name': 'Unit B-01',
            'project_id': project.id,
            'bpsp_block': 'B',
            'bpsp_unit': '01',
        })

        gen_spk = self.env['construction.spk'].create({
            'spk_type': 'general',
            'project_id': project.id,
            'block': 'B',
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-30',
            'line_ids': [(0, 0, {'name': 'Masonry', 'qty': 5, 'unit_price': 500000})],
        })

        # Pre-existing SPK for task1 on the same discipline
        self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task1.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-30',
            'line_ids': [(0, 0, {'name': 'Existing Masonry', 'qty': 1, 'unit_price': 100000})],
        })

        wizard = self.env['spk.breakdown.wizard'].create({
            'spk_id': gen_spk.id,
            'task_ids': [(6, 0, [task1.id])],
            'allocation_method': 'equal',
            'load_bom': False,
        })

        with self.assertRaises(UserError):
            wizard.action_breakdown()
    def test_22_warehouse_issue_linked_to_spk_and_requisition(self):
        """P1-A02: Warehouse issue picking is linked to SPK, project, task, and requisition ref."""
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        site_location = self.env.ref('bpsp_custom.stock_location_site')
        cement = self.env['product.product'].create({
            'name': 'Semen Test P1A02 Issue',
            'type': 'consu',
            'standard_price': 50000,
        })
        project = self.env['project.project'].create({'name': 'Project Warehouse Issue', 'bpsp_code': 'PWI'})
        task = self.env['project.task'].create({
            'name': 'Unit PWI-01',
            'project_id': project.id,
            'bpsp_block': 'D',
            'bpsp_unit': '01',
        })
        spk = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'site_location_id': site_location.id,
            'line_ids': [(0, 0, {'name': 'Structure Work', 'qty': 1, 'unit_price': 5000000})],
            'material_ids': [(0, 0, {'product_id': cement.id, 'planned_qty': 20})],
        })
        spk.action_confirm()

        # Trigger issue materials
        action = spk.action_issue_materials()
        picking = self.env['stock.picking'].browse(action['res_id'])

        # Verify links on picking
        self.assertEqual(picking.spk_id, spk)
        self.assertEqual(picking.project_id, project)
        self.assertEqual(picking.task_id, task)
        self.assertEqual(picking.picking_category, 'issue')
        self.assertTrue(picking.requisition_ref.startswith('REQ/'))

        # Verify initial picking count
        self.assertEqual(spk.picking_count, 1)

        # Validate picking delivery
        for move in picking.move_ids:
            move.quantity = 20
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

        # Check SPK material delivered qty
        mat_line = spk.material_ids[0]
        self.assertEqual(mat_line.delivered_qty, 20)
        self.assertEqual(mat_line.sent_qty, 20)

    def test_23_leftover_return_to_warehouse_rule(self):
        """P1-A02: Leftover on site can be returned to warehouse, restoring central stock."""
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        site_location = self.env.ref('bpsp_custom.stock_location_site')
        warehouse = self.env.ref('stock.warehouse0')
        cement = self.env['product.product'].create({
            'name': 'Semen Test P1A02 Return',
            'type': 'consu',
            'standard_price': 50000,
        })
        project = self.env['project.project'].create({'name': 'Project Leftover Return', 'bpsp_code': 'PLR'})
        task = self.env['project.task'].create({
            'name': 'Unit PLR-01',
            'project_id': project.id,
            'bpsp_block': 'D',
            'bpsp_unit': '02',
        })
        spk = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'site_location_id': site_location.id,
            'line_ids': [(0, 0, {'name': 'Structure Work', 'qty': 1, 'unit_price': 5000000})],
            'material_ids': [(0, 0, {'product_id': cement.id, 'planned_qty': 20})],
        })
        spk.action_confirm()

        # Issue 20 units
        action = spk.action_issue_materials()
        picking = self.env['stock.picking'].browse(action['res_id'])
        for move in picking.move_ids:
            move.quantity = 20
        picking.button_validate()

        mat_line = spk.material_ids[0]
        # Actual consumption was only 12 -> 8 leftover
        mat_line.write({'actual_qty': 12})
        mat_line._compute_qty_balance()

        self.assertEqual(mat_line.leftover_qty, 8)
        self.assertEqual(mat_line.leftover_disposition, 'pending')
        self.assertEqual(spk.leftover_count, 1)

        # Process return wizard
        wizard = self.env['spk.material.return.wizard'].with_context(default_spk_id=spk.id).create({})
        self.assertEqual(len(wizard.line_ids), 1)
        self.assertEqual(wizard.line_ids[0].qty_to_process, 8)
        self.assertEqual(wizard.line_ids[0].action_type, 'return')

        # Execute return
        res = wizard.action_process()
        self.assertEqual(res['res_model'], 'stock.picking')
        return_picking = self.env['stock.picking'].browse(res['res_id'])
        self.assertEqual(return_picking.picking_category, 'return')
        self.assertEqual(return_picking.location_id, site_location)
        self.assertEqual(return_picking.location_dest_id, warehouse.lot_stock_id)

        # Validate return picking
        for move in return_picking.move_ids:
            move.quantity = 8
        return_picking.button_validate()
        self.assertEqual(return_picking.state, 'done')

        # Verify material line status
        mat_line._compute_qty_balance()
        self.assertEqual(mat_line.returned_qty, 8)
        self.assertEqual(mat_line.net_delivered_qty, 12)
        self.assertEqual(mat_line.leftover_qty, 0)
        self.assertEqual(mat_line.leftover_disposition, 'returned')
        self.assertEqual(spk.leftover_count, 0)

    def test_24_leftover_keep_on_site_and_reallocate_rule(self):
        """P1-A02: Leftover can be kept on site as buffer or reallocated to another unit."""
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        site_location = self.env.ref('bpsp_custom.stock_location_site')
        cement = self.env['product.product'].create({
            'name': 'Semen Test P1A02 Buffer',
            'type': 'consu',
            'standard_price': 50000,
        })
        project = self.env['project.project'].create({'name': 'Project Keep Leftover', 'bpsp_code': 'PKL'})
        task1 = self.env['project.task'].create({
            'name': 'Unit PKL-01',
            'project_id': project.id,
            'bpsp_block': 'E',
            'bpsp_unit': '01',
        })
        task2 = self.env['project.task'].create({
            'name': 'Unit PKL-02',
            'project_id': project.id,
            'bpsp_block': 'E',
            'bpsp_unit': '02',
        })
        spk1 = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task1.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'site_location_id': site_location.id,
            'line_ids': [(0, 0, {'name': 'Work 1', 'qty': 1, 'unit_price': 1000000})],
            'material_ids': [(0, 0, {'product_id': cement.id, 'planned_qty': 10})],
        })
        spk2 = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task2.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'site_location_id': site_location.id,
            'line_ids': [(0, 0, {'name': 'Work 2', 'qty': 1, 'unit_price': 1000000})],
        })
        spk1.action_confirm()
        spk2.action_confirm()

        # Issue 10
        action = spk1.action_issue_materials()
        picking = self.env['stock.picking'].browse(action['res_id'])
        for move in picking.move_ids:
            move.quantity = 10
        picking.button_validate()

        mat_line = spk1.material_ids[0]
        mat_line.write({'actual_qty': 6})
        mat_line._compute_qty_balance()
        self.assertEqual(mat_line.leftover_qty, 4)

        # Test Keep on site
        wizard_keep = self.env['spk.material.return.wizard'].with_context(default_spk_id=spk1.id).create({})
        wizard_keep.line_ids[0].write({'action_type': 'keep', 'notes': 'Buffer for foundation'})
        wizard_keep.action_process()

        self.assertEqual(mat_line.leftover_disposition, 'kept_on_site')
        self.assertIn('Buffer for foundation', mat_line.disposition_notes)

        # Test Reallocate to sibling unit
        mat_line.write({'leftover_disposition': 'pending'})
        wizard_realloc = self.env['spk.material.return.wizard'].with_context(default_spk_id=spk1.id).create({})
        wizard_realloc.line_ids[0].write({
            'action_type': 'reallocate',
            'target_spk_id': spk2.id,
            'qty_to_process': 4,
        })
        wizard_realloc.action_process()

        self.assertEqual(mat_line.leftover_disposition, 'reallocated')
        self.assertEqual(len(spk2.material_ids), 1)
        self.assertEqual(spk2.material_ids[0].product_id, cement)
        self.assertEqual(spk2.material_ids[0].planned_qty, 4)

    def test_25_material_requisition_report_render(self):
        """P1-A02: Material Requisition PDF report renders cleanly."""
        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        site_location = self.env.ref('bpsp_custom.stock_location_site')
        cement = self.env['product.product'].create({
            'name': 'Semen Test P1A02 Req Render',
            'type': 'consu',
            'standard_price': 50000,
        })
        project = self.env['project.project'].create({'name': 'Project Req Render', 'bpsp_code': 'PRR'})
        task = self.env['project.task'].create({
            'name': 'Unit PRR-01',
            'project_id': project.id,
            'bpsp_block': 'F',
            'bpsp_unit': '09',
        })
        spk = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task.id,
            'block': 'F',
            'unit': '09',
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'site_location_id': site_location.id,
            'line_ids': [(0, 0, {'name': 'Finishing Scope', 'qty': 1, 'unit_price': 1000000})],
            'material_ids': [(0, 0, {'product_id': cement.id, 'planned_qty': 15})],
        })
        spk.action_confirm()

        report_action = self.env.ref('bpsp_custom.action_report_material_requisition')
        html = report_action._render_qweb_html('bpsp_custom.report_material_requisition', spk.ids)[0]
        self.assertIn('SURAT PERMINTAAN MATERIAL', str(html))
        self.assertIn('FORMULIR PERMINTAAN MATERIAL', str(html))
        self.assertIn(spk.name, str(html))
        self.assertIn('Blok', str(html))
        self.assertIn('F', str(html))
        self.assertIn('09', str(html))

    def test_26_intersite_transfer_approval_gate(self):
        """P1-A03: Moving stock from Site A to Site B requires approval from Stock Transfer Approver."""
        warehouse = self.env.ref('stock.warehouse0')
        site_a = self.env['stock.location'].create({
            'name': 'Site Aster Tropika Blok A',
            'usage': 'internal',
            'is_site_location': True,
            'location_id': warehouse.view_location_id.id,
        })
        site_b = self.env['stock.location'].create({
            'name': 'Site Villa Foresta Blok B',
            'usage': 'internal',
            'is_site_location': True,
            'location_id': warehouse.view_location_id.id,
        })
        product = self.env['product.product'].create({
            'name': 'Besi 10mm Inter-Site',
            'type': 'consu',
            'standard_price': 75000,
        })

        # Create picking between sites
        picking = self.env['stock.picking'].create({
            'picking_type_id': warehouse.int_type_id.id,
            'location_id': site_a.id,
            'location_dest_id': site_b.id,
            'move_ids': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': 10,
                'product_uom': product.uom_id.id,
                'location_id': site_a.id,
                'location_dest_id': site_b.id,
            })],
        })

        self.assertTrue(picking.bpsp_is_intersite)
        self.assertTrue(picking.bpsp_requires_approval)
        self.assertEqual(picking.bpsp_approval_state, 'to_approve')

        # Regular stock user cannot approve or validate
        regular_user = self.env['res.users'].create({
            'name': 'Regular Warehouse Staff',
            'login': 'reg_staff@bpsp.invalid',
            'email': 'reg_staff@bpsp.invalid',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id, self.env.ref('stock.group_stock_user').id])],
        })
        with self.assertRaises(AccessError):
            picking.with_user(regular_user).action_bpsp_approve_transfer()
        with self.assertRaises(AccessError):
            picking.with_user(regular_user).button_validate()

        # Approver in group_stock_approver can approve
        approver = self.env['res.users'].create({
            'name': 'Stock Approver User',
            'login': 'stock_approver@bpsp.invalid',
            'email': 'stock_approver@bpsp.invalid',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id, self.env.ref('bpsp_custom.group_stock_approver').id])],
        })
        picking.with_user(approver).action_bpsp_approve_transfer()
        self.assertEqual(picking.bpsp_approval_state, 'approved')
        self.assertEqual(picking.bpsp_approved_by, approver)
        self.assertTrue(picking.bpsp_approved_date)

        # After approval, regular staff can validate
        picking.with_user(regular_user).button_validate()
        self.assertEqual(picking.state, 'done')

    def test_27_outbound_issue_without_spk_approval_gate(self):
        """P1-A03: Direct warehouse issue to site without SPK requires approval."""
        warehouse = self.env.ref('stock.warehouse0')
        site_loc = self.env['stock.location'].create({
            'name': 'Site Adhoc Outbound',
            'usage': 'internal',
            'is_site_location': True,
            'location_id': warehouse.view_location_id.id,
        })
        product = self.env['product.product'].create({
            'name': 'Cat Dinding Adhoc',
            'type': 'consu',
            'standard_price': 250000,
        })

        # Transfer from WH/Stock to Site Location with no SPK
        picking = self.env['stock.picking'].create({
            'picking_type_id': warehouse.int_type_id.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': site_loc.id,
            'move_ids': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': 5,
                'product_uom': product.uom_id.id,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': site_loc.id,
            })],
        })

        self.assertTrue(picking.bpsp_is_outbound_issue)
        self.assertTrue(picking.bpsp_requires_approval)
        self.assertEqual(picking.bpsp_approval_state, 'to_approve')

        regular_user = self.env['res.users'].create({
            'name': 'Regular Worker Adhoc',
            'login': 'reg_worker_adhoc@bpsp.invalid',
            'email': 'reg_worker_adhoc@bpsp.invalid',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id, self.env.ref('stock.group_stock_user').id])],
        })
        with self.assertRaises(AccessError):
            picking.with_user(regular_user).button_validate()

        # Approver validates directly -> auto-approves
        approver = self.env['res.users'].create({
            'name': 'Stock Approver 2',
            'login': 'stock_approver2@bpsp.invalid',
            'email': 'stock_approver2@bpsp.invalid',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id, self.env.ref('bpsp_custom.group_stock_approver').id])],
        })
        picking.with_user(approver).button_validate()
        self.assertEqual(picking.bpsp_approval_state, 'approved')
        self.assertEqual(picking.state, 'done')

    def test_28_outbound_issue_with_spk_requisition_preauthorized(self):
        """P1-A03: Transfer linked to SPK with requisition ref is pre-authorized without blocking."""
        warehouse = self.env.ref('stock.warehouse0')
        site_loc = self.env.ref('bpsp_custom.stock_location_site')
        site_loc.is_site_location = True
        discipline = self.env['construction.discipline'].create({'name': 'P1A03 Preauth Disc', 'code': 'PAD'})
        partner = self.env['res.partner'].create({'name': 'Vendor P1A03 Preauth'})
        project = self.env['project.project'].create({'name': 'Project Preauth', 'bpsp_code': 'PPA'})
        task = self.env['project.task'].create({'name': 'Unit PPA-01', 'project_id': project.id})
        cement = self.env['product.product'].create({'name': 'Semen Preauth', 'type': 'consu', 'standard_price': 50000})

        spk = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'site_location_id': site_loc.id,
            'line_ids': [(0, 0, {'name': 'Preauth Scope', 'qty': 1, 'unit_price': 1000000})],
            'material_ids': [(0, 0, {'product_id': cement.id, 'planned_qty': 10})],
        })
        spk.action_confirm()
        spk.action_progress()

        # Issuing from SPK creates picking with spk_id and requisition_ref
        res = spk.action_issue_materials()
        picking = self.env['stock.picking'].browse(res['res_id'])
        self.assertEqual(picking.bpsp_approval_state, 'approved')
        self.assertFalse(picking.bpsp_requires_approval)

        # Validating transfer succeeds without access error
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

    def test_29_stock_approval_settings_toggle(self):
        """P1-A03: When approval settings are disabled, transfers do not require approval."""
        self.env.company.bpsp_stock_require_intersite_approval = False
        self.env.company.bpsp_stock_require_outbound_approval = False

        warehouse = self.env.ref('stock.warehouse0')
        site_1 = self.env['stock.location'].create({
            'name': 'Site Toggle 1',
            'usage': 'internal',
            'is_site_location': True,
            'location_id': warehouse.view_location_id.id,
        })
        site_2 = self.env['stock.location'].create({
            'name': 'Site Toggle 2',
            'usage': 'internal',
            'is_site_location': True,
            'location_id': warehouse.view_location_id.id,
        })
        product = self.env['product.product'].create({
            'name': 'Pipa PVC Toggle',
            'type': 'consu',
            'standard_price': 30000,
        })

        picking = self.env['stock.picking'].create({
            'picking_type_id': warehouse.int_type_id.id,
            'location_id': site_1.id,
            'location_dest_id': site_2.id,
            'move_ids': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': 8,
                'product_uom': product.uom_id.id,
                'location_id': site_1.id,
                'location_dest_id': site_2.id,
            })],
        })

        self.assertFalse(picking.bpsp_requires_approval)
        self.assertEqual(picking.bpsp_approval_state, 'none')
        picking.button_validate()
        self.assertEqual(picking.state, 'done')

        # Restore defaults
        self.env.company.bpsp_stock_require_intersite_approval = True
        self.env.company.bpsp_stock_require_outbound_approval = True

    def test_30_reject_transfer_wizard(self):
        """P1-A03: Stock approver can reject a transfer with reason; validation blocked."""
        warehouse = self.env.ref('stock.warehouse0')
        site_x = self.env['stock.location'].create({
            'name': 'Site Reject X',
            'usage': 'internal',
            'is_site_location': True,
            'location_id': warehouse.view_location_id.id,
        })
        site_y = self.env['stock.location'].create({
            'name': 'Site Reject Y',
            'usage': 'internal',
            'is_site_location': True,
            'location_id': warehouse.view_location_id.id,
        })
        product = self.env['product.product'].create({
            'name': 'Kabel Listrik Reject Test',
            'type': 'consu',
            'standard_price': 150000,
        })

        picking = self.env['stock.picking'].create({
            'picking_type_id': warehouse.int_type_id.id,
            'location_id': site_x.id,
            'location_dest_id': site_y.id,
            'move_ids': [(0, 0, {
                'product_id': product.id,
                'product_uom_qty': 2,
                'product_uom': product.uom_id.id,
                'location_id': site_x.id,
                'location_dest_id': site_y.id,
            })],
        })

        approver = self.env['res.users'].create({
            'name': 'Stock Approver Reject Test',
            'login': 'stock_approver_rej@bpsp.invalid',
            'email': 'stock_approver_rej@bpsp.invalid',
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id, self.env.ref('bpsp_custom.group_stock_approver').id])],
        })

        # Reject via wizard
        wizard = self.env['stock.picking.reject.wizard'].with_user(approver).create({
            'picking_id': picking.id,
            'reason': 'Alokasi kabel di Site X masih dibutuhkan, tidak diizinkan pindah.',
        })
        wizard.action_reject()

        self.assertEqual(picking.bpsp_approval_state, 'rejected')
        self.assertIn('Alokasi kabel di Site X', picking.bpsp_reject_reason)

        # Validation blocked with UserError
        with self.assertRaises(UserError):
            picking.button_validate()

        # Reset approval allows re-review
        picking.with_user(approver).action_bpsp_reset_to_draft_approval()
        self.assertEqual(picking.bpsp_approval_state, 'to_approve')

    def test_31_configurable_spk_numbering_patterns(self):
        """SPK numbering patterns are fully configurable in Settings for Unit and General SPK."""
        project = self.env['project.project'].create({'name': 'Pattern Test Project', 'bpsp_code': 'PTP'})
        task = self.env['project.task'].create({
            'name': 'Unit B05',
            'project_id': project.id,
            'bpsp_block': 'B',
            'bpsp_unit': '05',
        })
        discipline = self.env['construction.discipline'].create({'name': 'Pattern Disc', 'code': 'PD'})
        partner = self.env['res.partner'].create({'name': 'Pattern Partner'})

        # 1. Custom Unit SPK pattern
        self.env.company.bpsp_spk_name_pattern = 'SPK-CUSTOM/{project}/{block}/{year}/{seq:04d}'

        spk1 = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'line_ids': [(0, 0, {'name': 'Pattern Work 1', 'qty': 1, 'unit_price': 500000})],
        })
        spk1.action_confirm()
        year = spk1.date_issued.year
        self.assertEqual(spk1.name, f'SPK-CUSTOM/PTP/B/{year}/0001')

        task2 = self.env['project.task'].create({
            'name': 'Unit B06',
            'project_id': project.id,
            'bpsp_block': 'B',
            'bpsp_unit': '06',
        })
        spk2 = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task2.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'line_ids': [(0, 0, {'name': 'Pattern Work 2', 'qty': 1, 'unit_price': 500000})],
        })
        spk2.action_confirm()
        self.assertEqual(spk2.name, f'SPK-CUSTOM/PTP/B/{year}/0002')

        # 2. Custom General SPK (pool) pattern
        self.env.company.bpsp_spk_general_name_pattern = 'POOL-IND/{project}/{block}/{year}/{seq:03d}'
        spk_gen = self.env['construction.spk'].create({
            'spk_type': 'general',
            'project_id': project.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'block': 'BLOK-C',
            'line_ids': [(0, 0, {'name': 'Pool Scope', 'qty': 1, 'unit_price': 10000000})],
        })
        spk_gen.action_confirm()
        self.assertEqual(spk_gen.name, f'POOL-IND/PTP/BLOK-C/{year}/001')

        # Restore defaults
        self.env.company.bpsp_spk_name_pattern = 'SPK/{project}/{year}/{block}{unit}/{seq:03d}'
        self.env.company.bpsp_spk_general_name_pattern = 'SPK/{project}/{year}/{block}-POOL/{seq:03d}'

    def test_32_uom_conversion_purchase_and_spk_issue(self):
        """P1-A04: Dual UoM conversion across Purchase, RAB gate, and SPK material issues."""
        uom_batang = self.env.ref('bpsp_custom.uom_batang')
        uom_ikat_50 = self.env.ref('bpsp_custom.uom_ikat_50')
        uom_kg = self.env.ref('uom.product_uom_kgm')
        uom_sak_50 = self.env.ref('bpsp_custom.uom_sak_50')

        # 1. Verify UoM conversion math
        self.assertEqual(uom_ikat_50._compute_quantity(2, uom_batang), 100.0)
        self.assertEqual(uom_batang._compute_quantity(100, uom_ikat_50), 2.0)
        self.assertEqual(uom_sak_50._compute_quantity(4, uom_kg), 200.0)

        # 2. Setup product with base UoM Batang and secondary packaging Ikat (50 btg)
        rebar10 = self.env['product.product'].create({
            'name': 'Besi 10mm SNI UoM',
            'type': 'consu',
            'uom_id': uom_batang.id,
            'uom_ids': [(6, 0, [uom_ikat_50.id])],
            'standard_price': 85000,
        })

        # 3. Project with Approved RAB of 500 Batang + scope service
        svc_struktur = self.env['product.product'].create({
            'name': 'Jasa Struktur Besi UoM Test',
            'type': 'service',
            'discipline_id': self.env.ref('bpsp_custom.discipline_str').id,
        })
        project = self.env['project.project'].create({'name': 'Proyek UoM Test', 'bpsp_code': 'UOM'})
        self.env['project.rab.line'].create({
            'project_id': project.id,
            'product_id': rebar10.id,
            'approved_qty': 500.0,
            'uom_id': uom_batang.id,
        })
        self.env['project.rab.line'].create({
            'project_id': project.id,
            'product_id': svc_struktur.id,
            'approved_qty': 1.0,
            'estimated_price': 2000000.0,
        })

        # 4. Procurement orders in Ikat: 10 Ikat (= 500 Batang) matches RAB quota exactly
        vendor = self.env['res.partner'].create({'name': 'Vendor Besi Baja'})
        po1 = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'project_id': project.id,
            'order_line': [(0, 0, {
                'product_id': rebar10.id,
                'product_qty': 10.0,
                'product_uom_id': uom_ikat_50.id,
                'price_unit': 4250000,
            })],
        })
        # Check computed stock equivalent quantity on PO line
        self.assertEqual(po1.order_line[0].product_uom_qty, 500.0)

        # Validate RFQ approval to move to purchase state
        po1.action_bpsp_approve_rfq()
        po1.button_approve()
        self.assertEqual(po1.state, 'purchase')

        # Additional order for even 1 more Ikat (50 Batang) fails against RAB limit
        from odoo.exceptions import ValidationError
        with self.assertRaises(ValidationError):
            self.env['purchase.order'].create({
                'partner_id': vendor.id,
                'project_id': project.id,
                'order_line': [(0, 0, {
                    'product_id': rebar10.id,
                    'product_qty': 1.0,
                    'product_uom_id': uom_ikat_50.id,
                    'price_unit': 4250000,
                })],
            })

        # 5. SPK Material Requirement with UoM conversion display & issue
        task = self.env['project.task'].create({'name': 'Unit UOM-01', 'project_id': project.id})
        discipline = self.env.ref('bpsp_custom.discipline_str')
        site_loc = self.env.ref('bpsp_custom.stock_location_site')
        site_loc.is_site_location = True

        spk = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': project.id,
            'task_id': task.id,
            'discipline_id': discipline.id,
            'partner_id': vendor.id,
            'site_location_id': site_loc.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'line_ids': [(0, 0, {'name': 'Pekerjaan Struktur Besi', 'qty': 1, 'unit_price': 1000000})],
            'material_ids': [(0, 0, {
                'product_id': rebar10.id,
                'planned_qty': 4.0,
                'uom_id': uom_ikat_50.id,
            })],
        })
        mat_line = spk.material_ids[0]
        # Equivalent display shows converted base unit: (200 Batang)
        self.assertEqual(mat_line.uom_conversion_display, '(200 Batang)')

        # Confirm and issue materials
        spk.action_confirm()
        spk.action_progress()
        res = spk.action_issue_materials()
        picking = self.env['stock.picking'].browse(res['res_id'])
        self.assertEqual(picking.move_ids[0].product_uom, uom_ikat_50)
        self.assertEqual(picking.move_ids[0].product_uom_qty, 4.0)

        # Validate transfer from warehouse
        picking.button_validate()
        self.assertEqual(picking.state, 'done')
        self.assertEqual(mat_line.delivered_qty, 4.0)
        self.assertEqual(mat_line.net_delivered_qty, 4.0)

    def test_33_material_tolerance_and_sisa_policy(self):
        """P1-A05: Tolerance & sisa material policy.
        1. Configurable company tolerance vs project override.
        2. SPK material issue blocked if demand exceeds tolerance limit.
        3. Minor leftover ('sisa sedikit') within tolerance is automatically marked as 'tolerated' (sisa wajar) and allows SPK completion.
        4. Leftover exceeding tolerance is marked as 'pending' and blocks SPK completion until resolved.
        """
        company = self.env.company
        company.bpsp_material_tolerance_percent = 5.0

        partner = self.env['res.partner'].create({'name': 'Subcon Mandor Tol Test'})
        discipline = self.env.ref('bpsp_custom.discipline_str')
        site_location = self.env.ref('bpsp_custom.stock_location_site')
        site_location.is_site_location = True

        # Project 1 uses company default tolerance (5%)
        proj1 = self.env['project.project'].create({'name': 'Project Company Tol', 'bpsp_code': 'PCT'})
        task1 = self.env['project.task'].create({
            'name': 'Unit PCT-01',
            'project_id': proj1.id,
            'bpsp_block': 'F',
            'bpsp_unit': '01',
        })
        spk1 = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': proj1.id,
            'task_id': task1.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'site_location_id': site_location.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'line_ids': [(0, 0, {'name': 'Structure', 'qty': 1, 'unit_price': 1000000})],
        })
        self.assertEqual(spk1.material_tolerance_percent, 5.0)

        # Project 2 overrides tolerance to 10%
        proj2 = self.env['project.project'].create({
            'name': 'Project Custom Tol',
            'bpsp_code': 'PJT',
            'bpsp_material_tolerance_percent': 10.0,
        })
        task2 = self.env['project.task'].create({
            'name': 'Unit PJT-01',
            'project_id': proj2.id,
            'bpsp_block': 'F',
            'bpsp_unit': '02',
        })
        mat_cement = self.env['product.product'].create({
            'name': 'Semen Tolerance Test',
            'type': 'consu',
            'standard_price': 60000,
        })
        spk2 = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': proj2.id,
            'task_id': task2.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'site_location_id': site_location.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'line_ids': [(0, 0, {'name': 'Structure', 'qty': 1, 'unit_price': 1000000})],
            'material_ids': [(0, 0, {
                'product_id': mat_cement.id,
                'planned_qty': 100.0,
            })],
        })
        self.assertEqual(spk2.material_tolerance_percent, 10.0)
        line = spk2.material_ids[0]
        self.assertEqual(line.tolerance_percent, 10.0)
        self.assertEqual(line.tolerance_qty, 10.0)
        self.assertEqual(line.max_allowed_qty, 110.0)

        # Initial issue of planned 100.0
        spk2.action_confirm()
        spk2.action_progress()
        res = spk2.action_issue_materials()
        pick1 = self.env['stock.picking'].browse(res['res_id'])
        for move in pick1.move_ids:
            move.quantity = 100.0
        pick1.button_validate()
        self.assertEqual(line.delivered_qty, 100.0)
        self.assertEqual(line.net_delivered_qty, 100.0)

        # 2. Demand exceeding tolerance (e.g. site requests actual 115 > max 110)
        line.write({'actual_qty': 115.0})
        line._compute_qty_balance()
        self.assertEqual(line.qty_to_transfer, 15.0)

        from odoo.exceptions import UserError
        with self.assertRaises(UserError):
            spk2.action_issue_materials()

        # 3. Demand within tolerance (e.g. site requests actual 108 <= max 110)
        line.write({'actual_qty': 108.0})
        line._compute_qty_balance()
        self.assertEqual(line.qty_to_transfer, 8.0)
        res_followup = spk2.action_issue_materials()
        pick2 = self.env['stock.picking'].browse(res_followup['res_id'])
        for move in pick2.move_ids:
            move.quantity = 8.0
        pick2.button_validate()
        self.assertEqual(line.delivered_qty, 108.0)
        self.assertEqual(line.net_delivered_qty, 108.0)

        # 4. Sisa sedikit (minor leftover within tolerance)
        # Site actually consumed 103 out of 108 delivered -> leftover = 5.0
        # Since tolerance limit is 10.0, 5.0 <= 10.0 is acceptable field scrap ("sisa wajar")
        line.write({'actual_qty': 103.0})
        line._compute_qty_balance()
        self.assertEqual(line.leftover_qty, 5.0)
        self.assertTrue(line.is_leftover_tolerated)
        self.assertEqual(line.leftover_disposition, 'tolerated')
        self.assertEqual(spk2.leftover_count, 0)

        # SPK can be completed without blocking because leftover is tolerated
        spk2.action_done()
        self.assertEqual(spk2.state, 'done')

        # 5. Excess leftover exceeding tolerance blocks completion
        task3 = self.env['project.task'].create({
            'name': 'Unit PJT-02',
            'project_id': proj2.id,
            'bpsp_block': 'F',
            'bpsp_unit': '03',
        })
        spk3 = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': proj2.id,
            'task_id': task3.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'site_location_id': site_location.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-20',
            'line_ids': [(0, 0, {'name': 'Structure', 'qty': 1, 'unit_price': 1000000})],
            'material_ids': [(0, 0, {
                'product_id': mat_cement.id,
                'planned_qty': 100.0,
            })],
        })
        spk3.action_confirm()
        spk3.action_progress()
        res3 = spk3.action_issue_materials()
        pick3 = self.env['stock.picking'].browse(res3['res_id'])
        for move in pick3.move_ids:
            move.quantity = 100.0
        pick3.button_validate()

        line3 = spk3.material_ids[0]
        # Consumed only 75 -> leftover = 25 (> 10 tolerance limit)
        line3.write({'actual_qty': 75.0})
        line3._compute_qty_balance()
        self.assertEqual(line3.leftover_qty, 25.0)
        self.assertFalse(line3.is_leftover_tolerated)
        self.assertEqual(line3.leftover_disposition, 'pending')
        self.assertEqual(spk3.leftover_count, 1)

        # Completion is blocked until resolved
        with self.assertRaises(UserError):
            spk3.action_done()

        # Resolve via wizard
        wiz = self.env['spk.material.return.wizard'].with_context(default_spk_id=spk3.id).create({})
        wiz.line_ids[0].write({'action_type': 'keep', 'notes': 'Excess kept on site for next phase'})
        wiz.action_process()
        self.assertEqual(line3.leftover_disposition, 'kept_on_site')
        self.assertEqual(spk3.leftover_count, 0)

        # Now completion succeeds
        spk3.action_done()
        self.assertEqual(spk3.state, 'done')

    def test_34_photo_attachment_on_internal_transfer(self):
        """P1-A06: Photo/attachment on internal transfer / SPK material issue."""
        company = self.env.company
        warehouse = self.env.ref('stock.warehouse0')
        site_location = self.env.ref('bpsp_custom.stock_location_site')
        site_location.is_site_location = True

        cement = self.env['product.product'].create({
            'name': 'Semen Photo Test',
            'type': 'consu',
            'standard_price': 65000,
        })
        dummy_png = b'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=='

        # 1. With setting OFF: validation succeeds without photo
        company.bpsp_stock_require_transfer_photo = False
        picking1 = self.env['stock.picking'].create({
            'picking_type_id': warehouse.int_type_id.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': site_location.id,
            'origin': 'TRF-PHOTO-OFF',
            'move_ids': [(0, 0, {
                'product_id': cement.id,
                'product_uom_qty': 5.0,
                'product_uom': cement.uom_id.id,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': site_location.id,
            })],
        })
        picking1.action_confirm()
        for move in picking1.move_ids:
            move.quantity = 5.0
        picking1.button_validate()
        self.assertEqual(picking1.state, 'done')

        # 2. With setting ON: validation blocked if no photo/attachment
        company.bpsp_stock_require_transfer_photo = True
        picking2 = self.env['stock.picking'].create({
            'picking_type_id': warehouse.int_type_id.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': site_location.id,
            'origin': 'TRF-PHOTO-ON',
            'move_ids': [(0, 0, {
                'product_id': cement.id,
                'product_uom_qty': 5.0,
                'product_uom': cement.uom_id.id,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': site_location.id,
            })],
        })
        picking2.action_confirm()
        for move in picking2.move_ids:
            move.quantity = 5.0

        from odoo.exceptions import UserError
        with self.assertRaises(UserError):
            picking2.button_validate()

        # 3. Attach photo and re-validate
        picking2.write({
            'transfer_photo': dummy_png,
            'transfer_photo_filename': 'bukti_pengiriman.png',
        })
        picking2._compute_has_transfer_attachment()
        self.assertTrue(picking2.has_transfer_attachment)
        picking2.button_validate()
        self.assertEqual(picking2.state, 'done')

        # Restore setting
        company.bpsp_stock_require_transfer_photo = False

    def test_35_document_attachment_and_arrival_status_on_receipt(self):
        """P1-A07: Vendor delivery document attachment on Goods Receipt & clear arrival status."""
        import base64
        company = self.env.company
        vendor = self.env['res.partner'].create({'name': 'Vendor Receipt Doc Test'})
        project = self.env['project.project'].create({'name': 'Project Receipt Test', 'bpsp_code': 'PRT2'})
        material = self.env['product.product'].create({
            'name': 'Bata Ringan Doc Test',
            'type': 'consu',
            'standard_price': 10000,
        })
        self.env['project.rab.line'].create({
            'project_id': project.id,
            'product_id': material.id,
            'approved_qty': 500.0,
            'estimated_price': 10000,
        })

        # Create PO via RFQ Manager -> Admin Project flow
        po = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'project_id': project.id,
            'order_line': [(0, 0, {
                'product_id': material.id,
                'product_qty': 100.0,
                'price_unit': 10000,
            })],
        })
        po.action_bpsp_approve_rfq()
        po.button_approve()
        self.assertEqual(po.state, 'purchase')

        # Check receipt arrival status on PO: waiting arrival
        self.assertEqual(len(po.picking_ids), 1)
        receipt = po.picking_ids[0]
        self.assertEqual(receipt.picking_type_code, 'incoming')
        self.assertEqual(receipt.bpsp_arrival_status, 'pending')
        self.assertEqual(po.bpsp_receipt_status, 'pending')

        # Enable document requirement setting
        company.bpsp_stock_require_receipt_document = True

        for move in receipt.move_ids:
            move.quantity = 100.0

        from odoo.exceptions import UserError
        with self.assertRaises(UserError):
            receipt.button_validate()

        # Attach delivery note document
        dummy_doc = base64.b64encode(b'%PDF-1.4 dummy vendor delivery note')
        receipt.write({
            'receipt_document': dummy_doc,
            'receipt_document_filename': 'surat_jalan_vendor.pdf',
        })
        receipt._compute_has_transfer_attachment()
        self.assertTrue(receipt.has_transfer_attachment)

        # Validate receipt
        receipt.button_validate()
        self.assertEqual(receipt.state, 'done')
        self.assertEqual(receipt.bpsp_arrival_status, 'arrived')
        po._compute_bpsp_receipt_status()
        self.assertEqual(po.bpsp_receipt_status, 'arrived')

        # Restore setting
        company.bpsp_stock_require_receipt_document = False

    def test_43_spk_block_stage_auto_populate_unit(self):
        """Verify that selecting Block (stage_id) on SPK auto-populates block and unit, and filters tasks."""
        proj = self.env['project.project'].create({
            'name': 'Project Cluster Melati',
        })
        stage_block_a = self.env['project.task.type'].create({
            'name': 'Block A',
            'project_ids': [(4, proj.id)],
        })
        stage_block_b = self.env['project.task.type'].create({
            'name': 'Block B',
            'project_ids': [(4, proj.id)],
        })
        unit_a1 = self.env['project.task'].create({
            'name': 'Unit A-01',
            'project_id': proj.id,
            'stage_id': stage_block_a.id,
            'bpsp_block': 'A',
            'bpsp_unit': '01',
            'bpsp_unit_type': 'a',
        })
        unit_b1 = self.env['project.task'].create({
            'name': 'Unit B-01',
            'project_id': proj.id,
            'stage_id': stage_block_b.id,
            'bpsp_block': 'B',
            'bpsp_unit': '01',
            'bpsp_unit_type': 'b',
        })

        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor
        spk = self.env['construction.spk'].new({
            'spk_type': 'unit',
            'project_id': proj.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-30',
        })
        # Select Block A (stage_block_a)
        spk.stage_id = stage_block_a
        spk._onchange_stage_id()

        # Block string auto-extracted as 'A'
        self.assertEqual(spk.block, 'A')
        # Unit auto-populated with unit_a1
        self.assertEqual(spk.task_id, unit_a1)
        self.assertEqual(spk.unit, '01')
        self.assertEqual(spk.unit_type, 'a')

        # Change to Block B
        spk.stage_id = stage_block_b
        spk._onchange_stage_id()
        self.assertEqual(spk.block, 'B')
        self.assertEqual(spk.task_id, unit_b1)
        self.assertEqual(spk.unit, '01')
        self.assertEqual(spk.unit_type, 'b')

        # Test selecting task directly syncs stage_id and block
        spk.task_id = unit_a1
        spk._onchange_task_id()
        self.assertEqual(spk.stage_id, stage_block_a)
        self.assertEqual(spk.block, 'A')

        # Test creating SPK with stage_id
        saved_spk = self.env['construction.spk'].create({
            'spk_type': 'unit',
            'project_id': proj.id,
            'stage_id': stage_block_a.id,
            'task_id': unit_a1.id,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-30',
        })
        self.assertEqual(saved_spk.stage_id, stage_block_a)
        self.assertEqual(saved_spk.block, 'A')
        self.assertEqual(saved_spk.unit, '01')

    def test_44_spk_multi_unit_categorized_by_type(self):
        """Verify configurable unit types, auto-population of block on task, multi-unit SPK and type summary."""
        proj = self.env['project.project'].create({
            'name': 'Project Harmoni Indah',
        })
        stage_c = self.env['project.task.type'].create({
            'name': 'Block C',
            'project_ids': [(4, proj.id)],
        })
        # Configurable Unit Types
        type_36 = self.env['project.unit.type'].create({
            'name': 'Type 36/72',
            'code': 'T36',
            'surface_building': 36.0,
            'surface_ground': 72.0,
        })
        type_45 = self.env['project.unit.type'].create({
            'name': 'Type 45/90',
            'code': 'T45',
            'surface_building': 45.0,
            'surface_ground': 90.0,
        })

        # Create tasks in stage_c - bpsp_block should auto-populate from stage_id
        t1 = self.env['project.task'].create({
            'name': 'Unit C-01',
            'project_id': proj.id,
            'stage_id': stage_c.id,
            'bpsp_unit': '01',
            'unit_type_id': type_36.id,
        })
        t2 = self.env['project.task'].create({
            'name': 'Unit C-02',
            'project_id': proj.id,
            'stage_id': stage_c.id,
            'bpsp_unit': '02',
            'unit_type_id': type_36.id,
        })
        t3 = self.env['project.task'].create({
            'name': 'Unit C-03',
            'project_id': proj.id,
            'stage_id': stage_c.id,
            'bpsp_unit': '03',
            'unit_type_id': type_45.id,
        })

        # Verify bpsp_block auto-populated as 'C'
        self.assertEqual(t1.bpsp_block, 'C')
        self.assertEqual(t2.bpsp_block, 'C')
        self.assertEqual(t3.bpsp_block, 'C')

        discipline = self.env.ref('bpsp_custom.discipline_str')
        partner = self.vendor

        # Create SPK and select stage_c
        spk = self.env['construction.spk'].new({
            'project_id': proj.id,
            'stage_id': stage_c,
            'discipline_id': discipline.id,
            'partner_id': partner.id,
            'date_start': '2026-11-01',
            'date_end': '2026-11-30',
        })
        spk._onchange_stage_id()

        # All 3 units in Block C are automatically loaded
        self.assertEqual(len(spk.task_ids), 3)
        self.assertIn(t1.id, spk.task_ids.ids)
        self.assertIn(t2.id, spk.task_ids.ids)
        self.assertIn(t3.id, spk.task_ids.ids)
        self.assertEqual(spk.total_units_count, 3)

        # Categorized Summary:
        # Type 36/72: 2 units (01, 02)
        # Type 45/90: 1 unit (03)
        summary = {s.unit_type_name: (s.unit_count, s.unit_names) for s in spk.unit_summary_ids}
        self.assertIn('Type 36/72', summary)
        self.assertEqual(summary['Type 36/72'][0], 2)
        self.assertIn('01', summary['Type 36/72'][1])
        self.assertIn('02', summary['Type 36/72'][1])

        self.assertIn('Type 45/90', summary)
        self.assertEqual(summary['Type 45/90'][0], 1)
        self.assertIn('03', summary['Type 45/90'][1])

        # Test deselecting a unit updates the summary
        spk.task_ids = t1 + t3
        spk._onchange_task_ids()
        self.assertEqual(len(spk.task_ids), 2)
        self.assertEqual(spk.total_units_count, 2)
        summary2 = {s.unit_type_name: (s.unit_count, s.unit_names) for s in spk.unit_summary_ids}
        self.assertEqual(summary2['Type 36/72'][0], 1)
        self.assertEqual(summary2['Type 45/90'][0], 1)

    def test_45_kanban_quick_create_and_unit_auto_extraction(self):
        """Kanban creation with default_stage_id auto-populates bpsp_block, and name auto-extracts bpsp_unit."""
        proj = self.env['project.project'].create({'name': 'Project Test Auto Block', 'bpsp_code': 'PTAB'})
        stage_k = self.env['project.task.type'].create({
            'name': 'Block K',
            'project_ids': [(4, proj.id)],
        })
        type_60 = self.env['project.unit.type'].search([('code', '=', 'T60')], limit=1)

        # 1. Test default_get with default_stage_id in context
        defaults = self.env['project.task'].with_context(
            default_project_id=proj.id,
            default_stage_id=stage_k.id,
        ).default_get(['name', 'project_id', 'stage_id', 'bpsp_block', 'bpsp_unit', 'unit_type_id'])
        self.assertEqual(defaults.get('bpsp_block'), 'K')

        # 2. Test create in kanban context with name="Unit 05"
        task_k = self.env['project.task'].with_context(
            default_project_id=proj.id,
            default_stage_id=stage_k.id,
        ).create({
            'name': 'Unit 05',
            'unit_type_id': type_60.id if type_60 else False,
        })
        self.assertEqual(task_k.stage_id, stage_k)
        self.assertEqual(task_k.bpsp_block, 'K')
        self.assertEqual(task_k.bpsp_unit, '05')

        # 3. Test changing stage on task auto-updates bpsp_block
        stage_l = self.env['project.task.type'].create({
            'name': 'Blok L',
            'project_ids': [(4, proj.id)],
        })
        task_k.stage_id = stage_l
        self.assertEqual(task_k.bpsp_block, 'L')

    def test_46_spk_auto_assigns_subcontractor_and_deadline_to_units(self):
        """Creating an SPK with block, subcontractor, and planned end auto-assigns subcontractor to units and sets deadline."""
        proj = self.env['project.project'].create({'name': 'Project Test Auto Assign', 'bpsp_code': 'PTAA'})
        stage_m = self.env['project.task.type'].create({
            'name': 'Block M',
            'project_ids': [(4, proj.id)],
        })
        t1 = self.env['project.task'].create({
            'name': 'Unit M-01',
            'project_id': proj.id,
            'stage_id': stage_m.id,
        })
        t2 = self.env['project.task'].create({
            'name': 'Unit M-02',
            'project_id': proj.id,
            'stage_id': stage_m.id,
        })
        self.assertNotIn('CV Mandor Jaya Test', [u.name for u in t1.user_ids])
        self.assertFalse(t1.date_deadline)
        self.assertFalse(t1.bpsp_subcontractor_id)

        subcon = self.env['res.partner'].create({
            'name': 'CV Mandor Jaya Test',
            'supplier_rank': 1,
        })
        discipline = self.env.ref('bpsp_custom.discipline_str')

        # Create SPK with Block M, Subcontractor, and Planned End 2026-12-15
        spk = self.env['construction.spk'].create({
            'project_id': proj.id,
            'stage_id': stage_m.id,
            'discipline_id': discipline.id,
            'partner_id': subcon.id,
            'date_start': '2026-12-01',
            'date_end': '2026-12-15',
            'line_ids': [(0, 0, {'name': 'Structure Framing', 'qty': 2, 'unit_price': 10000000})],
        })

        # Units in Block M must be auto-populated into task_ids
        self.assertEqual(len(spk.task_ids), 2)
        self.assertIn(t1.id, spk.task_ids.ids)
        self.assertIn(t2.id, spk.task_ids.ids)

        # Both units must have subcontractor and deadline auto-assigned
        self.assertEqual(t1.bpsp_subcontractor_id, subcon)
        self.assertEqual(t2.bpsp_subcontractor_id, subcon)
        self.assertTrue(t1.date_deadline)
        self.assertEqual(str(t1.date_deadline)[:10], '2026-12-15')
        self.assertEqual(str(t2.date_deadline)[:10], '2026-12-15')

        # Subcontractor user must be present in assignees (user_ids)
        self.assertTrue(t1.user_ids)
        self.assertTrue(t2.user_ids)
        self.assertIn('CV Mandor Jaya Test', [u.name for u in t1.user_ids])
        self.assertIn('CV Mandor Jaya Test', [u.name for u in t2.user_ids])

    def test_47_spk_multi_discipline_product_and_rab_limit(self):
        """Verify One2many disciplines on SPK, computed product on Scope of Work, and Project RAB budget cap."""
        disc_plumbing = self.env['construction.discipline'].create({
            'name': 'Plumbing Test',
            'code': 'PLB-T47',
        })
        disc_elec = self.env['construction.discipline'].create({
            'name': 'Electrical Test',
            'code': 'ELC-T47',
        })

        svc_plumbing = self.env['product.product'].create({
            'name': 'Jasa Plumbing',
            'type': 'service',
            'discipline_id': disc_plumbing.id,
        })
        svc_elec = self.env['product.product'].create({
            'name': 'Jasa Electrical',
            'type': 'service',
            'discipline_id': disc_elec.id,
        })

        project = self.env['project.project'].create({
            'name': 'Project RAB Service Test',
            'bpsp_code': 'RST',
            'rab_line_ids': [
                (0, 0, {
                    'product_id': svc_plumbing.id,
                    'approved_qty': 0.0,
                    'estimated_price': 50000.0,
                }),
                (0, 0, {
                    'product_id': svc_elec.id,
                    'approved_qty': 0.0,
                    'estimated_price': 50000.0,
                }),
            ],
        })
        task1 = self.env['project.task'].create({'name': 'Unit 01', 'project_id': project.id})
        task2 = self.env['project.task'].create({'name': 'Unit 02', 'project_id': project.id})
        partner = self.env['res.partner'].create({'name': 'Subcon Plumbing Test'})

        # Create SPK with One2many disciplines and Scope of Work lines referencing only discipline_id
        spk1 = self.env['construction.spk'].create({
            'project_id': project.id,
            'task_ids': [(6, 0, [task1.id])],
            'partner_id': partner.id,
            'date_start': '2026-04-01',
            'date_end': '2026-04-30',
            'discipline_line_ids': [
                (0, 0, {'discipline_id': disc_plumbing.id}),
                (0, 0, {'discipline_id': disc_elec.id}),
            ],
            'line_ids': [
                (0, 0, {
                    'discipline_id': disc_plumbing.id,
                    'name': 'Pekerjaan Plumbing Unit 01',
                    'qty': 1.0,
                    'unit_price': 40000.0,
                }),
                (0, 0, {
                    'discipline_id': disc_elec.id,
                    'name': 'Pekerjaan Electrical Unit 01',
                    'qty': 1.0,
                    'unit_price': 25000.0,
                }),
            ],
        })

        self.assertEqual(len(spk1.discipline_line_ids), 2)
        self.assertEqual(spk1.discipline_ids, disc_plumbing | disc_elec)
        self.assertEqual(spk1.line_ids[0].product_id, svc_plumbing)
        self.assertEqual(spk1.line_ids[1].product_id, svc_elec)

        # Confirming SPK1 (40,000 <= 50,000 RAB) succeeds
        spk1.action_confirm()
        self.assertEqual(spk1.state, 'confirmed')

        # Second SPK requesting 20,000 directly on create (40,000 + 20,000 = 60,000 > 50,000) must fail
        with self.assertRaises(ValidationError):
            self.env['construction.spk'].create({
                'project_id': project.id,
                'task_ids': [(6, 0, [task2.id])],
                'partner_id': partner.id,
                'date_start': '2026-04-01',
                'date_end': '2026-04-30',
                'discipline_line_ids': [
                    (0, 0, {'discipline_id': disc_plumbing.id}),
                ],
                'line_ids': [
                    (0, 0, {
                        'discipline_id': disc_plumbing.id,
                        'name': 'Pekerjaan Plumbing Unit 02',
                        'qty': 1.0,
                        'unit_price': 20000.0,
                    }),
                ],
            })

        # Create SPK2 within remaining budget (10,000 -> total 50,000), then try to exceed via write -> RedirectWarning to Addendum Wizard
        spk2 = self.env['construction.spk'].create({
            'project_id': project.id,
            'task_ids': [(6, 0, [task2.id])],
            'partner_id': partner.id,
            'date_start': '2026-04-01',
            'date_end': '2026-04-30',
            'discipline_line_ids': [
                (0, 0, {'discipline_id': disc_plumbing.id}),
            ],
            'line_ids': [
                (0, 0, {
                    'discipline_id': disc_plumbing.id,
                    'name': 'Pekerjaan Plumbing Unit 02',
                    'qty': 1.0,
                    'unit_price': 10000.0,
                }),
            ],
        })
        self.assertEqual(spk2.line_ids[0].product_id, svc_plumbing)

        # Discipline not in Approved RAB cannot auto-pick a product and blocks SPK save
        disc_paint = self.env['construction.discipline'].create({'name': 'Pengecatan Test', 'code': 'PNT'})
        self.env['product.product'].create({
            'name': 'Jasa Pengecatan Test',
            'type': 'service',
            'discipline_id': disc_paint.id,
        })
        with self.assertRaises(ValidationError):
            self.env['construction.spk'].create({
                'project_id': project.id,
                'task_ids': [(6, 0, [task2.id])],
                'partner_id': partner.id,
                'date_start': '2026-04-01',
                'date_end': '2026-04-30',
                'discipline_line_ids': [(0, 0, {'discipline_id': disc_paint.id})],
                'line_ids': [(0, 0, {
                    'discipline_id': disc_paint.id,
                    'name': 'Pekerjaan Pengecatan Unit 02',
                    'qty': 1.0,
                    'unit_price': 5000.0,
                })],
            })
        with self.assertRaises(RedirectWarning):
            spk2.write({'line_ids': [(1, spk2.line_ids[0].id, {'unit_price': 20000.0})]})

        spk2.action_confirm()
        self.assertEqual(spk2.state, 'confirmed')

    def test_48_project_auto_creates_site_location(self):
        """Verify creating a project auto-creates an internal site location and defaults it on SPKs."""
        project = self.env['project.project'].create({
            'name': 'Cluster Permata Test 48',
            'bpsp_code': 'CPT48',
        })
        self.assertTrue(project.site_location_id)
        self.assertEqual(project.site_location_id.name, 'Cluster Permata Test 48')
        self.assertEqual(project.site_location_id.usage, 'internal')
        self.assertFalse(project.site_location_id.location_id)
        self.assertTrue(project.site_location_id.is_site_location)

        task = self.env['project.task'].create({'name': 'Unit 01', 'project_id': project.id})
        partner = self.env['res.partner'].create({'name': 'Subcon Site Test 48'})
        spk = self.env['construction.spk'].create({
            'project_id': project.id,
            'task_ids': [(6, 0, [task.id])],
            'partner_id': partner.id,
            'discipline_id': self.env['construction.discipline'].search([], limit=1).id,
            'date_start': '2026-04-01',
            'date_end': '2026-04-30',
        })
        self.assertEqual(spk.site_location_id, project.site_location_id)

    def test_49_project_marked_started_on_first_spk_start(self):
        """Verify project.is_started becomes True and sets actual_start_date when its first SPK starts."""
        project = self.env['project.project'].create({
            'name': 'Project Start Flag Test 49',
            'bpsp_code': 'PSF49',
        })
        self.assertFalse(project.is_started)
        self.assertFalse(project.actual_start_date)

        task = self.env['project.task'].create({'name': 'Unit 01', 'project_id': project.id})
        partner = self.env['res.partner'].create({'name': 'Subcon Start Test 49'})
        disc = self.env['construction.discipline'].search([], limit=1)
        spk = self.env['construction.spk'].create({
            'project_id': project.id,
            'task_ids': [(6, 0, [task.id])],
            'partner_id': partner.id,
            'discipline_id': disc.id,
            'date_start': '2026-04-01',
            'date_end': '2026-04-30',
            'line_ids': [(0, 0, {
                'discipline_id': disc.id,
                'name': 'Pekerjaan Pondasi',
                'unit_price': 1000000.0,
            })],
        })
        spk.action_confirm()
        self.assertFalse(project.is_started)

        spk.action_progress()
        self.assertTrue(project.is_started)
        self.assertTrue(project.actual_start_date)

    def test_50_project_and_spk_dynamic_addenda(self):
        """Verify started Project & SPK lock direct edits and apply changes via dynamic Addendum wizards."""
        disc = self.env['construction.discipline'].create({'name': 'Addendum Disc 50', 'code': 'ADD50'})
        svc = self.env['product.product'].create({'name': 'Jasa Add50', 'type': 'service', 'discipline_id': disc.id})
        mat = self.env['product.product'].create({'name': 'Semen Add50', 'type': 'consu', 'is_storable': True})

        project = self.env['project.project'].create({
            'name': 'Project Addendum Test 50',
            'bpsp_code': 'PAT50',
            'rab_line_ids': [
                (0, 0, {'product_id': svc.id, 'approved_qty': 0.0, 'estimated_price': 100000.0}),
                (0, 0, {'product_id': mat.id, 'approved_qty': 50.0, 'estimated_price': 10000.0}),
            ],
        })
        task = self.env['project.task'].create({'name': 'Unit 01', 'project_id': project.id})
        partner = self.env['res.partner'].create({'name': 'Subcon Add50'})
        spk = self.env['construction.spk'].create({
            'project_id': project.id,
            'task_ids': [(6, 0, [task.id])],
            'partner_id': partner.id,
            'discipline_id': disc.id,
            'date_start': '2026-04-01',
            'date_end': '2026-04-30',
            'line_ids': [(0, 0, {'discipline_id': disc.id, 'name': 'Jasa Add50', 'unit_price': 80000.0})],
            'material_ids': [(0, 0, {'product_id': mat.id, 'uom_id': mat.uom_id.id, 'planned_qty': 20.0})],
        })
        spk.action_confirm()
        spk.action_progress()
        self.assertTrue(project.is_started)

        # Direct edit on started Project RAB / tolerance raises RedirectWarning
        with self.assertRaises(RedirectWarning):
            project.write({'bpsp_material_tolerance_percent': 15.0})
        with self.assertRaises(RedirectWarning):
            project.rab_line_ids[0].write({'estimated_price': 150000.0})

        # Direct edit on started SPK Scope / Material Planned Qty raises RedirectWarning
        with self.assertRaises(RedirectWarning):
            spk.write({'line_ids': [(1, spk.line_ids[0].id, {'unit_price': 90000.0})]})
        with self.assertRaises(RedirectWarning):
            spk.write({'material_ids': [(1, spk.material_ids[0].id, {'planned_qty': 30.0})]})

        # Consumed qty (actual_qty) remains editable on started SPK without Addendum
        spk.write({'material_ids': [(1, spk.material_ids[0].id, {'actual_qty': 10.0})]})
        self.assertEqual(spk.material_ids[0].actual_qty, 10.0)

        # Raise Project RAB via Project Addendum Wizard
        proj_wiz = self.env['project.addendum.wizard'].create({
            'project_id': project.id,
            'subject': 'Raise RAB for Jasa & Tolerance',
            'description': 'Additional scope approved by management.',
            'change_rab': True,
            'rab_line_ids': [(0, 0, {
                'product_id': svc.id,
                'new_approved_qty': 0.0,
                'new_estimated_price': 150000.0,
            })],
            'change_tolerance': True,
            'new_tolerance_percent': 10.0,
        })
        proj_wiz.action_create_project_addendum()
        self.assertEqual(project.bpsp_material_tolerance_percent, 10.0)
        self.assertEqual(project.rab_line_ids.filtered(lambda r: r.product_id == svc).estimated_price, 150000.0)

        # Raise SPK Scope & Material via Dynamic SPK Addendum Wizard
        spk_wiz = self.env['spk.addendum.wizard'].create({
            'spk_id': spk.id,
            'subject': 'Add Scope & Material Qty',
            'description': 'Site needs extra work and cement.',
            'change_scope': True,
            'scope_line_ids': [(0, 0, {
                'discipline_id': disc.id,
                'product_id': svc.id,
                'name': 'Jasa Add50',
                'unit_price': 120000.0,
            })],
            'change_material': True,
            'material_line_ids': [(0, 0, {
                'product_id': mat.id,
                'uom_id': mat.uom_id.id,
                'planned_qty': 35.0,
            })],
        })
        spk_wiz.action_create_addendum()
        self.assertEqual(spk.total_work_value, 120000.0)
        self.assertEqual(spk.grand_total, 120000.0)
        self.assertEqual(spk.material_ids[0].planned_qty, 35.0)

        # Transfer Materials to Site after Addendum should transfer the 35 planned qty (or delta if partial already issued)
        spk.action_issue_materials()
        self.assertEqual(len(spk.picking_ids), 1)
        self.assertEqual(spk.picking_ids[0].move_ids[0].product_uom_qty, 35.0)
        spk.picking_ids[0].move_ids[0].quantity = 35.0
        spk.picking_ids[0].button_validate()
        self.assertEqual(spk.material_ids[0].delivered_qty, 35.0)

        # Raise Material again via second Addendum to 45 -> action_issue_materials creates a NEW picking for delta 10
        spk_wiz2 = self.env['spk.addendum.wizard'].create({
            'spk_id': spk.id,
            'subject': 'Extra 10 Cement',
            'description': 'Second addendum for 10 more bags.',
            'change_material': True,
            'material_line_ids': [(0, 0, {
                'product_id': mat.id,
                'uom_id': mat.uom_id.id,
                'planned_qty': 45.0,
            })],
        })
        spk_wiz2.action_create_addendum()
        self.assertEqual(spk.material_ids[0].qty_to_transfer, 10.0)
        spk.action_issue_materials()
        self.assertEqual(len(spk.picking_ids), 2)
        self.assertEqual(spk.picking_ids.sorted('id')[-1].move_ids[0].product_uom_qty, 10.0)


@tagged('post_install', '-at_install')
class TestSpkSignatures(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.bpsp_require_spk_4_signatures = True
        group_user = cls.env.ref('base.group_user')
        group_spk_creator = cls.env.ref('bpsp_custom.group_spk_creator')
        group_spk_manager = cls.env.ref('bpsp_custom.group_spk_manager')
        group_account_user = cls.env.ref('account.group_account_user')

        cls.pm_user = cls.env['res.users'].create({
            'name': 'PM Signer',
            'login': 'pm_sig@bpsp.invalid',
            'email': 'pm_sig@bpsp.invalid',
            'group_ids': [Command.set([group_user.id, group_spk_creator.id])],
        })
        cls.gm_user = cls.env['res.users'].create({
            'name': 'GM Signer',
            'login': 'gm_sig@bpsp.invalid',
            'email': 'gm_sig@bpsp.invalid',
            'group_ids': [Command.set([group_user.id, group_spk_manager.id])],
        })
        cls.dir_user = cls.env['res.users'].create({
            'name': 'Direktur Signer',
            'login': 'dir_sig@bpsp.invalid',
            'email': 'dir_sig@bpsp.invalid',
            'group_ids': [Command.set([group_user.id, group_spk_manager.id])],
        })
        cls.fin_user = cls.env['res.users'].create({
            'name': 'Finance Signer',
            'login': 'fin_sig@bpsp.invalid',
            'email': 'fin_sig@bpsp.invalid',
            'group_ids': [Command.set([group_user.id, group_account_user.id])],
        })
        cls.project = cls.env['project.project'].create({'name': 'Sig Project', 'bpsp_code': 'SIG'})
        cls.task = cls.env['project.task'].create({'name': 'Unit S1', 'project_id': cls.project.id})
        cls.partner = cls.env['res.partner'].create({'name': 'CV Mandor Sig', 'phone': '08123456'})
        cls.discipline = cls.env.ref('bpsp_custom.discipline_str')
        # 1x1 transparent PNG base64
        cls.sample_sig = (
            b'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk'
            b'+A8AAQUBAScY42YAAAAASUVORK5CYII='
        )

    def _create_draft_spk(self):
        return self.env['construction.spk'].create({
            'project_id': self.project.id,
            'task_ids': [Command.set([self.task.id])],
            'partner_id': self.partner.id,
            'user_id': self.pm_user.id,
            'gm_id': self.gm_user.id,
            'director_id': self.dir_user.id,
            'finance_user_id': self.fin_user.id,
            'discipline_id': self.discipline.id,
            'date_start': '2026-05-01',
            'date_end': '2026-05-30',
            'line_ids': [(0, 0, {
                'discipline_id': self.discipline.id,
                'name': 'Pekerjaan Struktur S1',
                'qty': 1.0,
                'unit_price': 11000000.0,
            })],
        })

    def test_01_sequential_4_party_signatures_and_auto_confirm(self):
        spk = self._create_draft_spk()
        self.assertEqual(spk.state, 'draft')
        # Indonesian amount_words & defaults
        self.assertEqual(spk.amount_words, 'Sebelas Juta Rupiah')

        # Direct confirm blocked when 4-signature gate is enabled
        with self.assertRaises(UserError):
            spk.action_confirm()

        spk.with_user(self.pm_user).action_submit_for_approval()
        self.assertEqual(spk.state, 'pending_approval')
        self.assertEqual(spk.approval_step, 'pm')

        # Out-of-order signing blocked
        with self.assertRaises(UserError):
            spk.with_user(self.gm_user)._apply_internal_signature('gm', self.sample_sig)

        # Step 1: PM signs
        wiz1 = self.env['spk.sign.wizard'].with_user(self.pm_user).create({
            'spk_id': spk.id,
            'approval_step': 'pm',
            'signature': self.sample_sig,
        })
        wiz1.action_sign_and_approve()
        self.assertEqual(spk.approval_step, 'gm')
        self.assertEqual(spk.pm_signed_by, self.pm_user)

        # Step 2: GM signs (wrong user blocked)
        with self.assertRaises(UserError):
            spk.with_user(self.pm_user)._apply_internal_signature('gm', self.sample_sig)
        wiz2 = self.env['spk.sign.wizard'].with_user(self.gm_user).create({
            'spk_id': spk.id,
            'approval_step': 'gm',
            'signature': self.sample_sig,
        })
        wiz2.action_sign_and_approve()
        self.assertEqual(spk.approval_step, 'director')
        self.assertEqual(spk.gm_signed_by, self.gm_user)

        # Step 3: Director signs
        wiz3 = self.env['spk.sign.wizard'].with_user(self.dir_user).create({
            'spk_id': spk.id,
            'approval_step': 'director',
            'signature': self.sample_sig,
        })
        wiz3.action_sign_and_approve()
        self.assertEqual(spk.approval_step, 'finance')
        self.assertEqual(spk.director_signed_by, self.dir_user)

        # Step 4: Finance signs -> auto-confirms SPK
        wiz4 = self.env['spk.sign.wizard'].with_user(self.fin_user).create({
            'spk_id': spk.id,
            'approval_step': 'finance',
            'signature': self.sample_sig,
        })
        wiz4.action_sign_and_approve()
        self.assertTrue(spk.is_fully_signed)
        self.assertEqual(spk.approval_step, 'done')
        self.assertEqual(spk.state, 'confirmed')
        self.assertEqual(spk.finance_signed_by, self.fin_user)

    def test_02_cannot_delete_non_draft_spk(self):
        draft_spk = self._create_draft_spk()
        draft_spk.unlink()

        spk = self._create_draft_spk()
        spk.with_user(self.pm_user).action_submit_for_approval()
        with self.assertRaises(UserError):
            spk.unlink()

        spk.with_user(self.pm_user)._apply_internal_signature('pm', self.sample_sig)
        spk.with_user(self.gm_user)._apply_internal_signature('gm', self.sample_sig)
        spk.with_user(self.dir_user)._apply_internal_signature('director', self.sample_sig)
        spk.with_user(self.fin_user)._apply_internal_signature('finance', self.sample_sig)
        self.assertEqual(spk.state, 'confirmed')
        with self.assertRaises(UserError):
            spk.unlink()

    def test_03_create_rfq_from_confirmed_spk_and_rab_limit(self):
        mat = self.env['product.product'].create({'name': 'Batu Bata RFQ SPK', 'type': 'consu', 'is_storable': True})
        svc = self.env['product.product'].create({'name': 'Jasa Pasang RFQ SPK', 'type': 'service', 'discipline_id': self.discipline.id})
        vendor = self.env['res.partner'].create({'name': 'Vendor Bata RFQ'})
        proj = self.env['project.project'].create({
            'name': 'RFQ SPK Project',
            'bpsp_code': 'RSP',
            'rab_line_ids': [
                (0, 0, {'product_id': svc.id, 'approved_qty': 1.0, 'estimated_price': 5000000.0}),
                (0, 0, {'product_id': mat.id, 'approved_qty': 100.0, 'estimated_price': 1000.0}),
            ],
        })
        task = self.env['project.task'].create({'name': 'Unit R1', 'project_id': proj.id})
        spk = self.env['construction.spk'].create({
            'project_id': proj.id,
            'task_ids': [Command.set([task.id])],
            'partner_id': self.partner.id,
            'user_id': self.pm_user.id,
            'gm_id': self.gm_user.id,
            'director_id': self.dir_user.id,
            'finance_user_id': self.fin_user.id,
            'discipline_id': self.discipline.id,
            'date_start': '2026-05-01',
            'date_end': '2026-05-30',
            'line_ids': [(0, 0, {'discipline_id': self.discipline.id, 'product_id': svc.id, 'name': 'Pasang', 'qty': 1.0, 'unit_price': 2000000.0})],
            'material_ids': [(0, 0, {'product_id': mat.id, 'planned_qty': 60.0})],
        })
        spk.with_user(self.pm_user).action_submit_for_approval()
        with self.assertRaises(UserError):
            spk.action_create_rfq()
        spk.with_user(self.pm_user)._apply_internal_signature('pm', self.sample_sig)
        spk.with_user(self.gm_user)._apply_internal_signature('gm', self.sample_sig)
        spk.with_user(self.dir_user)._apply_internal_signature('director', self.sample_sig)
        spk.with_user(self.fin_user)._apply_internal_signature('finance', self.sample_sig)
        self.assertEqual(spk.state, 'confirmed')

        act = spk.action_create_rfq()
        ctx = act['context']
        self.assertEqual(ctx['default_project_id'], proj.id)
        self.assertEqual(ctx['default_spk_id'], spk.id)
        po = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'project_id': ctx['default_project_id'],
            'spk_id': ctx['default_spk_id'],
            'payment_term_id': self.env.ref('account.account_payment_term_immediate').id,
            'order_line': ctx['default_order_line'],
        })
        self.assertEqual(spk.purchase_count, 1)
        self.assertEqual(po.project_id, proj)
        po_html, _ = self.env['ir.actions.report']._render_qweb_html('purchase.report_purchaseorder', [po.id])
        po_html_str = po_html.decode('utf-8')
        self.assertIn('Termin Pembayaran:', po_html_str)
        self.assertIn('Nomor Referensi:', po_html_str)
        self.assertNotIn('Payment Terms:', po_html_str)
        self.assertNotIn('Untaxed Amount', po_html_str)
        self.assertLess(po_html_str.index('Alamat Pengiriman:'), po_html_str.index('Permintaan Penawaran Harga (RFQ)'))

        # Exceeding Approved RAB (110 > 100) still blocked
        with self.assertRaises(ValidationError):
            self.env['purchase.order'].create({
                'partner_id': vendor.id,
                'project_id': proj.id,
                'spk_id': spk.id,
                'order_line': [(0, 0, {'product_id': mat.id, 'product_qty': 110.0, 'product_uom_id': mat.uom_id.id})],
            })

    def test_04_service_product_multiple_disciplines(self):
        disc_arch = self.env.ref('bpsp_custom.discipline_arc')
        svc_multi = self.env['product.product'].create({
            'name': 'Jasa Multi Discipline Test',
            'type': 'service',
            'discipline_ids': [Command.set([self.discipline.id, disc_arch.id])],
        })
        proj = self.env['project.project'].create({
            'name': 'Multi Disc Project',
            'bpsp_code': 'MDP',
            'rab_line_ids': [
                (0, 0, {'product_id': svc_multi.id, 'approved_qty': 1.0, 'estimated_price': 10000000.0}),
            ],
        })
        task = self.env['project.task'].create({'name': 'Unit M1', 'project_id': proj.id})
        spk = self.env['construction.spk'].create({
            'project_id': proj.id,
            'task_ids': [Command.set([task.id])],
            'partner_id': self.partner.id,
            'discipline_line_ids': [
                (0, 0, {'discipline_id': self.discipline.id}),
                (0, 0, {'discipline_id': disc_arch.id}),
            ],
            'date_start': '2026-05-01',
            'date_end': '2026-05-30',
            'line_ids': [
                (0, 0, {'discipline_id': self.discipline.id, 'name': 'Struktur Multi', 'qty': 1.0, 'unit_price': 2000000.0}),
                (0, 0, {'discipline_id': disc_arch.id, 'name': 'Arsitektur Multi', 'qty': 1.0, 'unit_price': 3000000.0}),
            ],
        })
        self.assertEqual(spk.line_ids[0].product_id, svc_multi)
        self.assertEqual(spk.line_ids[1].product_id, svc_multi)

    def test_05_other_terms_and_approvers_group_locks(self):
        spk = self._create_draft_spk()
        # pm_user has group_spk_creator only (no group_spk_edit_terms, no group_spk_manage_approvers)
        with self.assertRaises(AccessError):
            spk.with_user(self.pm_user).write({'other_terms': 'Modified terms'})
        with self.assertRaises(AccessError):
            spk.with_user(self.pm_user).write({'gm_id': self.pm_user.id})
        with self.assertRaises(AccessError):
            spk.with_user(self.pm_user).write({'director_id': self.pm_user.id})
        with self.assertRaises(AccessError):
            spk.with_user(self.pm_user).write({'finance_user_id': self.pm_user.id})

        # Grant both groups -> edits succeed
        grp_terms = self.env.ref('bpsp_custom.group_spk_edit_terms')
        grp_approvers = self.env.ref('bpsp_custom.group_spk_manage_approvers')
        self.pm_user.write({'group_ids': [Command.link(grp_terms.id), Command.link(grp_approvers.id)]})
        spk.with_user(self.pm_user).write({'other_terms': 'Allowed terms', 'gm_id': self.gm_user.id})
        self.assertEqual(spk.other_terms, 'Allowed terms')

    def test_06_purchase_user_cannot_cancel_confirmed_po_and_menus_configured(self):
        buyer = self.env['res.users'].create({
            'name': 'PO Buyer NonAdmin',
            'login': 'po_buyer_nocancel',
            'email': 'po_buyer_nocancel@bpsp.invalid',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('purchase.group_purchase_user').id,
            ])],
        })
        vendor = self.env['res.partner'].create({'name': 'Cancel Test Vendor', 'supplier_rank': 1})
        prod = self.env['product.product'].create({'name': 'Cancel Test Cement', 'type': 'consu'})
        self.env.company.bpsp_require_rfq_for_po = False
        po = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'order_line': [(0, 0, {'product_id': prod.id, 'product_qty': 2, 'price_unit': 50000})],
        })
        po.button_confirm()
        self.assertEqual(po.state, 'purchase')
        with self.assertRaises(UserError):
            po.with_user(buyer).button_cancel()
        po.button_cancel()
        self.assertEqual(po.state, 'cancel')

        # #18 & #19 menu checks
        self.assertTrue(self.env.ref('bpsp_custom.menu_contacts_customers', raise_if_not_found=False))
        self.assertTrue(self.env.ref('bpsp_custom.menu_contacts_vendors', raise_if_not_found=False))
        unused_active = self.env['ir.ui.menu'].search([
            ('name', 'in', ['Link Tracker', 'Planning', 'Shop Floor', 'Email Marketing', 'Barcode']),
        ])
        self.assertFalse(unused_active)

    def test_07_non_admin_delete_disabled_in_views_and_unlink(self):
        from lxml import etree
        allow_del_group = self.env.ref('bpsp_custom.group_allow_delete')
        sys_group = self.env.ref('base.group_system')
        self.assertIn(allow_del_group, sys_group.implied_ids)

        normal_user = self.env['res.users'].create({
            'name': 'No Delete User',
            'login': 'no_delete_user',
            'email': 'no_delete_user@bpsp.invalid',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('base.group_partner_manager').id,
            ])],
        })
        admin_user = self.env['res.users'].create({
            'name': 'Admin Delete User',
            'login': 'admin_delete_user',
            'email': 'admin_delete_user@bpsp.invalid',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                sys_group.id,
            ])],
        })

        views_non_admin = self.env['res.partner'].with_user(normal_user).get_views([(False, 'form'), (False, 'list')])
        for vtype in ('form', 'list'):
            root = etree.fromstring(views_non_admin['views'][vtype]['arch'].encode('utf-8'))
            self.assertEqual(root.get('delete'), '0')

        views_admin = self.env['res.partner'].with_user(admin_user).get_views([(False, 'form')])
        admin_root = etree.fromstring(views_admin['views']['form']['arch'].encode('utf-8'))
        self.assertNotEqual(admin_root.get('delete'), '0')

        partner = self.env['res.partner'].create({'name': 'Delete Guard Partner'})
        with self.assertRaises(AccessError):
            partner.with_user(normal_user).unlink()
        partner.with_user(admin_user).unlink()
        self.assertFalse(partner.exists())

    def test_08_admin_project_create_only_vendor_bill(self):
        from lxml import etree
        admin_proj = self.env['res.users'].create({
            'name': 'Admin Project Bill User',
            'login': 'admin_proj_bill',
            'email': 'admin_proj_bill@bpsp.invalid',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('bpsp_custom.group_spk_user').id,
                self.env.ref('bpsp_custom.group_admin_project').id,
            ])],
        })
        views = self.env['account.move'].with_user(admin_proj).get_views([(False, 'form'), (False, 'list')])
        for vtype in ('form', 'list'):
            root = etree.fromstring(views['views'][vtype]['arch'].encode('utf-8'))
            self.assertEqual(root.get('edit'), '0')

        vendor = self.env['res.partner'].create({'name': 'Bill Vendor Test', 'supplier_rank': 1})
        prod = self.env['product.product'].create({'name': 'Bill Prod Test', 'type': 'consu'})

        bill = self.env['account.move'].with_user(admin_proj).create({
            'move_type': 'in_invoice',
            'partner_id': vendor.id,
            'invoice_date': '2026-12-10',
            'invoice_line_ids': [(0, 0, {
                'product_id': prod.id,
                'quantity': 2,
                'price_unit': 100000,
            })],
        })
        self.assertTrue(bill.exists())
        self.assertEqual(bill.move_type, 'in_invoice')

        with self.assertRaises(AccessError):
            self.env['account.move'].with_user(admin_proj).create({
                'move_type': 'out_invoice',
                'partner_id': vendor.id,
            })
        with self.assertRaises(AccessError):
            bill.with_user(admin_proj).write({'ref': 'Should Fail'})
        with self.assertRaises(AccessError):
            bill.with_user(admin_proj).unlink()

    def test_09_spk_tax_auto_detect_and_planned_end_done_cron(self):
        from datetime import timedelta
        from odoo import fields
        today = fields.Date.context_today(self.env.user)
        person = self.env['res.partner'].create({'name': 'Subcon Perorangan', 'is_company': False})
        comp = self.env['res.partner'].create({'name': 'Subcon PT Company', 'is_company': True})
        proj = self.env['project.project'].create({'name': 'Tax & Cron Project'})
        task = self.env['project.task'].create({'name': 'Unit A1', 'project_id': proj.id})

        spk = self.env['construction.spk'].create({
            'project_id': proj.id,
            'spk_type': 'unit',
            'task_id': task.id,
            'partner_id': person.id,
            'job_name': 'Tax & Planned End Test',
            'date_start': today - timedelta(days=10),
            'date_end': today + timedelta(days=20),
        })
        self.assertEqual(spk.partner_tax_type, 'person')
        self.assertIn('2%', spk.tax_status)

        spk.partner_id = comp.id
        self.assertEqual(spk.partner_tax_type, 'company')
        self.assertIn('2.65%', spk.tax_status)

        spk.write({'state': 'progress'})
        self.assertFalse(spk.can_mark_done)

        spk.with_context(bypass_addendum_lock=True).write({'date_end': today + timedelta(days=3)})
        self.assertTrue(spk.can_mark_done)

        spk.with_context(bypass_addendum_lock=True).write({'date_end': today})
        self.env['construction.spk']._cron_auto_complete_spk_at_planned_end()
        self.assertEqual(spk.state, 'done')
        self.assertEqual(spk.progress, 100)

    def test_10_spk_po_receipt_routes_directly_to_site_location(self):
        proj = self.env['project.project'].create({'name': 'Direct Site Receipt Project'})
        self.assertTrue(proj.site_location_id)
        task = self.env['project.task'].create({'name': 'Unit B1', 'project_id': proj.id})
        subcon = self.env['res.partner'].create({'name': 'Site Subcon', 'supplier_rank': 1})
        vendor = self.env['res.partner'].create({'name': 'Site Material Vendor', 'supplier_rank': 1})
        prod = self.env['product.product'].create({'name': 'Site Direct Brick', 'type': 'consu', 'is_storable': True})

        spk = self.env['construction.spk'].create({
            'project_id': proj.id,
            'spk_type': 'unit',
            'task_id': task.id,
            'partner_id': subcon.id,
            'job_name': 'Brick Work',
            'date_start': '2026-12-01',
            'date_end': '2026-12-31',
        })
        self.env.company.bpsp_require_rfq_for_po = False

        po_spk = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'project_id': proj.id,
            'spk_id': spk.id,
            'order_line': [(0, 0, {'product_id': prod.id, 'product_qty': 10, 'price_unit': 1000})],
        })
        po_spk.button_confirm()
        picking_spk = po_spk.picking_ids[:1]
        self.assertTrue(picking_spk)
        self.assertEqual(picking_spk.spk_id, spk)
        self.assertEqual(picking_spk.location_dest_id, proj.site_location_id)

        po_proj = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'project_id': proj.id,
            'order_line': [(0, 0, {'product_id': prod.id, 'product_qty': 5, 'price_unit': 1000})],
        })
        po_proj.button_confirm()
        picking_proj = po_proj.picking_ids[:1]
        self.assertTrue(picking_proj)
        self.assertNotEqual(picking_proj.location_dest_id, proj.site_location_id)

    def test_11_po_sign_wizard_and_disetujui_pdf(self):
        import base64
        png_1x1 = base64.b64encode(
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
            b'\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00'
            b'\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
        )
        rfq_mgr = self.env['res.users'].create({
            'name': 'PO Sign RFQ Mgr',
            'login': 'po_sign_rfq_mgr',
            'email': 'po_sign_rfq_mgr@bpsp.invalid',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('bpsp_custom.group_rfq_manager').id,
            ])],
        })
        admin_proj = self.env['res.users'].create({
            'name': 'PO Sign Admin Project',
            'login': 'po_sign_admin_proj',
            'email': 'po_sign_admin_proj@bpsp.invalid',
            'group_ids': [(6, 0, [
                self.env.ref('base.group_user').id,
                self.env.ref('bpsp_custom.group_admin_project').id,
            ])],
        })
        vendor = self.env['res.partner'].create({'name': 'PO Sign Vendor', 'supplier_rank': 1})
        prod = self.env['product.product'].create({'name': 'PO Sign Sand', 'type': 'consu'})
        self.env.company.bpsp_require_rfq_for_po = True
        po = self.env['purchase.order'].create({
            'partner_id': vendor.id,
            'order_line': [(0, 0, {'product_id': prod.id, 'product_qty': 3, 'price_unit': 20000})],
        })
        po.with_user(rfq_mgr).action_bpsp_approve_rfq()
        self.assertEqual(po.state, 'to approve')

        act = po.with_user(admin_proj).action_open_po_sign_wizard()
        self.assertEqual(act['res_model'], 'po.sign.wizard')
        wiz = self.env['po.sign.wizard'].with_user(admin_proj).create({
            'order_id': po.id,
            'signature': png_1x1,
        })
        wiz.action_sign_and_approve()
        self.assertEqual(po.state, 'purchase')
        self.assertTrue(po.bpsp_po_signature)
        self.assertEqual(po.bpsp_po_signed_by, admin_proj)

        html_bytes = self.env['ir.actions.report']._render_qweb_html('purchase.report_purchaseorder', [po.id])[0]
        html_str = html_bytes.decode('utf-8')
        self.assertIn('Disetujui oleh,', html_str)
        self.assertIn(admin_proj.name, html_str)

    def test_12_spk_2_party_approval_flow_and_report_columns(self):
        import base64
        png_1x1 = base64.b64encode(
            b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
            b'\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00'
            b'\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
        )
        proj = self.env['project.project'].create({'name': '2-Party SPK Project'})
        task = self.env['project.task'].create({'name': 'Unit C1', 'project_id': proj.id})
        subcon = self.env['res.partner'].create({'name': '2-Party Subcon', 'supplier_rank': 1})
        spk = self.env['construction.spk'].create({
            'project_id': proj.id,
            'spk_type': 'unit',
            'task_id': task.id,
            'partner_id': subcon.id,
            'approval_flow': 'pm_dir',
            'job_name': '2-Party Work',
            'date_start': '2026-12-01',
            'date_end': '2026-12-31',
            'line_ids': [(0, 0, {'name': 'Main Work', 'qty': 1, 'price_upah': 1000000})],
        })
        spk.action_submit_for_approval()
        self.assertEqual(spk.state, 'pending_approval')
        self.assertEqual(spk.approval_step, 'pm')

        spk._apply_internal_signature('pm', png_1x1)
        self.assertEqual(spk.approval_step, 'director')
        self.assertEqual(spk.state, 'pending_approval')

        spk._apply_internal_signature('director', png_1x1)
        self.assertEqual(spk.approval_step, 'done')
        self.assertEqual(spk.state, 'confirmed')
        self.assertTrue(spk.is_fully_signed)

        html_bytes = self.env['ir.actions.report']._render_qweb_html('bpsp_custom.action_report_spk_agreement', [spk.id])[0]
        html_str = html_bytes.decode('utf-8')
        self.assertIn('Dibuat oleh,', html_str)
        self.assertIn('Direktur', html_str)
        self.assertIn('Pemborong', html_str)
        self.assertNotIn('Diperiksa oleh,', html_str)
        self.assertNotIn('Diketahui,', html_str)
