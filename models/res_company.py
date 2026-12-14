import logging

from odoo import Command, api, fields, models

_logger = logging.getLogger(__name__)

LANG_CODE = 'en_US'
TIMEZONE = 'Asia/Jakarta'

# Seed only: assign existing users into groups by login. Change membership in Settings anytime.
_RFQ_MANAGER_SEED_LOGINS = ('vidz991@gmail.com',)
_ADMIN_PROJECT_SEED_LOGINS = ('elvin.procurement@bpsp.invalid',)


class ResCompany(models.Model):
    _inherit = 'res.company'

    bpsp_po_name_pattern = fields.Char(
        string='PO Number Pattern',
        default='PO/{project}/{year}/{seq:05d}',
        help='Configurable PO name format. Placeholders: {project}, {year}, {seq}.',
    )
    bpsp_spk_name_pattern = fields.Char(
        string='Unit SPK Number Pattern',
        default='SPK/{project}/{year}/{block}{unit}/{seq:03d}',
        help='Configurable pattern for Unit SPK numbering. Placeholders: {project}, {year}, {month}, {block}, {unit}, {seq:03d}.',
    )
    bpsp_spk_general_name_pattern = fields.Char(
        string='General SPK (Pool) Number Pattern',
        default='SPK/{project}/{year}/{block}-POOL/{seq:03d}',
        help='Configurable pattern for General (Pool) SPK numbering. Placeholders: {project}, {year}, {month}, {block}, {seq:03d}.',
    )
    bpsp_material_tolerance_percent = fields.Float(
        string='Material Tolerance (%)',
        default=0.0,
        help='Allowed leftover / variance percent for material issue (voice-note requirement).',
    )
    bpsp_hide_qty_trailing_zeros = fields.Boolean(
        string='Hide Trailing Zeros on Quantity',
        default=True,
        help='Show quantities without trailing .00; monetary prices keep decimals.',
    )
    bpsp_require_rfq_for_po = fields.Boolean(
        string='PO Must Come From Approved RFQ',
        default=True,
        help='When enabled, users cannot create a PO directly; RFQ Manager approval creates the PO.',
    )
    bpsp_stock_require_outbound_approval = fields.Boolean(
        string='Require Outbound Transfer Approval',
        default=True,
        help='When enabled, warehouse transfers issuing materials to site without a confirmed SPK requisition reference require approval from a Stock Transfer Approver.',
    )
    bpsp_stock_require_intersite_approval = fields.Boolean(
        string='Require Inter-Site Transfer Approval',
        default=True,
        help='When enabled, moving stock between different construction site locations requires approval from a Stock Transfer Approver.',
    )
    bpsp_stock_require_transfer_photo = fields.Boolean(
        string='Require Photo on Internal Transfer',
        default=False,
        help='When enabled, validating internal stock transfers or SPK material issues requires an uploaded physical proof photo or document.',
    )
    bpsp_stock_require_receipt_document = fields.Boolean(
        string='Require Document on Goods Receipt',
        default=False,
        help='When enabled, validating incoming vendor receipts requires an attached delivery note / Surat Jalan vendor document.',
    )
    bpsp_require_spk_4_signatures = fields.Boolean(
        string='Require 4-Party SPK Signatures',
        default=True,
        help='When enabled, SPKs require sequential signatures from Project Manager, Director, Finance Manager, and Subcontractor before confirmation.',
    )

    @api.model
    def _bpsp_apply_foundation(self):
        """Company locale and warehouse skeleton from the construction SRS.

        Legal name, address, NPWP, and real site names stay untouched until
        the client data sheet is filled in.
        """
        self._bpsp_set_currency_idr()
        self._bpsp_install_bahasa()
        self._bpsp_set_timezone()
        self._bpsp_setup_indonesia_coa()
        self._bpsp_setup_accounting_accounts_and_journals()
        self._bpsp_set_avco()
        self._bpsp_setup_inventory_valuation()
        self._bpsp_setup_accounting_master_data()
        self._bpsp_set_warehouse()
        self._bpsp_set_site_route()
        self._bpsp_set_report_layout()
        self._bpsp_enable_uom_group()
        self._bpsp_sync_product_disciplines()

    @api.model
    def _bpsp_sync_product_disciplines(self):
        """Migrate legacy single discipline_id on products into multi-discipline discipline_ids."""
        products = self.env['product.template'].sudo().search([
            ('discipline_id', '!=', False),
            ('discipline_ids', '=', False),
        ])
        for prod in products:
            prod.discipline_ids = [Command.link(prod.discipline_id.id)]

    @api.model
    def _bpsp_enable_uom_group(self):
        """Ensure standard Units of Measure (uom.group_uom) is active for internal users."""
        group_uom = self.env.ref('uom.group_uom', raise_if_not_found=False)
        group_user = self.env.ref('base.group_user', raise_if_not_found=False)
        if group_uom and group_user and group_uom not in group_user.implied_ids:
            group_user.write({'implied_ids': [Command.link(group_uom.id)]})

    @api.model
    def _bpsp_set_report_layout(self):
        """Configure standard report layout to prevent Odoo from popping up document layout configurator wizard."""
        layout = self.env.ref('web.external_layout_standard', raise_if_not_found=False)
        for company in self.search([]):
            if not company.external_report_layout_id and layout:
                company.external_report_layout_id = layout.id

    @api.model
    def _bpsp_seed_purchase_groups(self):
        """Put known logins into RFQ Manager / Admin Project groups once.

        Does not remove other members. Safe to re-run on upgrade.
        """
        mapping = [
            ('bpsp_custom.group_rfq_manager', _RFQ_MANAGER_SEED_LOGINS),
            ('bpsp_custom.group_admin_project', _ADMIN_PROJECT_SEED_LOGINS),
        ]
        Users = self.env['res.users'].sudo()
        for xmlid, logins in mapping:
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if not group:
                _logger.warning('BPSP: group %s missing; skip seed.', xmlid)
                continue
            for login in logins:
                user = Users.search([('login', '=', login)], limit=1)
                if not user:
                    _logger.info('BPSP: seed login %s not found for %s.', login, xmlid)
                    continue
                if group not in user.group_ids:
                    user.write({'group_ids': [Command.link(group.id)]})
                    _logger.info('BPSP: linked %s → %s', login, group.display_name)

    @api.model
    def _bpsp_set_currency_idr(self):
        idr = self.with_context(active_test=False).env.ref('base.IDR', raise_if_not_found=False)
        if not idr:
            _logger.warning('BPSP: currency IDR was not found.')
            return
        if not idr.active:
            idr.active = True
        if idr.rounding != 1.0 and not idr._has_accounting_entries():
            idr.rounding = 1.0
        company = self.env.company
        if company.currency_id != idr:
            company.currency_id = idr

    @api.model
    def _bpsp_install_bahasa(self):
        """Set English (en_US) as default language across the system per client requirement."""
        self.env['ir.default'].set('res.partner', 'lang', 'en_US')
        company = self.env.company
        if company.partner_id.lang != 'en_US':
            company.partner_id.lang = 'en_US'
        users = self.env['res.users'].search([])
        users.write({'lang': 'en_US'})
        partners = self.env['res.partner'].search([('lang', '!=', 'en_US')])
        if partners:
            partners.write({'lang': 'en_US'})

    @api.model
    def _bpsp_set_timezone(self):
        self.env['ir.default'].set('res.users', 'tz', TIMEZONE)
        users = self.env['res.users'].search([('share', '=', False)])
        for user in users.filtered(lambda user: not user.tz or user.tz in ('UTC', 'GMT')):
            user.tz = TIMEZONE

    @api.model
    def _bpsp_set_avco(self):
        company = self.env.company
        if 'cost_method' not in company._fields:
            return
        if company.cost_method != 'average':
            company.cost_method = 'average'
        if hasattr(company, '_set_category_defaults'):
            company._set_category_defaults()
        categories = self.env['product.category'].search([])
        pending = categories.filtered(lambda category: category.property_cost_method != 'average')
        if pending:
            pending.write({'property_cost_method': 'average'})

    @api.model
    def _bpsp_set_warehouse(self):
        warehouse = self.env.ref('stock.warehouse0', raise_if_not_found=False)
        if not warehouse:
            return
        if warehouse.name in ('My Company', 'MyCompany'):
            warehouse.name = 'Gudang Utama'
        parent = warehouse.view_location_id
        if not parent:
            return
        location_model = self.env['stock.location']
        site = location_model.search([
            ('name', '=', 'Site Proyek'),
            ('location_id', '=', parent.id),
            ('company_id', '=', warehouse.company_id.id),
        ], limit=1)
        if not site:
            site = location_model.create({
                'name': 'Site Proyek',
                'usage': 'internal',
                'is_site_location': True,
                'location_id': parent.id,
                'company_id': warehouse.company_id.id,
            })
        elif not site.is_site_location:
            site.write({'is_site_location': True})
        self.env['ir.model.data']._update_xmlids([{
            'xml_id': 'bpsp_custom.stock_location_site',
            'record': site,
            'noupdate': True,
        }])

    @api.model
    def _bpsp_set_site_route(self):
        """Pull route used only when stock is requested at the site location.

        It is not applied to products, so receipts stay in the main warehouse
        until someone transfers them.
        """
        warehouse = self.env.ref('stock.warehouse0', raise_if_not_found=False)
        site = self.env.ref('bpsp_custom.stock_location_site', raise_if_not_found=False)
        if not site and warehouse:
            site = self.env['stock.location'].search([
                ('name', '=', 'Site Proyek'),
                ('location_id', '=', warehouse.view_location_id.id),
            ], limit=1)
        if not warehouse or not site or not warehouse.int_type_id or not warehouse.lot_stock_id:
            return
        route = self.env.ref('bpsp_custom.route_wh_to_site', raise_if_not_found=False)
        if not route:
            route = self.env['stock.route'].create({
                'name': 'Gudang Utama ke Site',
                'product_selectable': False,
                'product_categ_selectable': False,
                'warehouse_selectable': False,
                'company_id': warehouse.company_id.id,
            })
            self.env['ir.model.data']._update_xmlids([{
                'xml_id': 'bpsp_custom.route_wh_to_site',
                'record': route,
                'noupdate': True,
            }])
        rule = self.env.ref('bpsp_custom.rule_wh_to_site', raise_if_not_found=False)
        if not rule:
            rule = self.env['stock.rule'].create({
                'name': 'Transfer Gudang Utama ke Site',
                'action': 'pull',
                'route_id': route.id,
                'location_src_id': warehouse.lot_stock_id.id,
                'location_dest_id': site.id,
                'picking_type_id': warehouse.int_type_id.id,
                'warehouse_id': warehouse.id,
                'procure_method': 'make_to_stock',
                'company_id': warehouse.company_id.id,
            })
            self.env['ir.model.data']._update_xmlids([{
                'xml_id': 'bpsp_custom.rule_wh_to_site',
                'record': rule,
                'noupdate': True,
            }])

    @api.model
    def _bpsp_setup_indonesia_coa(self):
        """Ensure Indonesia country and l10n_id chart of accounts are loaded."""
        company = self.env.company
        country_id = self.env.ref('base.id', raise_if_not_found=False)
        if country_id and not company.country_id:
            company.country_id = country_id
        if not company.chart_template and company.country_id.code == 'ID':
            self.env['account.chart.template'].try_loading('id', company=company, install_demo=False)

    @api.model
    def _bpsp_setup_accounting_accounts_and_journals(self):
        """Ensure BPSP accounts, Cash/Bank journals, and PPh 4(2) 2.65% tax exist."""
        company = self.env.company
        Account = self.env['account.account'].sudo()
        Journal = self.env['account.journal'].sudo()
        Tax = self.env['account.tax'].sudo()

        account_specs = [
            ('100101', 'Kas Besar Umum', 'asset_cash', False),
            ('100103', 'Kas Besar Villa Foresta', 'asset_cash', False),
            ('100201', 'Bank IDR - OCBC NISP 343-4', 'asset_cash', False),
            ('100202', 'Bank IDR - BTN 299-6', 'asset_cash', False),
            ('100203', 'Bank BPR Sejahtera Batam', 'asset_cash', False),
            ('100204', 'Bank BNI 888-9', 'asset_cash', False),
            ('100205', 'Bank BCA 202-4', 'asset_cash', False),
            ('100402', 'Uang Muka Pembelian (Supplier DP)', 'asset_prepayments', True),
            ('120100', 'Persediaan Material Konstruksi', 'asset_current', False),
            ('120200', 'Pekerjaan Dalam Pelaksanaan (WIP)', 'asset_current', False),
            ('210301', 'Hutang PPh Psl. 4 Ay 2 (2.65%)', 'liability_current', False),
            ('62030906', 'Biaya PPh Psl. 4 Ay 2', 'expense', False),
        ]
        accounts_by_code = {}
        for code, name, account_type, reconcile in account_specs:
            acc = Account.search([('code', '=', code), ('company_ids', 'in', [company.id])], limit=1)
            if not acc:
                acc_vals = {
                    'code': code,
                    'name': name,
                    'account_type': account_type,
                    'reconcile': reconcile,
                    'company_ids': [Command.link(company.id)],
                }
                if 'create_asset' in Account._fields:
                    acc_vals['create_asset'] = 'no'
                acc = Account.create(acc_vals)
            accounts_by_code[code] = acc

        journal_specs = [
            ('KBU', 'Kas Besar Umum', 'cash', '100101'),
            ('KBVF', 'Kas Besar Villa Foresta', 'cash', '100103'),
            ('OCBC', 'Bank OCBC NISP 343-4', 'bank', '100201'),
            ('BTN', 'Bank BTN 299-6', 'bank', '100202'),
            ('BPR', 'Bank BPR Sejahtera Batam', 'bank', '100203'),
            ('BNI', 'Bank BNI 888-9', 'bank', '100204'),
            ('BCA', 'Bank BCA 202-4', 'bank', '100205'),
        ]
        for jcode, jname, jtype, acc_code in journal_specs:
            if not Journal.search([('code', '=', jcode), ('company_id', '=', company.id)], limit=1):
                Journal.create({
                    'name': jname,
                    'code': jcode,
                    'type': jtype,
                    'default_account_id': accounts_by_code[acc_code].id,
                    'company_id': company.id,
                })

        pph_acc = accounts_by_code['210301']
        if not Tax.search([
            ('name', '=', 'PPh 4(2) 2.65%'),
            ('type_tax_use', '=', 'purchase'),
            ('company_id', '=', company.id),
        ], limit=1):
            Tax.create({
                'name': 'PPh 4(2) 2.65%',
                'type_tax_use': 'purchase',
                'amount_type': 'percent',
                'amount': -2.65,
                'company_id': company.id,
                'invoice_repartition_line_ids': [
                    Command.create({'repartition_type': 'base', 'factor_percent': 100.0}),
                    Command.create({'repartition_type': 'tax', 'factor_percent': 100.0, 'account_id': pph_acc.id}),
                ],
                'refund_repartition_line_ids': [
                    Command.create({'repartition_type': 'base', 'factor_percent': 100.0}),
                    Command.create({'repartition_type': 'tax', 'factor_percent': 100.0, 'account_id': pph_acc.id}),
                ],
            })

    @api.model
    def _bpsp_setup_inventory_valuation(self):
        """Enable Anglo-Saxon accounting and Periodic + AVCO valuation for Construction."""
        company = self.env.company
        if 'anglo_saxon_accounting' in company._fields and not company.anglo_saxon_accounting:
            company.anglo_saxon_accounting = True
        acc_inv = self.env['account.account'].sudo().search([
            ('code', '=', '120100'),
            ('company_ids', 'in', [company.id]),
        ], limit=1)
        if acc_inv and 'account_stock_valuation_id' in company._fields and not company.account_stock_valuation_id:
            company.account_stock_valuation_id = acc_inv
        if 'account_stock_journal_id' in company._fields and not company.account_stock_journal_id:
            general_journal = self.env['account.journal'].sudo().search([
                ('type', '=', 'general'),
                ('company_id', '=', company.id),
            ], limit=1)
            if general_journal:
                company.account_stock_journal_id = general_journal

        categ = self.env.ref('bpsp_custom.product_category_construction', raise_if_not_found=False)
        if categ:
            categs = self.env['product.category'].sudo().search([('id', 'child_of', categ.id)])
            vals = {'property_cost_method': 'average', 'property_valuation': 'periodic'}
            if acc_inv:
                vals['property_stock_valuation_account_id'] = acc_inv.id
            categs.write(vals)

    @api.model
    def _bpsp_setup_accounting_master_data(self):
        """Seed PT BCP customer and Jasa Konstruksi Pembangunan Unit service product."""
        Partner = self.env['res.partner'].sudo()
        if not Partner.search([('name', '=', 'PT. Buana Cipta Propertindo (PT BCP)')], limit=1):
            Partner.create({
                'name': 'PT. Buana Cipta Propertindo (PT BCP)',
                'company_type': 'company',
                'customer_rank': 1,
            })

        Product = self.env['product.template'].sudo()
        if not Product.search([('name', '=', 'Jasa Konstruksi Pembangunan Unit')], limit=1):
            categ = self.env.ref('bpsp_custom.product_category_construction', raise_if_not_found=False)
            Product.create({
                'name': 'Jasa Konstruksi Pembangunan Unit',
                'type': 'service',
                'sale_ok': True,
                'purchase_ok': False,
                'categ_id': categ.id if categ else self.env.ref('product.product_category_all').id,
            })

    @api.model
    def _bpsp_hide_unused_menus(self):
        """Archive unused app/menus: Link Tracker, Planning, Shop Floor, Email Marketing, Barcode."""
        target_names = ['Link Tracker', 'Planning', 'Shop Floor', 'Email Marketing', 'Barcode']
        menus = self.env['ir.ui.menu'].sudo().with_context(active_test=False).search([
            ('name', 'in', target_names),
            ('active', '=', True),
        ])
        link_root = self.env.ref('utm.menu_link_tracker_root', raise_if_not_found=False)
        if link_root and link_root.active:
            menus |= link_root
        if menus:
            menus.write({'active': False})
