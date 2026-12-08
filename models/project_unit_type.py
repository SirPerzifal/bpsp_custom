from odoo import fields, models


class ProjectUnitType(models.Model):
    _name = 'project.unit.type'
    _description = 'Housing Unit Type'
    _order = 'name'

    name = fields.Char(string='Unit Type Name', required=True, translate=True)
    code = fields.Char(string='Code', help='Short reference code e.g. T36, T45')
    surface_building = fields.Float(string='Building Area (m²)')
    surface_ground = fields.Float(string='Land Area (m²)')
    description = fields.Text(string='Description')
    company_id = fields.Many2one('res.company', string='Company', default=lambda self: self.env.company)
    active = fields.Boolean(default=True)
