from markupsafe import Markup
from odoo import api, fields, models
from odoo.exceptions import UserError


class SPKMaterialReturnWizard(models.TransientModel):
    _name = 'spk.material.return.wizard'
    _description = 'Handle SPK Leftover Materials and Returns'

    spk_id = fields.Many2one('construction.spk', string='SPK (Work Order)', required=True, readonly=True)
    project_id = fields.Many2one(related='spk_id.project_id', readonly=True)
    site_location_id = fields.Many2one(related='spk_id.site_location_id', readonly=True)
    line_ids = fields.One2many(
        'spk.material.return.wizard.line',
        'wizard_id',
        string='Leftover Material Lines',
    )

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        spk_id = self.env.context.get('default_spk_id')
        if spk_id:
            spk = self.env['construction.spk'].browse(spk_id)
            lines_data = []
            for mat in spk.material_ids.filtered(lambda m: m.leftover_qty > 0):
                action_type = 'tolerated' if mat.is_leftover_tolerated else 'return'
                lines_data.append((0, 0, {
                    'material_id': mat.id,
                    'product_id': mat.product_id.id,
                    'uom_id': mat.uom_id.id,
                    'delivered_qty': mat.delivered_qty,
                    'actual_qty': mat.actual_qty,
                    'leftover_qty': mat.leftover_qty,
                    'tolerance_qty': mat.tolerance_qty,
                    'is_tolerated': mat.is_leftover_tolerated,
                    'qty_to_process': mat.leftover_qty,
                    'action_type': action_type,
                }))
            if not lines_data:
                raise UserError(self.env._('No leftover material to process on this SPK.'))
            res['line_ids'] = lines_data
        return res

    def action_process(self):
        self.ensure_one()
        if not self.line_ids:
            raise UserError(self.env._('No material lines to process.'))

        spk = self.spk_id
        warehouse = self.env.ref('stock.warehouse0', raise_if_not_found=False)
        if not warehouse:
            raise UserError(self.env._('Main warehouse not found.'))
        site = spk.site_location_id
        if not site:
            site = self.env['stock.location'].search([
                ('name', 'ilike', spk.project_id.name or ''),
                ('usage', '=', 'internal'),
            ], limit=1)
        if not site:
            site = self.env.ref('bpsp_custom.stock_location_site', raise_if_not_found=False)

        return_lines = self.line_ids.filtered(lambda l: l.action_type == 'return' and l.qty_to_process > 0)
        return_picking = False
        if return_lines:
            if not site:
                raise UserError(self.env._('Site location must be set to create a material return to warehouse.'))
            return_picking = self.env['stock.picking'].create({
                'picking_type_id': warehouse.int_type_id.id,
                'location_id': site.id,
                'location_dest_id': warehouse.lot_stock_id.id,
                'origin': 'Return %s' % (spk.name or ''),
                'company_id': spk.company_id.id,
                'spk_id': spk.id,
                'picking_category': 'return',
                'requisition_ref': 'RET/%s' % (spk.name or '').replace(' ', ''),
                'move_ids': [(0, 0, {
                    'description_picking': 'Return %s - %s' % (spk.name, line.product_id.display_name),
                    'product_id': line.product_id.id,
                    'product_uom_qty': line.qty_to_process,
                    'spk_material_id': line.material_id.id,
                    'product_uom': (line.uom_id or line.product_id.uom_id).id,
                    'location_id': site.id,
                    'location_dest_id': warehouse.lot_stock_id.id,
                    'company_id': spk.company_id.id,
                }) for line in return_lines],
            })
            return_picking.action_confirm()
            for line, move in zip(return_lines, return_picking.move_ids):
                line.material_id.move_id = move.id
                line.material_id.leftover_disposition = 'returned'
                line.material_id.disposition_notes = 'Return picking %s created for %s %s' % (
                    return_picking.name, line.qty_to_process, line.uom_id.name or ''
                )

        keep_lines = self.line_ids.filtered(lambda l: l.action_type == 'keep')
        for line in keep_lines:
            line.material_id.leftover_disposition = 'kept_on_site'
            line.material_id.disposition_notes = line.notes or 'Leftover material retained on site as buffer.'

        realloc_lines = self.line_ids.filtered(lambda l: l.action_type == 'reallocate')
        for line in realloc_lines:
            if not line.target_spk_id:
                raise UserError(self.env._('Please select a target SPK for reallocating material %s.') % line.product_id.name)
            target_spk = line.target_spk_id
            existing = target_spk.material_ids.filtered(lambda m: m.product_id == line.product_id)[:1]
            if existing:
                existing.planned_qty += line.qty_to_process
            else:
                self.env['construction.spk.material'].create({
                    'spk_id': target_spk.id,
                    'product_id': line.product_id.id,
                    'uom_id': line.uom_id.id,
                    'planned_qty': line.qty_to_process,
                    'unit_cost': line.product_id.standard_price,
                })
            line.material_id.leftover_disposition = 'reallocated'
            line.material_id.disposition_notes = 'Dialokasikan %s %s ke SPK %s (Unit %s)' % (
                line.qty_to_process, line.uom_id.name or '', target_spk.name, target_spk.unit or '-'
            )
            target_spk.message_post(
                body=Markup(
                    '<b>Material Reallocation Received:</b> %s %s from SPK <b>%s</b>'
                ) % (line.qty_to_process, line.uom_id.name or '', spk.name or '')
            )

        tolerated_lines = self.line_ids.filtered(lambda l: l.action_type == 'tolerated')
        for line in tolerated_lines:
            line.material_id.leftover_disposition = 'tolerated'
            tol_str = f" ({line.material_id.tolerance_percent:g}% tolerance)" if line.material_id.tolerance_percent else ""
            line.material_id.disposition_notes = line.notes or f"Acknowledged as tolerated leftover / normal waste on site{tol_str}."

        log_lines = []
        if return_picking:
            log_lines.append('• <b>Returned to Warehouse:</b> Transfer %s (%d items)' % (return_picking.name, len(return_lines)))
        if keep_lines:
            log_lines.append('• <b>Retained on Site:</b> %s' % ', '.join(
                '%s %s %s' % (l.qty_to_process, l.uom_id.name or '', l.product_id.name) for l in keep_lines
            ))
        if realloc_lines:
            log_lines.append('• <b>Reallocated to Other SPK:</b> %s' % ', '.join(
                '%s %s to %s' % (l.qty_to_process, l.product_id.name, l.target_spk_id.name) for l in realloc_lines
            ))
        if tolerated_lines:
            log_lines.append('• <b>Tolerated Leftover (Normal Waste):</b> %s' % ', '.join(
                '%s %s %s' % (l.qty_to_process, l.uom_id.name or '', l.product_id.name) for l in tolerated_lines
            ))

        spk.message_post(
            body=Markup('<b>Leftover Material Resolution:</b><br/>%s') % Markup('<br/>').join(
                Markup(line) for line in log_lines
            )
        )

        if return_picking:
            return {
                'type': 'ir.actions.act_window',
                'name': self.env._('Material Return to Warehouse'),
                'res_model': 'stock.picking',
                'view_mode': 'form',
                'res_id': return_picking.id,
            }
        return {'type': 'ir.actions.act_window_close'}


class SPKMaterialReturnWizardLine(models.TransientModel):
    _name = 'spk.material.return.wizard.line'
    _description = 'Leftover Material Line'

    wizard_id = fields.Many2one('spk.material.return.wizard', required=True, ondelete='cascade')
    material_id = fields.Many2one('construction.spk.material', required=True)
    product_id = fields.Many2one('product.product', string='Material', required=True)
    uom_id = fields.Many2one('uom.uom', string='UoM')
    delivered_qty = fields.Float(string='Delivered', digits='Product Unit', readonly=True)
    actual_qty = fields.Float(string='Consumed', digits='Product Unit', readonly=True)
    leftover_qty = fields.Float(string='Leftover', digits='Product Unit', readonly=True)
    tolerance_qty = fields.Float(string='Tolerance Limit', digits='Product Unit', readonly=True)
    is_tolerated = fields.Boolean(string='Within Tolerance', readonly=True)
    qty_to_process = fields.Float(string='Qty Process', digits='Product Unit', required=True)
    action_type = fields.Selection(
        [
            ('return', 'Return to Warehouse'),
            ('keep', 'Keep on Site (Buffer)'),
            ('reallocate', 'Reallocate to Sibling Unit'),
            ('tolerated', 'Acknowledge as Tolerated Waste (Sisa Wajar)'),
        ],
        string='Action',
        default='return',
        required=True,
    )
    target_spk_id = fields.Many2one(
        'construction.spk',
        string='Target Unit SPK',
        domain="[('project_id', '=', parent.project_id), ('id', '!=', parent.spk_id)]",
    )
    notes = fields.Char(string='Notes / Reason')
