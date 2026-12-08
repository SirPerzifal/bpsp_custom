from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        info = super().session_info()
        company = self.env.company
        info['bpsp_hide_qty_trailing_zeros'] = bool(
            company.bpsp_hide_qty_trailing_zeros
        ) if 'bpsp_hide_qty_trailing_zeros' in company._fields else True
        return info
