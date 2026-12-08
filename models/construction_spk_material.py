from odoo import api, fields, models


class ConstructionSPKMaterial(models.Model):
    _name = 'construction.spk.material'
    _description = 'SPK Material Requirements'
    _order = 'id'

    spk_id = fields.Many2one('construction.spk', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Material', required=True)
    uom_id = fields.Many2one('uom.uom', string='UoM')
    allowed_uom_ids = fields.Many2many('uom.uom', compute='_compute_allowed_uom_ids')
    uom_conversion_display = fields.Char(
        string='UoM Equivalent',
        compute='_compute_uom_conversion_display',
        help='Display equivalent quantity in base or secondary packaging UoM.',
    )
    planned_qty = fields.Float(string='Planned Qty', digits='Product Unit')
    actual_qty = fields.Float(
        string='Consumed Qty',
        digits='Product Unit',
        help='Quantity actually consumed on site. Can be adjusted freely.',
    )
    delivered_qty = fields.Float(
        string='Delivered Qty',
        digits='Product Unit',
        compute='_compute_qty_balance',
        store=True,
        help='Total quantity delivered from warehouse to site.',
    )
    returned_qty = fields.Float(
        string='Returned Qty',
        digits='Product Unit',
        compute='_compute_qty_balance',
        store=True,
        help='Quantity returned back to central warehouse.',
    )
    net_delivered_qty = fields.Float(
        string='Net Delivered',
        digits='Product Unit',
        compute='_compute_qty_balance',
        store=True,
    )
    sent_qty = fields.Float(
        string='Net Delivered',
        digits='Product Unit',
        compute='_compute_qty_balance',
        store=True,
    )
    leftover_qty = fields.Float(
        string='Leftover on Site',
        digits='Product Unit',
        compute='_compute_qty_balance',
        store=True,
        help='Surplus material delivered to site exceeding actual site consumption.',
    )
    tolerance_percent = fields.Float(
        string='Tolerance (%)',
        related='spk_id.material_tolerance_percent',
        readonly=True,
    )
    tolerance_qty = fields.Float(
        string='Tolerance Limit',
        digits='Product Unit',
        compute='_compute_tolerance_bounds',
        help='Permitted deviation / variance quantity according to tolerance policy.',
    )
    max_allowed_qty = fields.Float(
        string='Max Permitted Issue',
        digits='Product Unit',
        compute='_compute_tolerance_bounds',
        help='Maximum permissible quantity (Planned + Tolerance). Demands exceeding this require an SPK Addendum.',
    )
    is_leftover_tolerated = fields.Boolean(
        string='Within Tolerance',
        compute='_compute_tolerance_bounds',
        help='True if leftover quantity is within the acceptable field tolerance ("sisa wajar").',
    )
    leftover_disposition = fields.Selection(
        [
            ('none', 'No Leftover'),
            ('tolerated', 'Tolerated Leftover (Within Tolerance)'),
            ('pending', 'Pending Action'),
            ('returned', 'Returned to Warehouse'),
            ('kept_on_site', 'Kept on Site (Buffer)'),
            ('reallocated', 'Reallocated to Another Unit'),
        ],
        string='Leftover Disposition',
        default='none',
    )
    disposition_notes = fields.Char(
        string='Disposition Notes',
        help='Reference of return picking, site buffer, or target unit.',
    )
    qty_balance = fields.Float(
        string='Balance Qty',
        digits='Product Unit',
        compute='_compute_qty_balance',
        store=True,
        help='Planned minus consumed. Positive = surplus. Negative = deficit, needs additional transfer.',
    )
    qty_to_transfer = fields.Float(digits='Product Unit', compute='_compute_qty_balance', store=True)
    unit_cost = fields.Monetary(string='Unit Cost')
    total_cost = fields.Monetary(string='Total Cost', compute='_compute_total', store=True)
    move_id = fields.Many2one('stock.move', string='Stock Move', copy=False)
    move_ids = fields.One2many('stock.move', 'spk_material_id', string='All Moves', copy=False)
    picking_id = fields.Many2one(related='move_id.picking_id', string='Transfer')
    currency_id = fields.Many2one(related='spk_id.currency_id')
    company_id = fields.Many2one(related='spk_id.company_id', store=True)

    @api.depends('product_id', 'product_id.uom_id', 'product_id.uom_ids')
    def _compute_allowed_uom_ids(self):
        for line in self:
            if not line.product_id:
                line.allowed_uom_ids = False
                continue
            base = line.product_id.uom_id
            related = self.env['uom.uom'].search([
                '|', ('id', '=', base.id),
                '|', ('relative_uom_id', '=', base.id),
                '|', ('id', 'in', line.product_id.uom_ids.ids),
                ('relative_uom_id', '!=', False),
            ]).filtered(
                lambda u: u == base or u.relative_uom_id == base or base.relative_uom_id == u or (
                    u.relative_uom_id and base.relative_uom_id and u.relative_uom_id == base.relative_uom_id
                )
            )
            line.allowed_uom_ids = base | line.product_id.uom_ids | related

    @api.depends('planned_qty', 'uom_id', 'product_id', 'product_id.uom_id')
    def _compute_uom_conversion_display(self):
        for line in self:
            display = ''
            uom = line.uom_id or line.product_id.uom_id
            base = line.product_id.uom_id
            qty = line.planned_qty or 0.0
            if uom and base and uom != base:
                try:
                    equiv = uom._compute_quantity(qty, base)
                    display = f"({equiv:g} {base.name})"
                except Exception:
                    display = ''
            elif uom and base and uom == base:
                secondary = line.product_id.uom_ids or self.env['uom.uom'].search([('relative_uom_id', '=', base.id)], limit=1)
                if secondary and secondary[0].relative_factor > 1.0:
                    sec_uom = secondary[0]
                    try:
                        equiv = base._compute_quantity(qty, sec_uom)
                        display = f"({equiv:g} {sec_uom.name})"
                    except Exception:
                        display = ''
            line.uom_conversion_display = display

    @api.depends('actual_qty', 'planned_qty', 'unit_cost')
    def _compute_total(self):
        for line in self:
            qty = line.actual_qty or line.planned_qty
            line.total_cost = qty * line.unit_cost

    @api.depends('planned_qty', 'tolerance_percent', 'leftover_qty')
    def _compute_tolerance_bounds(self):
        for line in self:
            tol_pct = line.tolerance_percent or 0.0
            tol_qty = (line.planned_qty or 0.0) * (tol_pct / 100.0)
            line.tolerance_qty = tol_qty
            line.max_allowed_qty = (line.planned_qty or 0.0) + tol_qty
            line.is_leftover_tolerated = bool(tol_pct > 0 and 0.0 < line.leftover_qty <= tol_qty)

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.uom_id = self.product_id.uom_id
            self.unit_cost = self.product_id.standard_price

    def _linked_moves(self):
        self.ensure_one()
        return (self.move_ids | self.move_id).filtered(lambda move: move.state != 'cancel')

    @api.depends(
        'planned_qty',
        'actual_qty',
        'uom_id',
        'product_id',
        'product_id.uom_id',
        'move_id',
        'move_id.state',
        'move_id.quantity',
        'move_id.product_uom_qty',
        'move_id.product_uom',
        'move_id.picking_id.picking_category',
        'move_ids',
        'move_ids.state',
        'move_ids.quantity',
        'move_ids.product_uom_qty',
        'move_ids.product_uom',
        'move_ids.picking_id.picking_category',
    )
    def _compute_qty_balance(self):
        for line in self:
            moves = (line.move_ids | line.move_id).filtered(lambda move: move.state != 'cancel')
            done_moves = moves.filtered(lambda move: move.state == 'done')

            return_moves = done_moves.filtered(
                lambda m: m.picking_id.picking_category == 'return' or (
                    line.spk_id.site_location_id and m.location_id == line.spk_id.site_location_id
                )
            )
            issue_moves = done_moves - return_moves
            target_uom = line.uom_id or line.product_id.uom_id

            def _get_move_qty_in_target(m, use_done_qty=True):
                qty = m.quantity if use_done_qty else m.product_uom_qty
                if target_uom and m.product_uom and m.product_uom != target_uom:
                    try:
                        return m.product_uom._compute_quantity(qty, target_uom)
                    except Exception:
                        return qty
                return qty

            delivered = sum(_get_move_qty_in_target(m, True) for m in issue_moves)
            returned = sum(_get_move_qty_in_target(m, True) for m in return_moves)
            net_delivered = max(0.0, delivered - returned)

            covered = 0.0
            for move in moves.filtered(lambda m: m not in return_moves):
                covered += _get_move_qty_in_target(move, use_done_qty=(move.state == 'done'))

            target = max(line.planned_qty, line.actual_qty)
            line.delivered_qty = delivered
            line.returned_qty = returned
            line.net_delivered_qty = net_delivered
            line.sent_qty = net_delivered
            line.qty_balance = line.planned_qty - line.actual_qty
            line.qty_to_transfer = max(0.0, target - covered)

            leftover = max(0.0, net_delivered - line.actual_qty)
            line.leftover_qty = leftover
            tol_pct = line.spk_id.material_tolerance_percent or 0.0
            tol_qty = (line.planned_qty or 0.0) * (tol_pct / 100.0)

            if leftover > 0:
                if tol_pct > 0 and leftover <= tol_qty:
                    if line.leftover_disposition in (False, 'none', 'pending'):
                        line.leftover_disposition = 'tolerated'
                else:
                    if line.leftover_disposition in (False, 'none', 'tolerated'):
                        line.leftover_disposition = 'pending'
            else:
                if line.leftover_disposition in ('pending', 'tolerated'):
                    line.leftover_disposition = 'none'

    def _sync_from_move(self):
        for line in self:
            done_issues = line._linked_moves().filtered(
                lambda m: m.state == 'done' and (
                    m.picking_id.picking_category != 'return' and (
                        not line.spk_id.site_location_id or m.location_dest_id == line.spk_id.site_location_id
                    )
                )
            )
            target_uom = line.uom_id or line.product_id.uom_id
            delivered = 0.0
            for m in done_issues:
                qty = m.quantity
                if target_uom and m.product_uom and m.product_uom != target_uom:
                    try:
                        qty = m.product_uom._compute_quantity(qty, target_uom)
                    except Exception:
                        pass
                delivered += qty

            if delivered and not line.actual_qty:
                line.actual_qty = delivered

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._link_existing_spk_moves()
        return records

    def _link_existing_spk_moves(self):
        """Link any unlinked moves on this SPK's pickings for the same product."""
        for line in self:
            if not line.spk_id or not line.product_id:
                continue
            unlinked = line.spk_id.picking_ids.mapped('move_ids').filtered(
                lambda m: m.product_id == line.product_id
                and not m.spk_material_id
                and m.state != 'cancel'
            )
            if unlinked:
                unlinked.write({'spk_material_id': line.id})
                if not line.move_id:
                    line.move_id = unlinked[0].id
                line._sync_from_move()

    def write(self, vals):
        res = super().write(vals)
        if any(f in vals for f in ('planned_qty', 'uom_id')):
            self._sync_open_issue_pickings()
        return res

    def _sync_open_issue_pickings(self):
        """Sync planned_qty changes to any open (unvalidated) outbound issue pickings on the SPK."""
        for line in self:
            if not line.spk_id or not line.product_id:
                continue
            open_pickings = line.spk_id.picking_ids.filtered(
                lambda p: p.picking_category == 'issue' and p.state not in ('done', 'cancel')
            )
            for picking in open_pickings:
                moves = picking.move_ids.filtered(lambda m: m.product_id == line.product_id and m.state not in ('done', 'cancel'))
                for move in moves:
                    new_qty = max(0.0, line.planned_qty or 0.0)
                    move_vals = {'product_uom_qty': new_qty}
                    if line.uom_id:
                        move_vals['product_uom'] = line.uom_id.id
                    move.write(move_vals)
                if moves and picking.state in ('confirmed', 'waiting', 'assigned'):
                    picking.action_assign()
