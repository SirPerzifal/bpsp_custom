from odoo import fields, models


class SpkSignWizard(models.TransientModel):
    _name = 'spk.sign.wizard'
    _description = 'Sign & Approve SPK Wizard'

    spk_id = fields.Many2one('construction.spk', string='SPK', required=True, readonly=True)
    approval_step = fields.Selection(
        [
            ('pm', '1. Project Manager'),
            ('gm', '2. General Manager'),
            ('director', '3. Director'),
            ('finance', '4. Finance Manager'),
        ],
        string='Approval Step',
        required=True,
        readonly=True,
    )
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
        self.spk_id._apply_internal_signature(self.approval_step, self.signature)
        return {'type': 'ir.actions.act_window_close'}
