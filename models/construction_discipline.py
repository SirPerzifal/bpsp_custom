from odoo import fields, models


class ConstructionDiscipline(models.Model):
    _name = 'construction.discipline'
    _description = 'SPK Work Discipline'
    _order = 'sequence, code'

    name = fields.Char(string='Work Discipline', required=True, translate=True)
    code = fields.Char(string='Code', required=True)
    sequence = fields.Integer(default=10)
    category_id = fields.Many2one('product.category', string='Material Category')
    active = fields.Boolean(default=True)

    _code_uniq = models.Constraint(
        'unique(code)',
        'Discipline code must be unique.',
    )
