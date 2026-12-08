from odoo import fields, models


class StockLocation(models.Model):
    _inherit = 'stock.location'

    is_site_location = fields.Boolean(
        string='Is Construction Site Location',
        default=False,
        index=True,
        help='Check if this location is a construction site (e.g. project unit, block, or job site). Inter-site moves and unlinked outbound issues to site locations require approval.',
    )
