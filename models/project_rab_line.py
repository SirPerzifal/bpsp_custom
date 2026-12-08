from odoo import _, api, fields, models
from odoo.exceptions import RedirectWarning, ValidationError


class ProjectRabLine(models.Model):
    _name = 'project.rab.line'
    _description = 'Project Approved RAB Line'
    _order = 'project_id, sequence, id'

    project_id = fields.Many2one(
        'project.project',
        string='Project',
        required=True,
        ondelete='cascade',
        index=True,
    )
    sequence = fields.Integer(string='Sequence', default=10)
    product_id = fields.Many2one(
        'product.product',
        string='Material / Product',
        required=True,
    )
    uom_id = fields.Many2one(
        'uom.uom',
        string='UoM',
        related='product_id.uom_id',
        readonly=True,
    )
    approved_qty = fields.Float(
        string='Approved RAB Qty',
        required=True,
        default=0.0,
        digits='Product Unit of Measure',
    )
    estimated_price = fields.Monetary(
        string='Estimated Unit Price',
        currency_field='currency_id',
    )
    currency_id = fields.Many2one(
        'res.currency',
        string='Currency',
        related='project_id.currency_id',
        readonly=True,
    )
    subtotal = fields.Monetary(
        string='Total Budget',
        compute='_compute_subtotal',
        currency_field='currency_id',
        store=True,
    )
    purchased_qty = fields.Float(
        string='Purchased Qty (PO)',
        compute='_compute_usage',
        digits='Product Unit of Measure',
        help='Accumulated purchased quantity on active POs for this project.',
    )
    remaining_qty = fields.Float(
        string='Remaining RAB Quota',
        compute='_compute_usage',
        digits='Product Unit of Measure',
        help='Remaining allowed purchase quantity (Approved - Purchased).',
    )
    notes = fields.Char(string='Notes')

    _sql_constraints = [
        (
            'project_product_unique',
            'unique(project_id, product_id)',
            'This product is already listed in this project approved RAB!',
        ),
    ]

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for line in self:
            if line.product_id:
                line.estimated_price = line.product_id.standard_price or line.product_id.list_price or 0.0

    @api.depends('approved_qty', 'estimated_price', 'product_id.type')
    def _compute_subtotal(self):
        for line in self:
            if line.product_id.type == 'service' and not line.approved_qty:
                line.subtotal = line.estimated_price or 0.0
            else:
                line.subtotal = (line.approved_qty or 0.0) * (line.estimated_price or 0.0)

    def _compute_usage(self):
        POLine = self.env['purchase.order.line']
        for line in self:
            if not line.project_id or not line.product_id:
                line.purchased_qty = 0.0
                line.remaining_qty = line.approved_qty or 0.0
                continue

            po_lines = POLine.search([
                ('order_id.project_id', '=', line.project_id.id),
                ('product_id', '=', line.product_id.id),
                ('order_id.state', 'in', ('to approve', 'purchase', 'done')),
            ])
            purchased = sum(po_lines.mapped('product_qty'))
            line.purchased_qty = purchased
            line.remaining_qty = max(0.0, (line.approved_qty or 0.0) - purchased)

    def _check_project_started_lock(self):
        if self.env.context.get('bypass_addendum_lock'):
            return
        action = self.env.ref('bpsp_custom.action_project_addendum_wizard', raise_if_not_found=False)
        for line in self:
            if line.project_id and line.project_id.is_started:
                msg = _(
                    "Project '%(project)s' has already started. "
                    "Approved RAB lines can only be added or changed via a Project Addendum."
                ) % {'project': line.project_id.name}
                if action:
                    raise RedirectWarning(
                        msg,
                        action.id,
                        _('Create Project Addendum'),
                        {'default_project_id': line.project_id.id},
                    )
                raise ValidationError(msg)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get('bypass_addendum_lock'):
            proj_ids = [v.get('project_id') for v in vals_list if v.get('project_id')]
            if proj_ids:
                started = self.env['project.project'].browse(proj_ids).filtered('is_started')
                if started:
                    proj = started[0]
                    action = self.env.ref('bpsp_custom.action_project_addendum_wizard', raise_if_not_found=False)
                    msg = _(
                        "Project '%(project)s' has already started. "
                        "Approved RAB lines can only be added via a Project Addendum."
                    ) % {'project': proj.name}
                    if action:
                        raise RedirectWarning(msg, action.id, _('Create Project Addendum'), {'default_project_id': proj.id})
                    raise ValidationError(msg)
        return super().create(vals_list)

    def write(self, vals):
        if any(k in vals for k in ('product_id', 'approved_qty', 'estimated_price')):
            self._check_project_started_lock()
        return super().write(vals)

    def unlink(self):
        self._check_project_started_lock()
        return super().unlink()
