from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    bpsp_po_name_pattern = fields.Char(
        related='company_id.bpsp_po_name_pattern',
        readonly=False,
    )
    bpsp_spk_name_pattern = fields.Char(
        related='company_id.bpsp_spk_name_pattern',
        readonly=False,
    )
    bpsp_spk_general_name_pattern = fields.Char(
        related='company_id.bpsp_spk_general_name_pattern',
        readonly=False,
    )
    bpsp_material_tolerance_percent = fields.Float(
        related='company_id.bpsp_material_tolerance_percent',
        readonly=False,
    )
    bpsp_hide_qty_trailing_zeros = fields.Boolean(
        related='company_id.bpsp_hide_qty_trailing_zeros',
        readonly=False,
    )
    bpsp_require_rfq_for_po = fields.Boolean(
        related='company_id.bpsp_require_rfq_for_po',
        readonly=False,
    )
    bpsp_stock_require_outbound_approval = fields.Boolean(
        related='company_id.bpsp_stock_require_outbound_approval',
        readonly=False,
    )
    bpsp_stock_require_intersite_approval = fields.Boolean(
        related='company_id.bpsp_stock_require_intersite_approval',
        readonly=False,
    )
    bpsp_stock_require_transfer_photo = fields.Boolean(
        related='company_id.bpsp_stock_require_transfer_photo',
        readonly=False,
    )
    bpsp_stock_require_receipt_document = fields.Boolean(
        related='company_id.bpsp_stock_require_receipt_document',
        readonly=False,
    )
    bpsp_require_spk_4_signatures = fields.Boolean(
        related='company_id.bpsp_require_spk_4_signatures',
        readonly=False,
    )
