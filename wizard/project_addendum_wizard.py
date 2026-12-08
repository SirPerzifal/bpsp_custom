from odoo import api, fields, models
from odoo.exceptions import UserError


class ProjectAddendumWizard(models.TransientModel):
    _name = 'project.addendum.wizard'
    _description = 'Create Project Addendum'

    project_id = fields.Many2one('project.project', string='Project', required=True)
    date = fields.Date(string='Addendum Date', default=fields.Date.context_today, required=True)
    subject = fields.Char(string='Subject / Reason', required=True)
    description = fields.Text(string='Justification / Notes', required=True)

    change_rab = fields.Boolean(string='Update / Add Approved RAB', default=True)
    rab_line_ids = fields.One2many('project.addendum.rab.line', 'wizard_id', string='RAB Changes')

    change_dates = fields.Boolean(string='Update Planned Dates', default=False)
    new_date_start = fields.Date(string='New Planned Start')
    new_date_end = fields.Date(string='New Planned End')

    change_tolerance = fields.Boolean(string='Update Material Tolerance (%)', default=False)
    new_tolerance_percent = fields.Float(string='New Material Tolerance (%)')

    attachment_ids = fields.Many2many('ir.attachment', string='Attachments')

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.project_id:
            self.new_date_start = self.project_id.date_start
            self.new_date_end = self.project_id.date
            self.new_tolerance_percent = self.project_id.bpsp_material_tolerance_percent

    def action_create_project_addendum(self):
        self.ensure_one()
        if not self.subject or not self.description:
            raise UserError(self.env._('Subject and Justification are required.'))
        if not (self.change_rab or self.change_dates or self.change_tolerance):
            raise UserError(self.env._('Please select at least one change type (RAB, Planned Dates, or Material Tolerance).'))

        project = self.project_id.with_context(bypass_addendum_lock=True)
        RabLine = self.env['project.rab.line'].with_context(bypass_addendum_lock=True)
        details = []
        amount_delta = 0.0

        if self.change_rab:
            if not self.rab_line_ids:
                raise UserError(self.env._('Please add at least one RAB change line.'))
            for ch in self.rab_line_ids:
                existing = RabLine.search([
                    ('project_id', '=', project.id),
                    ('product_id', '=', ch.product_id.id),
                ], limit=1)
                if existing:
                    old_sub = existing.subtotal
                    existing.write({
                        'approved_qty': ch.new_approved_qty,
                        'estimated_price': ch.new_estimated_price,
                        'notes': ch.notes or existing.notes,
                    })
                    amount_delta += (existing.subtotal - old_sub)
                    details.append(f"Updated RAB {ch.product_id.display_name}: Qty={ch.new_approved_qty:g}, Price={ch.new_estimated_price:,.2f}")
                else:
                    created = RabLine.create({
                        'project_id': project.id,
                        'product_id': ch.product_id.id,
                        'approved_qty': ch.new_approved_qty,
                        'estimated_price': ch.new_estimated_price,
                        'notes': ch.notes,
                    })
                    amount_delta += created.subtotal
                    details.append(f"Added RAB {ch.product_id.display_name}: Qty={ch.new_approved_qty:g}, Price={ch.new_estimated_price:,.2f}")

        proj_vals = {}
        if self.change_dates:
            proj_vals['date_start'] = self.new_date_start
            proj_vals['date'] = self.new_date_end
            details.append(f"Planned Dates updated to {self.new_date_start} -> {self.new_date_end}")
        if self.change_tolerance:
            proj_vals['bpsp_material_tolerance_percent'] = self.new_tolerance_percent
            details.append(f"Material Tolerance updated to {self.new_tolerance_percent:g}%")
        if proj_vals:
            project.write(proj_vals)

        addendum = self.env['construction.spk.addendum'].create({
            'addendum_scope': 'project',
            'project_id': project.id,
            'date': self.date,
            'subject': self.subject,
            'description': self.description + ("\n\nChanges:\n- " + "\n- ".join(details) if details else ''),
            'amount_change': amount_delta,
            'new_date_end': self.new_date_end if self.change_dates else project.date,
            'attachment_ids': [(6, 0, self.attachment_ids.ids)],
        })

        project.message_post(body=f"{addendum.name} created: {self.subject}\n" + "\n".join(details))
        return {'type': 'ir.actions.act_window_close'}


class ProjectAddendumRabLine(models.TransientModel):
    _name = 'project.addendum.rab.line'
    _description = 'Project Addendum RAB Change Line'

    wizard_id = fields.Many2one('project.addendum.wizard', required=True, ondelete='cascade')
    product_id = fields.Many2one('product.product', string='Product / Material', required=True)
    new_approved_qty = fields.Float(string='New Approved Qty', digits='Product Unit of Measure')
    new_estimated_price = fields.Float(string='New Estimated Price')
    notes = fields.Char(string='Notes')

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and self.wizard_id.project_id:
            existing = self.env['project.rab.line'].search([
                ('project_id', '=', self.wizard_id.project_id.id),
                ('product_id', '=', self.product_id.id),
            ], limit=1)
            if existing:
                self.new_approved_qty = existing.approved_qty
                self.new_estimated_price = existing.estimated_price
            else:
                self.new_approved_qty = 0.0
                self.new_estimated_price = self.product_id.standard_price or self.product_id.list_price or 0.0
