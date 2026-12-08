from odoo import api, fields, models
from odoo.exceptions import UserError


class SPKFromBOMWizard(models.TransientModel):
    _name = 'spk.bom.wizard'
    _description = 'Load SPK Materials from BoM'

    spk_id = fields.Many2one('construction.spk', required=True)
    bom_id = fields.Many2one('mrp.bom', string='Bill of Materials', required=True)
    quantity = fields.Float(string='Unit Quantity', default=1.0, required=True)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        spk_id = res.get('spk_id') or self.env.context.get('default_spk_id') or self.env.context.get('active_id')
        if spk_id:
            spk = self.env['construction.spk'].browse(spk_id)
            if spk and spk.total_units_count > 0:
                res['quantity'] = float(spk.total_units_count)
        return res

    def action_load_materials(self):
        self.ensure_one()
        if self.quantity <= 0:
            raise UserError(self.env._('Unit quantity must be greater than 0.'))
        material_model = self.env['construction.spk.material']
        for line in self.bom_id.bom_line_ids:
            planned_qty = line.product_qty * self.quantity
            existing = self.spk_id.material_ids.filtered(lambda material: material.product_id == line.product_id)[:1]
            if existing:
                existing.planned_qty += planned_qty
                continue
            material_model.create({
                'spk_id': self.spk_id.id,
                'product_id': line.product_id.id,
                'uom_id': line.product_uom_id.id,
                'planned_qty': planned_qty,
                'unit_cost': line.product_id.standard_price,
            })
        return {'type': 'ir.actions.act_window_close'}
