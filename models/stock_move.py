from odoo import fields, models


class StockMove(models.Model):
    _inherit = 'stock.move'

    spk_material_id = fields.Many2one('construction.spk.material', string='Material SPK', index=True, copy=False)

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        materials = (moves.sudo().spk_material_id | self.env['construction.spk.material'].sudo().search([
            ('move_id', 'in', moves.ids),
        ])).sudo()
        materials._sync_from_move()
        return moves
