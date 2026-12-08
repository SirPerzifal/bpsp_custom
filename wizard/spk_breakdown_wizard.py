from markupsafe import Markup
from odoo import api, fields, models
from odoo.exceptions import UserError


class SPKBreakdownWizard(models.TransientModel):
    _name = 'spk.breakdown.wizard'
    _description = 'Break down General SPK to Unit SPKs'

    spk_id = fields.Many2one(
        'construction.spk',
        string='General SPK (Pool)',
        required=True,
        readonly=True,
    )
    project_id = fields.Many2one(related='spk_id.project_id', string='Project', readonly=True)
    discipline_id = fields.Many2one(related='spk_id.discipline_id', string='Work Discipline', readonly=True)
    block = fields.Char(
        string='Filter by Block',
        help='e.g. A. Auto-selects unit tasks in this block that do not have an SPK for this discipline.',
    )
    task_ids = fields.Many2many(
        'project.task',
        string='Target Unit Tasks',
        required=True,
        domain="[('project_id', '=', project_id)]",
    )
    allocation_method = fields.Selection(
        [
            ('equal', 'Divide Scope Lines Evenly Across Units'),
            ('copy', 'Copy Scope Lines Directly to Each Unit'),
        ],
        string='Scope Allocation',
        default='equal',
        required=True,
    )
    load_bom = fields.Boolean(
        string='Load BoM Materials per Unit',
        default=True,
        help='Auto-loads 1 unit of BoM materials for each task type. If False or no BoM, splits General SPK materials evenly.',
    )
    auto_confirm = fields.Boolean(
        string='Auto-Confirm Generated Unit SPKs',
        default=False,
    )
    num_units = fields.Integer(
        string='Selected Units Count',
        compute='_compute_num_units',
    )

    @api.depends('task_ids')
    def _compute_num_units(self):
        for wiz in self:
            wiz.num_units = len(wiz.task_ids)

    @api.onchange('block', 'project_id', 'discipline_id')
    def _onchange_block(self):
        if self.project_id:
            domain = [('project_id', '=', self.project_id.id)]
            if self.block:
                domain.append(('bpsp_block', 'ilike', self.block.strip()))
            matching_tasks = self.env['project.task'].search(domain)
            if self.discipline_id:
                occupied_tasks = self.env['construction.spk'].search([
                    ('task_id', 'in', matching_tasks.ids),
                    ('discipline_id', '=', self.discipline_id.id),
                ]).mapped('task_id')
                available_tasks = matching_tasks - occupied_tasks
            else:
                available_tasks = matching_tasks
            self.task_ids = [(6, 0, available_tasks.ids)]

    def action_breakdown(self):
        self.ensure_one()
        if not self.task_ids:
            raise UserError(self.env._('Please select at least one target unit task.'))
        if not self.spk_id.line_ids:
            raise UserError(self.env._('The General SPK has no scope of work lines to break down.'))

        # Check existing SPKs for the same discipline
        existing_spks = self.env['construction.spk'].search([
            ('task_id', 'in', self.task_ids.ids),
            ('discipline_id', '=', self.discipline_id.id),
        ])
        if existing_spks:
            conflict_units = ', '.join(existing_spks.mapped('task_id.name'))
            raise UserError(self.env._(
                'The following unit(s) already have an SPK for %s: %s'
            ) % (self.discipline_id.name, conflict_units))

        num_units = len(self.task_ids)
        created_spks = self.env['construction.spk']

        for task in self.task_ids:
            # Prepare scope lines
            child_lines = []
            for line in self.spk_id.line_ids:
                if self.allocation_method == 'equal':
                    qty = (line.qty / num_units) if line.qty else 0.0
                    if not line.qty and line.unit_price:
                        unit_price = line.unit_price / num_units
                        price_upah = line.price_upah / num_units
                        price_bahan = line.price_bahan / num_units
                        price_alat = line.price_alat / num_units
                    else:
                        unit_price = line.unit_price
                        price_upah = line.price_upah
                        price_bahan = line.price_bahan
                        price_alat = line.price_alat
                else:
                    qty = line.qty
                    unit_price = line.unit_price
                    price_upah = line.price_upah
                    price_bahan = line.price_bahan
                    price_alat = line.price_alat

                child_lines.append((0, 0, {
                    'sequence': line.sequence,
                    'discipline_id': line.discipline_id.id,
                    'product_id': line.product_id.id,
                    'name': line.name,
                    'uom_id': line.uom_id.id,
                    'qty': qty,
                    'price_upah': price_upah,
                    'price_bahan': price_bahan,
                    'price_alat': price_alat,
                    'unit_price': unit_price,
                    'notes': line.notes,
                }))

            # Prepare materials
            child_materials = []
            bom_loaded = False
            unit_type = task.bpsp_unit_type or self.spk_id.unit_type
            if self.load_bom and unit_type:
                disc_code = (self.discipline_id.code or '').upper()
                type_code = unit_type.upper()
                bom = self.env['mrp.bom'].search([
                    '|',
                    ('code', 'ilike', f'%{type_code}%{disc_code}%'),
                    ('code', 'ilike', f'%{disc_code}%{type_code}%'),
                ], limit=1)
                if not bom:
                    bom = self.env['mrp.bom'].search([
                        ('product_tmpl_id.name', 'ilike', f'Type {type_code}'),
                    ], limit=1)
                if bom and bom.bom_line_ids:
                    for bline in bom.bom_line_ids:
                        child_materials.append((0, 0, {
                            'product_id': bline.product_id.id,
                            'uom_id': bline.product_uom_id.id,
                            'planned_qty': bline.product_qty,
                            'unit_cost': bline.product_id.standard_price,
                        }))
                    bom_loaded = True

            if not bom_loaded and self.spk_id.material_ids:
                for mat in self.spk_id.material_ids:
                    planned_qty = (mat.planned_qty / num_units) if self.allocation_method == 'equal' else mat.planned_qty
                    child_materials.append((0, 0, {
                        'product_id': mat.product_id.id,
                        'uom_id': mat.uom_id.id,
                        'planned_qty': planned_qty,
                        'unit_cost': mat.unit_cost,
                    }))

            child_spk = self.env['construction.spk'].create({
                'spk_type': 'unit',
                'parent_spk_id': self.spk_id.id,
                'project_id': self.spk_id.project_id.id,
                'task_id': task.id,
                'block': task.bpsp_block or self.spk_id.block,
                'unit': task.bpsp_unit,
                'unit_type': unit_type,
                'discipline_line_ids': [
                    (0, 0, {'sequence': dl.sequence, 'discipline_id': dl.discipline_id.id, 'notes': dl.notes})
                    for dl in self.spk_id.discipline_line_ids
                ],
                'partner_id': self.spk_id.partner_id.id,
                'partner_contact': self.spk_id.partner_contact,
                'user_id': self.spk_id.user_id.id,
                'user_job_title': self.spk_id.user_job_title,
                'director_id': self.spk_id.director_id.id,
                'finance_user_id': self.spk_id.finance_user_id.id,
                'date_issued': self.spk_id.date_issued or fields.Date.context_today(self),
                'date_start': self.spk_id.date_start,
                'date_end': self.spk_id.date_end,
                'site_location_id': self.spk_id.site_location_id.id,
                'retention_percent': self.spk_id.retention_percent,
                'tax_status': self.spk_id.tax_status,
                'payment_term_text': self.spk_id.payment_term_text,
                'other_terms': self.spk_id.other_terms,
                'contract_type': self.spk_id.contract_type,
                'line_ids': child_lines,
                'material_ids': child_materials,
            })

            if self.auto_confirm:
                child_spk.action_confirm()

            child_spk.message_post(
                body=Markup(
                    'Generated from General SPK Pool: <b>%s</b>'
                ) % (self.spk_id.name or 'Draft')
            )
            created_spks |= child_spk

        # Chatter on general SPK
        self.spk_id.message_post(
            body=Markup(
                '<b>Breakdown Completed:</b> Generated %d Unit SPK(s):<br/>%s'
            ) % (
                len(created_spks),
                Markup('<br/>').join(
                    Markup('• %s — Unit %s (Block %s)') % (
                        s.name or 'Draft',
                        s.unit or '-',
                        s.block or '-'
                    )
                    for s in created_spks
                )
            )
        )

        return {
            'name': self.env._('Unit SPKs Breakdown'),
            'type': 'ir.actions.act_window',
            'res_model': 'construction.spk',
            'view_mode': 'list,kanban,form',
            'domain': [('parent_spk_id', '=', self.spk_id.id)],
            'context': {
                'default_parent_spk_id': self.spk_id.id,
                'default_project_id': self.spk_id.project_id.id,
                'default_discipline_id': self.discipline_id.id,
                'default_partner_id': self.spk_id.partner_id.id,
            },
        }
