from odoo import fields, models


class PoSignWizard(models.TransientModel):
    _name = 'po.sign.wizard'
    _description = 'Sign & Approve Purchase Order Wizard'

    order_id = fields.Many2one('purchase.order', string='Purchase Order', required=True, readonly=True)
    signer_name = fields.Char(
        string='Signer',
        default=lambda self: self.env.user.name,
        readonly=True,
    )
    signature = fields.Binary(
        string='Signature',
        required=True,
    )

    def action_sign_and_approve(self):
        self.ensure_one()
        self.order_id._apply_po_signature(self.signature)
        return {'type': 'ir.actions.act_window_close'}
