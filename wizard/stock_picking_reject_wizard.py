from odoo import fields, models
from odoo.exceptions import UserError


class StockPickingRejectWizard(models.TransientModel):
    _name = 'stock.picking.reject.wizard'
    _description = 'Reject Stock Transfer'

    picking_id = fields.Many2one('stock.picking', string='Transfer', required=True)
    reason = fields.Text(string='Rejection Reason', required=True)

    def action_reject(self):
        self.ensure_one()
        if not self.reason:
            raise UserError(self.env._('Please provide a reason for rejecting the transfer.'))
        self.picking_id.action_bpsp_reject_transfer(reason=self.reason)
        return {'type': 'ir.actions.act_window_close'}
