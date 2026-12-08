from odoo import fields, models


class ConstructionSPKLabor(models.Model):
    _name = 'construction.spk.labor'
    _description = 'SPK Subcon Labor'
    _order = 'date, id'

    spk_id = fields.Many2one('construction.spk', required=True, ondelete='cascade')
    date = fields.Date(string='Date', default=fields.Date.context_today, required=True)
    partner_id = fields.Many2one('res.partner', string='Subcontractor')
    worker_name = fields.Char(string='Worker Name')
    hours = fields.Float(string='Hours')
    amount = fields.Monetary(string='Wage Amount')
    currency_id = fields.Many2one(related='spk_id.currency_id')
    company_id = fields.Many2one(related='spk_id.company_id', store=True)
