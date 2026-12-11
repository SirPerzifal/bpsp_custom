import re

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    project_id = fields.Many2one(
        'project.project',
        string='Project',
        help='Related construction project (for PO numbering and RAB control).',
    )
    spk_id = fields.Many2one(
        'construction.spk',
        string='SPK',
        copy=False,
        help='Source SPK when this RFQ/PO was created from a confirmed SPK.',
    )
    bpsp_receiver_info = fields.Char(
        string='Site Receiver Info',
        help='Displayed on custom PO PDF, e.g. receiver name and phone on site.',
    )
    bpsp_require_rfq_for_po = fields.Boolean(
        related='company_id.bpsp_require_rfq_for_po',
        string='PO from Approved RFQ Only',
    )
    bpsp_rfq_approved = fields.Boolean(
        string='RFQ Approved',
        copy=False,
        tracking=True,
        help='True when RFQ Manager approves the RFQ.',
    )
    bpsp_rfq_approved_by = fields.Many2one(
        'res.users',
        string='RFQ Approved By',
        copy=False,
        readonly=True,
    )
    bpsp_rfq_approved_date = fields.Datetime(
        string='RFQ Approval Date',
        copy=False,
        readonly=True,
    )
    bpsp_po_signature = fields.Binary(
        string='Disetujui Oleh (Signature)',
        attachment=True,
        copy=False,
    )
    bpsp_po_signed_by = fields.Many2one(
        'res.users',
        string='Signed By',
        copy=False,
        readonly=True,
    )
    bpsp_po_signed_date = fields.Datetime(
        string='Signed Date',
        copy=False,
        readonly=True,
    )
    bpsp_po_approved = fields.Boolean(
        string='PO Approved',
        copy=False,
        tracking=True,
        help='True when Admin Project approves the PO.',
    )
    bpsp_po_approved_by = fields.Many2one(
        'res.users',
        string='PO Approved By',
        copy=False,
        readonly=True,
    )
    bpsp_po_approved_date = fields.Datetime(
        string='PO Approval Date',
        copy=False,
        readonly=True,
    )
    bpsp_receipt_status = fields.Selection(
        [
            ('no_receipt', 'No Receipts'),
            ('pending', 'Waiting Arrival'),
            ('arrived', 'Goods Arrived (Received)'),
        ],
        string='Receipt Arrival Status',
        compute='_compute_bpsp_receipt_status',
        store=True,
        index=True,
        help='Current receipt arrival status across all warehouse receipts for this order.',
    )

    @api.depends('order_line.qty_received', 'order_line.product_qty', 'picking_ids.state')
    def _compute_bpsp_receipt_status(self):
        for order in self:
            incomings = order.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming' and p.state != 'cancel')
            if not incomings:
                order.bpsp_receipt_status = 'no_receipt'
            elif all(p.state == 'done' for p in incomings):
                order.bpsp_receipt_status = 'arrived'
            else:
                order.bpsp_receipt_status = 'pending'

    def _generate_bpsp_po_number(self):
        """Generate PO number according to company_id.bpsp_po_name_pattern."""
        self.ensure_one()
        pattern = (self.company_id.bpsp_po_name_pattern or 'PO/{project}/{year}/{seq:05d}').strip()
        project_code = (self.project_id.bpsp_code or 'GEN').strip().upper() if self.project_id else 'GEN'
        order_date = self.date_order or fields.Datetime.now()
        year = order_date.year
        month = order_date.month

        match = re.search(r'\{seq(?::([0-9]+)?d)?\}', pattern)
        if match:
            prefix_tpl = pattern[:match.start()]
            suffix_tpl = pattern[match.end():]
        else:
            prefix_tpl = 'PO/{project}/{year}/'
            suffix_tpl = ''

        try:
            prefix = prefix_tpl.format(project=project_code, year=year, month=f"{month:02d}")
        except Exception:
            prefix = f"PO/{project_code}/{year}/"

        try:
            suffix = suffix_tpl.format(project=project_code, year=year, month=f"{month:02d}")
        except Exception:
            suffix = ""

        domain = [
            ('company_id', '=', self.company_id.id),
            ('name', '=like', prefix + '%' + suffix),
        ]
        matching_orders = self.env['purchase.order'].sudo().search(domain)
        max_seq = 0
        for order in matching_orders:
            if order.id == self.id:
                continue
            name = order.name or ''
            if name.startswith(prefix) and (not suffix or name.endswith(suffix)):
                middle = name[len(prefix):len(name) - len(suffix) if suffix else None]
                if middle.isdigit():
                    max_seq = max(max_seq, int(middle))

        next_seq = max_seq + 1

        try:
            return pattern.format(
                project=project_code,
                year=year,
                month=f"{month:02d}",
                seq=next_seq,
            )
        except Exception:
            return f"{prefix}{next_seq:05d}{suffix}"

    def _assign_bpsp_po_number(self):
        """Assign custom PO number if not already formatted with custom pattern."""
        for order in self:
            pattern = order.company_id.bpsp_po_name_pattern
            if not pattern:
                continue
            if order.name and not (order.name in ('/', 'Draft') or order.name.startswith('P0') or order.name.startswith('RFQ')):
                continue
            order.name = order._generate_bpsp_po_number()

    def _check_project_rab_limit(self):
        """Validate line products against project's Approved RAB lines and quantities with UoM conversion."""
        POLine = self.env['purchase.order.line']
        for order in self:
            if not order.project_id or not order.project_id.rab_line_ids:
                continue

            for rab_line in order.project_id.rab_line_ids:
                product = rab_line.product_id
                target_uom = rab_line.uom_id or product.uom_id

                current_lines = order.order_line.filtered(
                    lambda l: not l.display_type and l.product_id == product
                )
                if not current_lines:
                    continue

                req_qty = 0.0
                for line in current_lines:
                    qty = line.product_qty
                    line_uom = line.product_uom_id or product.uom_id
                    if line_uom and target_uom and line_uom != target_uom:
                        try:
                            qty = line_uom._compute_quantity(qty, target_uom)
                        except Exception:
                            pass
                    req_qty += qty

                other_lines = POLine.search([
                    ('order_id.project_id', '=', order.project_id.id),
                    ('product_id', '=', product.id),
                    ('order_id.state', 'in', ('to approve', 'purchase', 'done')),
                    ('order_id', '!=', order.id),
                ])
                already_purchased = 0.0
                for line in other_lines:
                    qty = line.product_qty
                    line_uom = line.product_uom_id or product.uom_id
                    if line_uom and target_uom and line_uom != target_uom:
                        try:
                            qty = line_uom._compute_quantity(qty, target_uom)
                        except Exception:
                            pass
                    already_purchased += qty

                remaining_quota = max(0.0, rab_line.approved_qty - already_purchased)

                if req_qty > remaining_quota:
                    raise ValidationError(_(
                        "Purchase quantity for material '%(product)s' exceeds remaining Approved RAB for project '%(project)s'!\n"
                        "• Approved RAB Quota: %(approved)s %(uom)s\n"
                        "• Previously Purchased / Approved: %(purchased)s %(uom)s\n"
                        "• Available Quota: %(remaining)s %(uom)s\n"
                        "• Requested on this Order: %(requested)s %(uom)s"
                    ) % {
                        'product': product.display_name,
                        'project': order.project_id.name,
                        'approved': rab_line.approved_qty,
                        'uom': target_uom.name or product.uom_id.name,
                        'purchased': already_purchased,
                        'remaining': remaining_quota,
                        'requested': req_qty,
                    })

            for line in order.order_line:
                if line.display_type or not line.product_id:
                    continue
                product = line.product_id
                rab_line = order.project_id.rab_line_ids.filtered(lambda r: r.product_id == product)
                if not rab_line:
                    raise ValidationError(_(
                        "Product '%(product)s' is not registered in Approved RAB for project '%(project)s'!\n"
                        "Only materials listed in Approved RAB are allowed for purchase on this project."
                    ) % {
                        'product': product.display_name,
                        'project': order.project_id.name,
                    })

    @api.constrains('project_id', 'order_line')
    def _constrains_project_rab(self):
        for order in self:
            order._check_project_rab_limit()

    def action_bpsp_approve_rfq(self):
        """Step 1: RFQ Manager approves the RFQ, assigns PO number, and moves it to 'to approve' for Admin Project."""
        for order in self:
            if not order.company_id.bpsp_require_rfq_for_po:
                continue
            if not (self.env.user.has_group('bpsp_custom.group_rfq_manager') or self.env.is_admin() or self.env.su):
                raise AccessError(_("Only users in group 'RFQ Manager' are authorized to approve RFQs."))
            if order.state not in ('draft', 'sent'):
                raise UserError(_("RFQ approval can only be performed in RFQ / Draft status."))
            if not order.order_line:
                raise UserError(_("Cannot approve an RFQ without product lines."))

            order._check_project_rab_limit()
            order.order_line._validate_analytic_distribution()
            order._add_supplier_to_product()
            order._assign_bpsp_po_number()
            order.write({
                'bpsp_rfq_approved': True,
                'bpsp_rfq_approved_by': self.env.user.id,
                'bpsp_rfq_approved_date': fields.Datetime.now(),
                'state': 'to approve',
            })
            order.message_post(
                body=_("RFQ approved by RFQ Manager (%s). PO number assigned: %s. State moved to Waiting Admin Project Approval.") % (
                    self.env.user.name, order.name
                )
            )
        return True

    def button_confirm(self):
        """Block direct confirmation if RFQ Manager has not approved."""
        for order in self:
            if order.company_id.bpsp_require_rfq_for_po and not order.bpsp_rfq_approved:
                raise UserError(_("RFQ has not been approved by the RFQ Manager. Please request RFQ Manager approval first."))
            order._check_project_rab_limit()
            order._assign_bpsp_po_number()
        return super().button_confirm()

    def _approval_allowed(self):
        """In BPSP flow, approval requires Admin Project group."""
        if self.company_id.bpsp_require_rfq_for_po:
            return (
                self.env.user.has_group('bpsp_custom.group_admin_project')
                or self.env.is_admin()
                or self.env.su
            )
        return super()._approval_allowed()

    def button_approve(self, force=False):
        """Step 2: Admin Project approves the PO, confirming it into purchase state."""
        for order in self:
            if order.company_id.bpsp_require_rfq_for_po:
                if not order.bpsp_rfq_approved:
                    raise UserError(_("RFQ has not been approved by the RFQ Manager."))
                if not (self.env.user.has_group('bpsp_custom.group_admin_project') or self.env.is_admin() or self.env.su):
                    raise AccessError(_("Only Admin Project users are authorized to approve Purchase Orders."))
                order._check_project_rab_limit()
                order._assign_bpsp_po_number()
                order.write({
                    'bpsp_po_approved': True,
                    'bpsp_po_approved_by': self.env.user.id,
                    'bpsp_po_approved_date': fields.Datetime.now(),
                })
                order.message_post(
                    body=_("Purchase Order approved by Admin Project (%s) and confirmed.") % self.env.user.name
                )
        return super().button_approve(force=force)

    def button_draft(self):
        """Reset approvals when setting order back to draft."""
        res = super().button_draft()
        self.write({
            'bpsp_rfq_approved': False,
            'bpsp_rfq_approved_by': False,
            'bpsp_rfq_approved_date': False,
            'bpsp_po_approved': False,
            'bpsp_po_approved_by': False,
            'bpsp_po_approved_date': False,
            'bpsp_po_signature': False,
            'bpsp_po_signed_by': False,
            'bpsp_po_signed_date': False,
        })
        return res

    def action_open_po_sign_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Sign & Approve Purchase Order'),
            'res_model': 'po.sign.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_order_id': self.id},
        }

    def _apply_po_signature(self, signature):
        self.ensure_one()
        if not signature:
            raise UserError(_("Please draw or upload a signature first."))
        if not (
            self.env.user.has_group('bpsp_custom.group_admin_project')
            or self.env.user.has_group('purchase.group_purchase_manager')
            or self.env.is_admin()
            or self.env.su
        ):
            raise AccessError(_("You are not authorized to sign/approve this Purchase Order."))
        self.write({
            'bpsp_po_signature': signature,
            'bpsp_po_signed_by': self.env.user.id,
            'bpsp_po_signed_date': fields.Datetime.now(),
        })
        if self.state == 'to approve':
            self.button_approve()
        else:
            self.message_post(body=_("Purchase Order signed by %s.") % self.env.user.name)

    def button_cancel(self):
        """Prevent non-administrators from cancelling confirmed Purchase Orders."""
        if not self.env.is_superuser() and not self.env.user.has_group('base.group_system'):
            confirmed = self.filtered(lambda po: po.state in ('purchase', 'done'))
            if confirmed:
                raise UserError(self.env._(
                    'Confirmed Purchase Orders (%s) cannot be cancelled. Only an Administrator can cancel a confirmed PO.',
                    ', '.join(confirmed.mapped('name')),
                ))
        return super().button_cancel()

    @api.onchange('spk_id')
    def _onchange_spk_id_set_project(self):
        for order in self:
            if order.spk_id and order.spk_id.project_id:
                order.project_id = order.spk_id.project_id

    def _get_destination_location(self):
        self.ensure_one()
        if self.spk_id:
            site_loc = self.spk_id.site_location_id or self.project_id.site_location_id
            if site_loc:
                return site_loc.id
        return super()._get_destination_location()

    def _prepare_picking(self):
        vals = super()._prepare_picking()
        if self.spk_id:
            vals['spk_id'] = self.spk_id.id
            site_loc = self.spk_id.site_location_id or self.project_id.site_location_id
            if site_loc:
                vals['location_dest_id'] = site_loc.id
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            company = self.env['res.company'].browse(vals.get('company_id')) if vals.get('company_id') else self.env.company
            if company.bpsp_require_rfq_for_po and vals.get('state') == 'purchase' and not self.env.su:
                raise UserError(_("Purchase Orders cannot be created directly. Please create an RFQ first."))
        return super().create(vals_list)


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    project_id = fields.Many2one(
        'project.project',
        related='order_id.project_id',
        store=True,
        string='Project',
        readonly=True,
        index=True,
    )
