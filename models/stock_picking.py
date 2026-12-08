from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    spk_id = fields.Many2one(
        'construction.spk',
        string='SPK (Work Order)',
        index=True,
        copy=False,
        tracking=True,
    )
    project_id = fields.Many2one(
        'project.project',
        string='Construction Project',
        related='spk_id.project_id',
        store=True,
        index=True,
    )
    task_id = fields.Many2one(
        'project.task',
        string='Unit Task',
        related='spk_id.task_id',
        store=True,
        index=True,
    )
    picking_category = fields.Selection(
        [
            ('internal', 'Internal Transfer'),
            ('issue', 'Site Material Issue'),
            ('return', 'Site Material Return'),
        ],
        string='Picking Category',
        default='internal',
        index=True,
        tracking=True,
    )
    requisition_ref = fields.Char(
        string='Material Requisition Ref',
        copy=False,
        tracking=True,
        help='Reference number of Surat Permintaan Material from site.',
    )

    # P1-A03: Stock control & approvals
    bpsp_approval_state = fields.Selection(
        [
            ('none', 'No Approval Required'),
            ('to_approve', 'Waiting Approval'),
            ('approved', 'Approved'),
            ('rejected', 'Rejected'),
        ],
        string='Stock Control Status',
        default='none',
        copy=False,
        tracking=True,
        index=True,
    )
    bpsp_approved_by = fields.Many2one(
        'res.users',
        string='Approved By',
        copy=False,
        readonly=True,
        tracking=True,
    )
    bpsp_approved_date = fields.Datetime(
        string='Approval Date',
        copy=False,
        readonly=True,
    )
    bpsp_reject_reason = fields.Char(
        string='Rejection Reason',
        copy=False,
        tracking=True,
    )

    bpsp_is_intersite = fields.Boolean(
        string='Inter-Site Transfer',
        compute='_compute_bpsp_stock_control_flags',
        store=True,
        index=True,
    )
    bpsp_is_outbound_issue = fields.Boolean(
        string='Outbound Material Issue',
        compute='_compute_bpsp_stock_control_flags',
        store=True,
        index=True,
    )
    bpsp_requires_approval = fields.Boolean(
        string='Requires Approval',
        compute='_compute_bpsp_requires_approval',
        store=True,
    )

    # P1-A06 & P1-A07: Photo on internal transfer & document on goods receipt
    transfer_photo = fields.Image(
        string='Transfer Photo / Bukti Fisik',
        max_width=1920,
        max_height=1920,
        copy=False,
        help='Photo proof of physical material handover / dispatch on site.',
    )
    transfer_photo_filename = fields.Char(string='Transfer Photo Filename')
    receipt_document = fields.Binary(
        string='Vendor Delivery Note',
        attachment=True,
        copy=False,
        help='Vendor delivery note / receipt document received at warehouse.',
    )
    receipt_document_filename = fields.Char(string='Receipt Document Filename')
    has_transfer_attachment = fields.Boolean(
        string='Has Attachment/Photo',
        compute='_compute_has_transfer_attachment',
    )
    bpsp_arrival_status = fields.Selection(
        [
            ('pending', 'Waiting Arrival / En Route'),
            ('arrived', 'Goods Arrived'),
            ('cancelled', 'Cancelled'),
        ],
        string='Arrival Status',
        compute='_compute_bpsp_arrival_status',
        store=True,
        index=True,
    )

    def _compute_has_transfer_attachment(self):
        Attachment = self.env['ir.attachment']
        for picking in self:
            has_att = bool(picking.transfer_photo or picking.receipt_document)
            if not has_att and picking.id:
                has_att = Attachment.search_count([
                    ('res_model', '=', 'stock.picking'),
                    ('res_id', '=', picking.id),
                ]) > 0
            picking.has_transfer_attachment = has_att

    @api.depends('state', 'picking_type_code')
    def _compute_bpsp_arrival_status(self):
        for picking in self:
            if picking.picking_type_code != 'incoming':
                picking.bpsp_arrival_status = False
            elif picking.state == 'done':
                picking.bpsp_arrival_status = 'arrived'
            elif picking.state == 'cancel':
                picking.bpsp_arrival_status = 'cancelled'
            else:
                picking.bpsp_arrival_status = 'pending'

    @api.depends('location_id.is_site_location', 'location_dest_id.is_site_location', 'picking_type_code')
    def _compute_bpsp_stock_control_flags(self):
        for picking in self:
            src_site = bool(picking.location_id.is_site_location)
            dst_site = bool(picking.location_dest_id.is_site_location)

            # Inter-site transfer: from one site location to another distinct site location
            picking.bpsp_is_intersite = bool(src_site and dst_site and picking.location_id != picking.location_dest_id)

            # Outbound material issue: delivery out of warehouse into a construction site location
            picking.bpsp_is_outbound_issue = bool(
                picking.picking_type_code == 'outgoing' or
                (picking.picking_type_code == 'internal' and dst_site and not src_site)
            )

    @api.depends(
        'bpsp_is_intersite',
        'bpsp_is_outbound_issue',
        'spk_id',
        'requisition_ref',
        'company_id.bpsp_stock_require_intersite_approval',
        'company_id.bpsp_stock_require_outbound_approval',
    )
    def _compute_bpsp_requires_approval(self):
        for picking in self:
            company = picking.company_id or self.env.company
            # 1. Inter-site transfer requires approval if enabled in settings
            if picking.bpsp_is_intersite and company.bpsp_stock_require_intersite_approval:
                picking.bpsp_requires_approval = True
            # 2. Outbound issue requires approval if enabled AND not backed by a confirmed SPK requisition
            elif (
                picking.bpsp_is_outbound_issue and
                company.bpsp_stock_require_outbound_approval and
                not (picking.spk_id and picking.requisition_ref)
            ):
                picking.bpsp_requires_approval = True
            else:
                picking.bpsp_requires_approval = False

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for rec in records:
            if rec.bpsp_requires_approval:
                if rec.bpsp_approval_state in ('none', False):
                    rec.bpsp_approval_state = 'to_approve'
            elif rec.spk_id and rec.requisition_ref:
                rec.bpsp_approval_state = 'approved'
        return records

    def write(self, vals):
        res = super().write(vals)
        for rec in self:
            if rec.state not in ('done', 'cancel'):
                if rec.bpsp_requires_approval:
                    if rec.bpsp_approval_state in ('none', False):
                        rec.bpsp_approval_state = 'to_approve'
                elif rec.spk_id and rec.requisition_ref and rec.bpsp_approval_state in ('none', False):
                    rec.bpsp_approval_state = 'approved'
        return res

    def action_bpsp_approve_transfer(self):
        for picking in self:
            if not (self.env.user.has_group('bpsp_custom.group_stock_approver') or self.env.is_admin() or self.env.su):
                raise AccessError(_("Only users in the 'Stock Transfer Approver' group can approve stock transfers."))
            picking.write({
                'bpsp_approval_state': 'approved',
                'bpsp_approved_by': self.env.user.id,
                'bpsp_approved_date': fields.Datetime.now(),
                'bpsp_reject_reason': False,
            })
            picking.message_post(body=_("Stock transfer approved by %s.") % self.env.user.name)

    def action_bpsp_reject_transfer(self, reason=''):
        for picking in self:
            if not (self.env.user.has_group('bpsp_custom.group_stock_approver') or self.env.is_admin() or self.env.su):
                raise AccessError(_("Only users in the 'Stock Transfer Approver' group can reject stock transfers."))
            picking.write({
                'bpsp_approval_state': 'rejected',
                'bpsp_reject_reason': reason or '',
            })
            msg = _("Stock transfer rejected by %s.") % self.env.user.name
            if reason:
                msg += " " + _("Reason: %s") % reason
            picking.message_post(body=msg)

    def action_bpsp_reset_to_draft_approval(self):
        for picking in self:
            if not (self.env.user.has_group('bpsp_custom.group_stock_approver') or self.env.is_admin() or self.env.su):
                raise AccessError(_("Only users in the 'Stock Transfer Approver' group can reset transfer approval."))
            picking.write({
                'bpsp_approval_state': 'to_approve' if picking.bpsp_requires_approval else 'none',
                'bpsp_approved_by': False,
                'bpsp_approved_date': False,
                'bpsp_reject_reason': False,
            })
            picking.message_post(body=_("Transfer approval reset to Waiting Approval."))

    def action_open_reject_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Reject Stock Transfer'),
            'res_model': 'stock.picking.reject.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_picking_id': self.id},
        }

    def button_validate(self):
        for picking in self:
            if picking.bpsp_approval_state == 'rejected':
                raise UserError(_("This transfer has been rejected and cannot be validated."))
            if picking.bpsp_requires_approval and picking.bpsp_approval_state == 'to_approve':
                # Approvers and admins auto-approve upon validation
                if self.env.user.has_group('bpsp_custom.group_stock_approver') or self.env.is_admin() or self.env.su:
                    picking.action_bpsp_approve_transfer()
                else:
                    raise AccessError(_("This transfer requires approval from a Stock Transfer Approver before materials can leave the location."))

            company = picking.company_id or self.env.company
            # P1-A06: Require photo on internal transfers / SPK material issues
            if company.bpsp_stock_require_transfer_photo and (
                picking.picking_type_code == 'internal' or picking.picking_category in ('issue', 'internal')
            ):
                if not picking.transfer_photo and not picking.has_transfer_attachment:
                    raise UserError(_("Physical transfer / delivery photo proof must be uploaded before validating internal transfers!"))

            # P1-A07: Require vendor document on goods receipts
            if company.bpsp_stock_require_receipt_document and picking.picking_type_code == 'incoming':
                if not picking.receipt_document and not picking.has_transfer_attachment:
                    raise UserError(_("Vendor delivery note / receipt document must be uploaded before validating incoming goods receipts!"))
        return super().button_validate()
