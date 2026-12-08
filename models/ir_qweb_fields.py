import re

from odoo import api, models


class IrQwebFieldFloat(models.AbstractModel):
    _inherit = 'ir.qweb.field.float'

    @api.model
    def value_to_html(self, value, options):
        formatted = super().value_to_html(value, options)
        company = self.env.company
        if not company.bpsp_hide_qty_trailing_zeros:
            return formatted
        if not isinstance(formatted, str) or not formatted:
            return formatted
        # Keep monetary-style values alone; this converter is only for float fields.
        # Strip trailing zeros after the decimal separator (locale-aware grouping kept).
        if re.search(r'[.,]\d*[1-9]\d*$|[.,]0+$', formatted):
            formatted = re.sub(r'([.,]\d*?[1-9])0+$', r'\1', formatted)
            formatted = re.sub(r'[.,]0+$', '', formatted)
        return formatted
