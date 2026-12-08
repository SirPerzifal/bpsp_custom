from datetime import timedelta
from odoo import api, fields, models


class ConstructionSPKAddendum(models.Model):
    _name = 'construction.spk.addendum'
    _description = 'SPK Addendum'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'sequence, id desc'

    name = fields.Char(string='Addendum No', required=True, copy=False)
    sequence = fields.Integer(string='Sequence', default=1)
    addendum_scope = fields.Selection(
        [('spk', 'SPK Addendum'), ('project', 'Project RAB Addendum')],
        string='Addendum Scope',
        default='spk',
        required=True,
    )
    spk_id = fields.Many2one('construction.spk', string='SPK', required=False, ondelete='cascade', index=True)
    project_id = fields.Many2one(
        'project.project',
        compute='_compute_project_id',
        store=True,
        readonly=False,
        index=True,
        string='Project',
    )
    partner_id = fields.Many2one('res.partner', related='spk_id.partner_id', store=True, string='Subcontractor')
    block = fields.Char(related='spk_id.block', store=True, string='Block')
    unit = fields.Char(related='spk_id.unit', store=True, string='Unit')
    discipline_id = fields.Many2one('construction.discipline', related='spk_id.discipline_id', store=True, string='Work Discipline')
    date = fields.Date(string='Addendum Date', default=fields.Date.context_today, required=True, tracking=True)
    subject = fields.Char(string='Subject / Scope Changes', required=True, tracking=True)
    description = fields.Text(string='Terms & Clauses / Justification', required=True)
    amount_change = fields.Monetary(string='Amount Variation', default=0.0, tracking=True)
    days_change = fields.Integer(string='Timeline Extension (Days)', default=0, tracking=True)
    previous_amount = fields.Monetary(string='Previous SPK Value')
    new_amount = fields.Monetary(string='New SPK Value')
    new_date_end = fields.Date(string='New Planned End')
    attachment_ids = fields.Many2many(
        'ir.attachment',
        'spk_addendum_ir_attachments_rel',
        'addendum_id',
        'attachment_id',
        string='Attachments',
    )
    user_id = fields.Many2one('res.users', string='Created By', default=lambda self: self.env.user)
    currency_id = fields.Many2one('res.currency', compute='_compute_currency_company')
    company_id = fields.Many2one('res.company', compute='_compute_currency_company', store=True)

    @api.depends('spk_id.project_id')
    def _compute_project_id(self):
        for rec in self:
            if rec.spk_id and rec.spk_id.project_id:
                rec.project_id = rec.spk_id.project_id

    @api.depends('spk_id.currency_id', 'spk_id.company_id', 'project_id.currency_id', 'project_id.company_id')
    def _compute_currency_company(self):
        for rec in self:
            rec.currency_id = rec.spk_id.currency_id or rec.project_id.currency_id or self.env.company.currency_id
            rec.company_id = rec.spk_id.company_id or rec.project_id.company_id or self.env.company

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get('name'):
                if vals.get('spk_id'):
                    count = self.search_count([('spk_id', '=', vals['spk_id'])])
                    vals['name'] = f"Addendum #{count + 1:02d}"
                    vals['sequence'] = count + 1
                elif vals.get('project_id'):
                    count = self.search_count([('project_id', '=', vals['project_id']), ('spk_id', '=', False)])
                    vals['name'] = f"RAB Addendum #{count + 1:02d}"
                    vals['sequence'] = count + 1
        records = super().create(vals_list)
        for rec in records:
            if rec.spk_id:
                rec.previous_amount = rec.spk_id.grand_total - rec.amount_change
                rec.new_amount = rec.spk_id.grand_total
                if rec.spk_id.date_end:
                    if rec.days_change:
                        rec.new_date_end = rec.spk_id.date_end + timedelta(days=rec.days_change)
                        rec.spk_id.with_context(bypass_addendum_lock=True).date_end = rec.new_date_end
                    else:
                        rec.new_date_end = rec.spk_id.date_end
        return records

    def action_print_addendum(self):
        self.ensure_one()
        return self.env.ref('bpsp_custom.action_report_spk_addendum').with_context(
            discard_logo_check=True
        ).report_action(self, config=False)
