from odoo import api, fields, models
from odoo.exceptions import UserError


class SPKAddendumWizard(models.TransientModel):
    _name = 'spk.addendum.wizard'
    _description = 'Create SPK Addendum'

    spk_id = fields.Many2one('construction.spk', string='SPK', required=True)
    date = fields.Date(string='Addendum Date', default=fields.Date.context_today, required=True)
    subject = fields.Char(string='Subject / Scope Changes', required=True)
    description = fields.Text(string='Terms & Clauses / Justification', required=True)
    amount_change = fields.Monetary(string='Extra Amount Variation (+/-)', default=0.0)
    days_change = fields.Integer(string='Timeline Extension (Days)', default=0)
    currency_id = fields.Many2one(related='spk_id.currency_id')
    attachment_ids = fields.Many2many('ir.attachment', string='Attachments')

    change_scope = fields.Boolean(string='Update / Add Scope of Work', default=False)
    scope_line_ids = fields.One2many('spk.addendum.scope.line', 'wizard_id', string='Scope of Work Changes')

    change_material = fields.Boolean(string='Update / Add Material Requirements', default=False)
    material_line_ids = fields.One2many('spk.addendum.material.line', 'wizard_id', string='Material Changes')

    def action_create_addendum(self):
        self.ensure_one()
        if not self.subject:
            raise UserError(self.env._('Subject is required.'))
        if not self.description:
            raise UserError(self.env._('Description / Clauses are required.'))

        spk = self.spk_id.with_context(bypass_addendum_lock=True)
        prev_grand_total = spk.grand_total
        details = []

        if self.change_scope:
            if not self.scope_line_ids:
                raise UserError(self.env._('Please add at least one Scope of Work change line.'))
            SPKLine = self.env['construction.spk.line']
            for sc in self.scope_line_ids:
                existing = spk.line_ids.filtered(lambda l: l.product_id == sc.product_id)[:1]
                if existing:
                    existing.write({
                        'discipline_id': sc.discipline_id.id or existing.discipline_id.id,
                        'name': sc.name or existing.name,
                        'qty': sc.qty,
                        'unit_price': sc.unit_price,
                    })
                    details.append(f"Updated Scope {sc.product_id.display_name}: {existing.subtotal:,.2f}")
                else:
                    created = SPKLine.create({
                        'spk_id': spk.id,
                        'discipline_id': sc.discipline_id.id,
                        'product_id': sc.product_id.id,
                        'name': sc.name or sc.product_id.name,
                        'qty': sc.qty,
                        'unit_price': sc.unit_price,
                    })
                    details.append(f"Added Scope {sc.product_id.display_name}: {created.subtotal:,.2f}")

        if self.change_material:
            if not self.material_line_ids:
                raise UserError(self.env._('Please add at least one Material change line.'))
            SPKMat = self.env['construction.spk.material']
            for ml in self.material_line_ids:
                existing = spk.material_ids.filtered(lambda m: m.product_id == ml.product_id)[:1]
                if existing:
                    existing.write({
                        'planned_qty': ml.planned_qty,
                        'uom_id': ml.uom_id.id or existing.uom_id.id,
                    })
                    details.append(f"Updated Material {ml.product_id.display_name}: {ml.planned_qty:g}")
                else:
                    SPKMat.create({
                        'spk_id': spk.id,
                        'product_id': ml.product_id.id,
                        'uom_id': ml.uom_id.id or ml.product_id.uom_id.id,
                        'planned_qty': ml.planned_qty,
                    })
                    details.append(f"Added Material {ml.product_id.display_name}: {ml.planned_qty:g}")

        if self.change_scope or self.change_material:
            spk._check_spk_rab_limit(allow_redirect=False)

        count = self.env['construction.spk.addendum'].search_count([('spk_id', '=', spk.id)])
        next_seq = count + 1
        name = f"Addendum #{next_seq:02d}"

        full_desc = self.description
        if details:
            full_desc = full_desc + "\n\nChanges:\n- " + "\n- ".join(details)

        addendum = self.env['construction.spk.addendum'].create({
            'name': name,
            'sequence': next_seq,
            'addendum_scope': 'spk',
            'spk_id': spk.id,
            'date': self.date,
            'subject': self.subject,
            'description': full_desc,
            'amount_change': self.amount_change,
            'days_change': self.days_change,
            'attachment_ids': [(6, 0, self.attachment_ids.ids)],
        })
        if self.change_scope:
            addendum.write({
                'previous_amount': prev_grand_total,
                'new_amount': spk.grand_total,
            })

        lines = [f"{name} created: {self.subject}"]
        if self.days_change:
            lines.append(f"Timeline extended by {self.days_change} days (New Planned End: {addendum.new_date_end}).")
        if self.amount_change:
            sym = self.currency_id.symbol or ''
            lines.append(f"Amount variation: {sym} {self.amount_change:,.2f}")
        lines.extend(details)

        spk.message_post(body="\n".join(lines))

        return {
            'type': 'ir.actions.act_window',
            'name': name,
            'res_model': 'construction.spk.addendum',
            'view_mode': 'form',
            'res_id': addendum.id,
            'target': 'current',
        }


class SPKAddendumScopeLine(models.TransientModel):
    _name = 'spk.addendum.scope.line'
    _description = 'SPK Addendum Scope Change Line'

    wizard_id = fields.Many2one('spk.addendum.wizard', required=True, ondelete='cascade')
    discipline_id = fields.Many2one('construction.discipline', string='Work Discipline')
    product_id = fields.Many2one('product.product', string='Product', required=True)
    name = fields.Char(string='Work Description')
    qty = fields.Float(string='Qty', default=0.0, digits='Product Unit')
    unit_price = fields.Float(string='New Price')

    @api.onchange('discipline_id')
    def _onchange_discipline_id(self):
        if self.discipline_id:
            prod = self.env['product.product'].search([
                ('discipline_id', '=', self.discipline_id.id),
                ('type', '=', 'service'),
            ], limit=1) or self.env['product.product'].search([
                ('discipline_id', '=', self.discipline_id.id),
            ], limit=1)
            if prod:
                self.product_id = prod

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            if not self.name:
                self.name = self.product_id.name
            if not self.discipline_id and self.product_id.discipline_id:
                self.discipline_id = self.product_id.discipline_id
            if self.wizard_id.spk_id:
                existing = self.wizard_id.spk_id.line_ids.filtered(lambda l: l.product_id == self.product_id)[:1]
                if existing:
                    self.qty = existing.qty
                    self.unit_price = existing.unit_price
                    self.name = existing.name


class SPKAddendumMaterialLine(models.TransientModel):
    _name = 'spk.addendum.material.line'
    _description = 'SPK Addendum Material Change Line'

    wizard_id = fields.Many2one('spk.addendum.wizard', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Material', required=True)
    uom_id = fields.Many2one('uom.uom', string='UoM')
    planned_qty = fields.Float(string='New Planned Qty', digits='Product Unit')

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id:
            self.uom_id = self.product_id.uom_id
            if self.wizard_id.spk_id:
                existing = self.wizard_id.spk_id.material_ids.filtered(lambda m: m.product_id == self.product_id)[:1]
                if existing:
                    self.planned_qty = existing.planned_qty
                    self.uom_id = existing.uom_id
