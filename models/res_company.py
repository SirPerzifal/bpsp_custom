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

    @api.model
    def _bpsp_apply_foundation(self):
        """Company locale and warehouse skeleton from the construction SRS.

        Legal name, address, NPWP, and real site names stay untouched until
        the client data sheet is filled in.
        """
        self._bpsp_set_currency_idr()
        self._bpsp_install_bahasa()
        self._bpsp_set_timezone()
        self._bpsp_set_avco()
        self._bpsp_set_warehouse()
        self._bpsp_set_site_route()
        self._bpsp_set_report_layout()
        self._bpsp_enable_uom_group()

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
