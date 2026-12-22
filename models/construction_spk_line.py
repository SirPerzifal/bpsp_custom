from odoo import api, fields, models


class ConstructionSPKLine(models.Model):
    _name = 'construction.spk.line'
    _description = 'SPK Scope of Work Line'
    _order = 'sequence, id'

    spk_id = fields.Many2one('construction.spk', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    discipline_id = fields.Many2one(
        'construction.discipline',
        string='Work Discipline',
        compute='_compute_discipline_id',
        store=True,
        readonly=False,
    )
    product_id = fields.Many2one(
        'product.product',
        string='Product',
        compute='_compute_product_id',
        store=True,
        readonly=False,
    )
    name = fields.Text(string='Work Description', required=True)
    is_subitem = fields.Boolean(string='Sub-item', default=False)
    unit_qty = fields.Float(
        string='Jumlah Unit',
        digits=(16, 2),
        compute='_compute_unit_qty',
        store=True,
        readonly=False,
    )
    uom_id = fields.Many2one('uom.uom', string='UoM')
    qty = fields.Float(string='Volume / Qty', digits='Product Unit')
    price_upah = fields.Monetary(string='Labor Price')
    price_bahan = fields.Monetary(string='Material Price')
    price_alat = fields.Monetary(string='Equipment Price')
    unit_price = fields.Monetary(
        string='Unit Price',
        compute='_compute_unit_price',
        store=True,
        readonly=False,
    )
    subtotal_upah = fields.Monetary(string='Total Labor', compute='_compute_subtotal', store=True)
    subtotal_bahan = fields.Monetary(string='Total Material', compute='_compute_subtotal', store=True)
    subtotal_alat = fields.Monetary(string='Total Equipment', compute='_compute_subtotal', store=True)
    subtotal = fields.Monetary(string='Subtotal', compute='_compute_subtotal', store=True)
    notes = fields.Text(string='Notes')
    currency_id = fields.Many2one(related='spk_id.currency_id')
    company_id = fields.Many2one(related='spk_id.company_id', store=True)

    @api.depends('spk_id.total_units_count')
    def _compute_unit_qty(self):
        for line in self:
            if line.spk_id and line.spk_id.total_units_count > 0:
                line.unit_qty = float(line.spk_id.total_units_count)
            elif not line.unit_qty:
                line.unit_qty = 0.0

    @api.depends('spk_id.discipline_line_ids.discipline_id')
    def _compute_discipline_id(self):
        for line in self:
            if not line.discipline_id and line.spk_id and len(line.spk_id.discipline_line_ids) == 1:
                line.discipline_id = line.spk_id.discipline_line_ids[0].discipline_id

    @api.depends('discipline_id', 'spk_id.discipline_line_ids.discipline_id', 'spk_id.project_id.rab_line_ids.product_id')
    def _compute_product_id(self):
        Product = self.env['product.product']
        for line in self:
            rab_lines = line.spk_id.project_id.rab_line_ids if line.spk_id and line.spk_id.project_id else False
            rab_prod_ids = rab_lines.mapped('product_id').ids if rab_lines else []
            target_discipline = line.discipline_id
            if not target_discipline and line.spk_id and len(line.spk_id.discipline_line_ids) == 1:
                target_discipline = line.spk_id.discipline_line_ids[0].discipline_id
            if not target_discipline:
                if rab_prod_ids and line.product_id and line.product_id.id not in rab_prod_ids:
                    line.product_id = False
                continue
            if line.product_id and (
                target_discipline in line.product_id.discipline_ids
                or line.product_id.discipline_id == target_discipline
            ):
                if not rab_prod_ids or line.product_id.id in rab_prod_ids:
                    continue
            domain_base = ['|', ('discipline_ids', 'in', [target_discipline.id]), ('discipline_id', '=', target_discipline.id)]
            if rab_prod_ids:
                domain_base.append(('id', 'in', rab_prod_ids))
            product = Product.search(domain_base + [('type', '=', 'service')], limit=1) or Product.search(domain_base, limit=1)
            if product:
                line.product_id = product
                if not line.uom_id:
                    line.uom_id = product.uom_id
                if not line.name:
                    line.name = product.name
            elif rab_prod_ids:
                line.product_id = False

    @api.onchange('product_id')
    def _onchange_product_id(self):
        for line in self:
            if line.product_id:
                if not line.discipline_id and line.product_id.discipline_id:
                    line.discipline_id = line.product_id.discipline_id
                if not line.uom_id:
                    line.uom_id = line.product_id.uom_id
                if not line.name:
                    line.name = line.product_id.name

    @api.depends('price_upah', 'price_bahan', 'price_alat')
    def _compute_unit_price(self):
        for line in self:
            breakdown = line.price_upah + line.price_bahan + line.price_alat
            if breakdown:
                line.unit_price = breakdown

    @api.depends('unit_qty', 'qty', 'unit_price', 'price_upah', 'price_bahan', 'price_alat')
    def _compute_subtotal(self):
        for line in self:
            unit_mult = line.unit_qty if line.unit_qty > 0 else 1.0
            vol_qty = line.qty if line.qty else (1.0 if (line.unit_price or line.price_upah or line.price_bahan or line.price_alat) else 0.0)
            effective_qty = unit_mult * vol_qty
            line.subtotal_upah = effective_qty * line.price_upah
            line.subtotal_bahan = effective_qty * line.price_bahan
            line.subtotal_alat = effective_qty * line.price_alat
            line.subtotal = effective_qty * line.unit_price
