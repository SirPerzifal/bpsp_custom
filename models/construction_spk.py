import datetime
import re
from markupsafe import Markup
from odoo import api, fields, models
from odoo.exceptions import AccessError, RedirectWarning, UserError, ValidationError


DEFAULT_OTHER_TERMS = """1. Masa Pemeliharaan 90 hari terhitung dari BASTP I.
2. Pencairan retensi 5% setelah habisnya masa pemeliharaan / BASTP II.
3. Pekerjaan harus dikerjakan paling lambat 7 hari sejak dikeluarkan SPK ini, apabila tidak dikerjakan maka akan didenda dengan nilai 0,1% per hari dari total nilai kontrak.
4. Apabila dalam 3 hari berturut-turut tidak dikerjakan setelah SPK ini dikeluarkan maka akan dilakukan pembatalan secara sepihak.
5. Pekerjaan Tambah Kurang akan disertakan pada saat opname terakhir.
6. Pengajuan Opname harus disertakan :
   a. Photocopy SPK & Photo Progress di Lapangan.
   b. Perhitungan Bobot Kerja sesuai progress lapangan (dari BQ)."""


class ConstructionSPK(models.Model):
    _name = 'construction.spk'
    _description = 'Surat Perintah Kerja'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'

    name = fields.Char(
        string='SPK Number',
        required=True,
        copy=False,
        readonly=True,
        default=lambda self: self.env._('New'),
        tracking=True,
    )
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company, index=True,
    )
    currency_id = fields.Many2one(related='company_id.currency_id')
    spk_type = fields.Selection(
        [('unit', 'Unit SPK'), ('general', 'General SPK (Pool)')],
        string='SPK Type',
        default='unit',
        required=True,
        tracking=True,
    )
    parent_spk_id = fields.Many2one(
        'construction.spk',
        string='General SPK (Pool)',
        domain="[('spk_type', '=', 'general'), ('project_id', '=', project_id)]",
        tracking=True,
    )
    child_spk_ids = fields.One2many(
        'construction.spk',
        'parent_spk_id',
        string='Unit SPKs (Breakdown)',
    )
    child_spk_count = fields.Integer(
        string='Unit SPKs Count',
        compute='_compute_child_spk_count',
    )
    allocated_amount = fields.Monetary(
        string='Allocated to Units',
        compute='_compute_child_spk_totals',
        store=True,
    )
    unallocated_amount = fields.Monetary(
        string='Remaining Pool Value',
        compute='_compute_child_spk_totals',
        store=True,
    )
    project_id = fields.Many2one('project.project', string='Project', required=True, tracking=True)
    stage_id = fields.Many2one(
        'project.task.type',
        string='Block',
        domain="['|', ('project_ids', '!=', False), ('project_ids', 'in', project_id)]",
        tracking=True,
    )
    task_ids = fields.Many2many(
        'project.task',
        'construction_spk_project_task_rel',
        'spk_id',
        'task_id',
        string='Housing Units',
        domain="stage_id and [('project_id', '=', project_id), '|', ('stage_id', '=', stage_id), ('bpsp_block', '=', block)] or [('project_id', '=', project_id)]",
        tracking=True,
    )
    task_id = fields.Many2one(
        'project.task', string='Primary Unit Task', required=False, tracking=True,
        domain="[('project_id', '=', project_id)]",
    )
    unit_summary_ids = fields.One2many(
        'construction.spk.unit.summary',
        'spk_id',
        string='Units by Type Summary',
        compute='_compute_unit_summary',
        store=True,
    )
    total_units_count = fields.Integer(
        string='Total Units',
        compute='_compute_total_units_count',
        store=True,
    )
    unit_type_id = fields.Many2one('project.unit.type', string='Unit Type')
    block = fields.Char(string='Block')
    unit = fields.Char(string='Unit Number')
    unit_type = fields.Selection(
        [('a', 'Type A'), ('b', 'Type B'), ('c', 'Type C')],
        string='Unit Type (Legacy)',
    )
    discipline_line_ids = fields.One2many(
        'construction.spk.discipline',
        'spk_id',
        string='Work Disciplines',
        copy=True,
    )
    discipline_ids = fields.Many2many(
        'construction.discipline',
        compute='_compute_discipline_ids',
        store=True,
        string='Work Disciplines (List)',
    )
    discipline_id = fields.Many2one(
        'construction.discipline',
        string='Work Discipline',
        compute='_compute_discipline_id',
        inverse='_inverse_discipline_id',
        store=True,
        tracking=True,
    )
    partner_id = fields.Many2one('res.partner', string='Subcontractor', required=True, tracking=True)
    partner_phone = fields.Char(related='partner_id.phone', string='Subcontractor Phone')
    partner_contact = fields.Char(string='Subcontractor Contact')
    user_id = fields.Many2one('res.users', string='Internal PIC', default=lambda self: self.env.user, tracking=True)
    user_job_title = fields.Char(string='PIC Job Title', default='Project Manager')
    gm_id = fields.Many2one('res.users', string='GM (PDF)')
    director_id = fields.Many2one('res.users', string='Director (PDF)')
    finance_user_id = fields.Many2one('res.users', string='Finance (PDF)')
    date_issued = fields.Date(string='Date Issued', default=fields.Date.context_today)
    date_start = fields.Date(string='Planned Start', required=True, tracking=True)
    date_end = fields.Date(string='Planned End', required=True, tracking=True)
    duration = fields.Integer(string='Duration (Days)', compute='_compute_duration')
    actual_start = fields.Date(string='Actual Start')
    actual_end = fields.Date(string='Actual End')
    state = fields.Selection(
        [
            ('draft', 'Draft'),
            ('pending_approval', 'Waiting Signatures'),
            ('confirmed', 'Confirmed'),
            ('progress', 'In Progress'),
            ('done', 'Done'),
            ('closed', 'Closed'),
        ],
        default='draft',
        required=True,
        tracking=True,
        copy=False,
    )
    bpsp_require_spk_4_signatures = fields.Boolean(
        related='company_id.bpsp_require_spk_4_signatures',
    )
    approval_flow = fields.Selection(
        [
            ('full_4', '4 Signatures (PM -> GM -> Director -> Finance)'),
            ('pm_gm_dir', '3 Signatures (PM -> GM -> Director)'),
            ('pm_dir', '2 Signatures (PM -> Director)'),
            ('pm_gm', '2 Signatures (PM -> GM)'),
            ('pm_fin', '2 Signatures (PM -> Finance)'),
        ],
        string='Approval Flow',
        default='full_4',
        required=True,
        tracking=True,
    )
    approval_step = fields.Selection(
        [
            ('draft', 'Draft'),
            ('pm', '1. Project Manager'),
            ('gm', '2. General Manager'),
            ('director', '3. Director'),
            ('finance', '4. Finance Manager'),
            ('done', 'Completed'),
        ],
        string='Approval Step',
        default='draft',
        copy=False,
        tracking=True,
    )
    pm_signature = fields.Binary(string='PM Signature', copy=False, attachment=False)
    pm_signed_by = fields.Many2one('res.users', string='PM Signed By', copy=False, readonly=True)
    pm_signed_on = fields.Datetime(string='PM Signed On', copy=False, readonly=True)
    gm_signature = fields.Binary(string='GM Signature', copy=False, attachment=False)
    gm_signed_by = fields.Many2one('res.users', string='GM Signed By', copy=False, readonly=True)
    gm_signed_on = fields.Datetime(string='GM Signed On', copy=False, readonly=True)
    director_signature = fields.Binary(string='Director Signature', copy=False, attachment=False)
    director_signed_by = fields.Many2one('res.users', string='Director Signed By', copy=False, readonly=True)
    director_signed_on = fields.Datetime(string='Director Signed On', copy=False, readonly=True)
    finance_signature = fields.Binary(string='Finance Signature', copy=False, attachment=False)
    finance_signed_by = fields.Many2one('res.users', string='Finance Signed By', copy=False, readonly=True)
    finance_signed_on = fields.Datetime(string='Finance Signed On', copy=False, readonly=True)
    is_fully_signed = fields.Boolean(
        string='All 4 Parties Signed',
        compute='_compute_is_fully_signed',
    )
    progress = fields.Float(string='% Progress', tracking=True)
    is_late = fields.Boolean(string='Overdue', compute='_compute_is_late', search='_search_is_late')
    analytic_account_id = fields.Many2one('account.analytic.account', string='Analytic Account')
    job_name = fields.Char(string='Job Name')
    location_name = fields.Char(string='Location')
    work_volume = fields.Float(string='Work Volume', digits='Product Unit')
    work_uom_id = fields.Many2one('uom.uom', string='Volume UoM')
    contract_type = fields.Char(string='Contract Type', default='Borong Upah')
    partner_tax_type = fields.Selection(
        [('person', 'Perorangan'), ('company', 'Company')],
        string='Tipe Pajak Kontraktor',
        compute='_compute_partner_tax_type',
        store=True,
        readonly=False,
    )
    tax_status = fields.Char(
        string='Tax Status',
        compute='_compute_tax_status',
        store=True,
        readonly=False,
    )
    can_mark_done = fields.Boolean(
        string='Can Mark Done',
        compute='_compute_can_mark_done',
    )
    payment_term_text = fields.Text(
        string='Payment Terms',
        default='Dibayarkan berdasarkan progress Opname di lapangan dikurangi retensi 5%.',
    )
    other_terms = fields.Text(string='Other Terms', default=DEFAULT_OTHER_TERMS)
    retention_percent = fields.Float(string='Retention (%)', default=5.0)
    attachment_note = fields.Char(
        string='Attachment Note',
        default='Lampiran: Siteplan dan RAB.',
    )
    work_notes = fields.Text(string='Catatan Pekerjaan (RAB)')
    amount_words = fields.Char(string='Amount in Words', compute='_compute_amount_words')
    site_location_id = fields.Many2one(
        'stock.location',
        string='Site Location',
        domain="[('usage', '=', 'internal')]",
    )
    line_ids = fields.One2many('construction.spk.line', 'spk_id', string='Scope of Work', copy=True)
    material_ids = fields.One2many('construction.spk.material', 'spk_id', string='Materials', copy=True)
    labor_ids = fields.One2many('construction.spk.labor', 'spk_id', string='Subcon Workers', copy=True)
    addendum_ids = fields.One2many('construction.spk.addendum', 'spk_id', string='Addenda', copy=False)
    addendum_count = fields.Integer(string='Addenda Count', compute='_compute_addendum_count')
    addendum_amount = fields.Monetary(string='Addenda Variation', compute='_compute_addendum_totals', store=True)
    total_work_value = fields.Monetary(string='Total Work Value', compute='_compute_totals', store=True)
    total_material = fields.Monetary(string='Total Material Cost', compute='_compute_totals', store=True)
    grand_total = fields.Monetary(string='Total SPK Value', compute='_compute_totals', store=True)
    budget_material = fields.Monetary(string='Material Budget', compute='_compute_budget_actual', store=True)
    budget_total = fields.Monetary(string='Budget', compute='_compute_budget_actual', store=True)
    actual_material_cost = fields.Monetary(string='Actual Material', compute='_compute_budget_actual', store=True)
    actual_total = fields.Monetary(string='Actual', compute='_compute_budget_actual', store=True)
    budget_variance = fields.Monetary(string='Variance', compute='_compute_budget_actual', store=True)
    total_material_planned_qty = fields.Float(string='Total Planned Material Qty', compute='_compute_material_qty_summary', digits='Product Unit')
    total_material_delivered_qty = fields.Float(string='Total Net Delivered Qty', compute='_compute_material_qty_summary', digits='Product Unit')
    total_material_consumed_qty = fields.Float(string='Total Consumed Qty', compute='_compute_material_qty_summary', digits='Product Unit')
    total_material_leftover_qty = fields.Float(string='Total Leftover Qty', compute='_compute_material_qty_summary', digits='Product Unit')
    rab_summary_ids = fields.One2many(
        'construction.spk.rab.summary',
        'spk_id',
        string='RAB vs SPK Comparison',
        compute='_compute_rab_summary',
        store=True,
    )
    picking_ids = fields.One2many('stock.picking', 'spk_id', string='Stock Pickings')
    picking_count = fields.Integer(compute='_compute_picking_count')
    purchase_ids = fields.One2many('purchase.order', 'spk_id', string='RFQs / Purchase Orders')
    purchase_count = fields.Integer(compute='_compute_purchase_count')
    leftover_count = fields.Integer(string='Pending Leftovers Count', compute='_compute_leftover_count')
    material_tolerance_percent = fields.Float(
        string='Material Tolerance (%)',
        compute='_compute_material_tolerance_percent',
        help='Effective material tolerance percentage for this SPK (inherited from Project, or Company settings).',
    )
    allowed_rab_product_ids = fields.Many2many(
        'product.product',
        compute='_compute_allowed_rab_product_ids',
        help='Products present in the project Approved RAB (empty when project has no RAB).',
    )

    @api.depends('project_id.rab_line_ids.product_id')
    def _compute_allowed_rab_product_ids(self):
        for spk in self:
            spk.allowed_rab_product_ids = spk.project_id.rab_line_ids.mapped('product_id')

    @api.depends('discipline_line_ids.discipline_id')
    def _compute_discipline_ids(self):
        for spk in self:
            spk.discipline_ids = spk.discipline_line_ids.mapped('discipline_id')

    @api.depends('discipline_line_ids.discipline_id', 'discipline_line_ids.sequence')
    def _compute_discipline_id(self):
        for spk in self:
            first_line = spk.discipline_line_ids[:1]
            spk.discipline_id = first_line.discipline_id if first_line else False

    def _inverse_discipline_id(self):
        for spk in self:
            if spk.discipline_id and spk.discipline_id not in spk.discipline_line_ids.mapped('discipline_id'):
                self.env['construction.spk.discipline'].create({
                    'spk_id': spk.id,
                    'discipline_id': spk.discipline_id.id,
                })

    @api.depends('project_id.bpsp_material_tolerance_percent', 'company_id.bpsp_material_tolerance_percent')
    def _compute_material_tolerance_percent(self):
        for spk in self:
            if spk.project_id and spk.project_id.bpsp_material_tolerance_percent > 0:
                spk.material_tolerance_percent = spk.project_id.bpsp_material_tolerance_percent
            else:
                spk.material_tolerance_percent = spk.company_id.bpsp_material_tolerance_percent or 0.0

    @api.depends('date_start', 'date_end')
    def _compute_duration(self):
        for spk in self:
            if spk.date_start and spk.date_end:
                spk.duration = (spk.date_end - spk.date_start).days
            else:
                spk.duration = 0

    @api.depends('date_end', 'state')
    def _compute_is_late(self):
        today = fields.Date.context_today(self)
        open_states = {'confirmed', 'progress'}
        for spk in self:
            spk.is_late = bool(
                spk.date_end and spk.date_end < today and spk.state in open_states
            )

    def _search_is_late(self, operator, value):
        if operator != '=' or not value:
            return NotImplemented
        today = fields.Date.context_today(self)
        return [
            ('date_end', '<', today),
            ('state', 'in', ('confirmed', 'progress')),
        ]

    @api.depends('child_spk_ids')
    def _compute_child_spk_count(self):
        for spk in self:
            spk.child_spk_count = len(spk.child_spk_ids)

    @api.depends('child_spk_ids.grand_total', 'grand_total')
    def _compute_child_spk_totals(self):
        for spk in self:
            allocated = sum(spk.child_spk_ids.mapped('grand_total'))
            spk.allocated_amount = allocated
            spk.unallocated_amount = max(0.0, spk.grand_total - allocated)

    @api.depends('addendum_ids')
    def _compute_addendum_count(self):
        for spk in self:
            spk.addendum_count = len(spk.addendum_ids)

    @api.depends('task_ids')
    def _compute_total_units_count(self):
        for spk in self:
            spk.total_units_count = len(spk.task_ids)

    @api.depends('task_ids', 'task_ids.unit_type_id', 'task_ids.bpsp_unit_type', 'task_ids.name', 'task_ids.bpsp_unit')
    def _compute_unit_summary(self):
        for spk in self:
            summary_lines = []
            if spk.task_ids:
                tasks_by_type = {}
                for task in spk.task_ids:
                    type_name = task.unit_type_id.name if task.unit_type_id else (
                        dict(task._fields['bpsp_unit_type'].selection).get(task.bpsp_unit_type) if task.bpsp_unit_type else 'Standard'
                    )
                    type_id = task.unit_type_id.id if task.unit_type_id else False
                    if type_name not in tasks_by_type:
                        tasks_by_type[type_name] = {'type_id': type_id, 'tasks': []}
                    tasks_by_type[type_name]['tasks'].append(task)

                for type_name, data in sorted(tasks_by_type.items()):
                    unit_labels = [t.bpsp_unit or t.name for t in data['tasks']]
                    summary_lines.append((0, 0, {
                        'unit_type_id': data['type_id'],
                        'unit_type_name': type_name,
                        'unit_count': len(data['tasks']),
                        'unit_names': ', '.join(unit_labels),
                    }))
            spk.unit_summary_ids = [(5, 0, 0)] + summary_lines

    @api.depends('addendum_ids.amount_change')
    def _compute_addendum_totals(self):
        for spk in self:
            spk.addendum_amount = sum(spk.addendum_ids.mapped('amount_change'))

    @api.depends('line_ids.subtotal', 'material_ids.total_cost', 'addendum_ids.amount_change')
    def _compute_totals(self):
        for spk in self:
            spk.total_work_value = sum(spk.line_ids.mapped('subtotal'))
            spk.total_material = sum(spk.material_ids.mapped('total_cost'))
            spk.addendum_amount = sum(spk.addendum_ids.mapped('amount_change'))
            spk.grand_total = spk.total_work_value + spk.addendum_amount

    @api.depends(
        'line_ids.subtotal',
        'material_ids.planned_qty',
        'material_ids.actual_qty',
        'material_ids.unit_cost',
        'addendum_ids.amount_change',
    )
    def _compute_budget_actual(self):
        for spk in self:
            work = sum(spk.line_ids.mapped('subtotal'))
            budget_material = sum(line.planned_qty * line.unit_cost for line in spk.material_ids)
            actual_material = sum(line.actual_qty * line.unit_cost for line in spk.material_ids)
            # P1-B04: Tenaga subkon is tracking only (attendance/hours) - excluded from budget/actual cost calculation
            addendum_amount = sum(spk.addendum_ids.mapped('amount_change'))
            spk.budget_material = budget_material
            spk.budget_total = work + budget_material + addendum_amount
            spk.actual_material_cost = actual_material
            spk.actual_total = actual_material
            spk.budget_variance = spk.budget_total - spk.actual_total

    @api.depends('material_ids.planned_qty', 'material_ids.net_delivered_qty', 'material_ids.actual_qty', 'material_ids.leftover_qty')
    def _compute_material_qty_summary(self):
        for spk in self:
            spk.total_material_planned_qty = sum(spk.material_ids.mapped('planned_qty'))
            spk.total_material_delivered_qty = sum(spk.material_ids.mapped('net_delivered_qty'))
            spk.total_material_consumed_qty = sum(spk.material_ids.mapped('actual_qty'))
            spk.total_material_leftover_qty = sum(spk.material_ids.mapped('leftover_qty'))

    @api.depends(
        'project_id.rab_line_ids',
        'line_ids.product_id',
        'line_ids.subtotal',
        'line_ids.qty',
        'material_ids.product_id',
        'material_ids.planned_qty',
        'material_ids.actual_qty',
        'material_ids.unit_cost',
    )
    def _compute_rab_summary(self):
        SPKLine = self.env['construction.spk.line']
        for spk in self:
            lines = []
            rab_by_prod = {r.product_id.id: r for r in spk.project_id.rab_line_ids if r.product_id}
            products = spk.line_ids.mapped('product_id') | spk.material_ids.mapped('product_id')
            for prod in products:
                rab = rab_by_prod.get(prod.id)
                scope_lines = spk.line_ids.filtered(lambda l: l.product_id == prod)
                mat_lines = spk.material_ids.filtered(lambda m: m.product_id == prod)
                if scope_lines:
                    spk_amount = sum(scope_lines.mapped('subtotal'))
                    spk_qty = sum(scope_lines.mapped('qty'))
                    rab_qty = rab.approved_qty if rab else 0.0
                    rab_amount = rab.subtotal if rab else 0.0
                    other_lines = SPKLine.search([
                        ('spk_id.project_id', '=', spk.project_id.id),
                        ('spk_id.state', 'in', ('confirmed', 'progress', 'done', 'closed')),
                        ('spk_id', '!=', spk.id),
                        ('product_id', '=', prod.id),
                    ]) if spk.project_id and spk.id else SPKLine
                    other_amount = sum(other_lines.mapped('subtotal'))
                    left_amount = (rab_amount - other_amount - spk_amount) if rab else 0.0
                    lines.append((0, 0, {
                        'product_id': prod.id,
                        'line_type': 'scope',
                        'rab_qty': rab_qty,
                        'spk_qty': spk_qty,
                        'left_qty': (rab_qty - spk_qty) if rab else 0.0,
                        'rab_amount': rab_amount,
                        'spk_amount': spk_amount,
                        'left_amount': left_amount,
                    }))
                if mat_lines:
                    spk_qty = sum(mat_lines.mapped('planned_qty'))
                    actual_qty = sum(mat_lines.mapped('actual_qty'))
                    rab_qty = rab.approved_qty if rab else 0.0
                    lines.append((0, 0, {
                        'product_id': prod.id,
                        'line_type': 'material',
                        'rab_qty': rab_qty,
                        'spk_qty': spk_qty,
                        'left_qty': (rab_qty - spk_qty) if rab else 0.0,
                        'actual_qty': actual_qty,
                        'actual_variance_qty': spk_qty - actual_qty,
                        'rab_amount': 0.0,
                        'spk_amount': 0.0,
                        'left_amount': 0.0,
                    }))
            spk.rab_summary_ids = [(5, 0, 0)] + lines

    @api.depends('grand_total', 'currency_id')
    def _compute_amount_words(self):
        from num2words import num2words
        for spk in self:
            if not spk.currency_id:
                spk.amount_words = False
                continue
            if spk.currency_id.name == 'IDR':
                try:
                    amount_int = int(round(spk.grand_total or 0.0))
                    spk.amount_words = f"{num2words(amount_int, lang='id').title()} Rupiah"
                    continue
                except Exception:
                    pass
            spk.amount_words = spk.currency_id.with_context(lang='id_ID').amount_to_text(spk.grand_total)

    def _compute_picking_count(self):
        for spk in self:
            spk.picking_count = len(spk.picking_ids)

    @api.depends('purchase_ids')
    def _compute_purchase_count(self):
        for spk in self:
            spk.purchase_count = len(spk.purchase_ids)

    @api.depends('material_ids.leftover_qty', 'material_ids.leftover_disposition')
    def _compute_leftover_count(self):
        for spk in self:
            spk.leftover_count = len(spk.material_ids.filtered(
                lambda m: m.leftover_qty > 0 and m.leftover_disposition == 'pending'
            ))

    def _values_from_task(self, task):
        if not task:
            return {}
        clean_block = task.stage_id.name or ''
        for prefix in ('Block', 'Blok', 'BLOCK', 'BLOK'):
            if clean_block.startswith(prefix):
                clean_block = clean_block[len(prefix):].strip()
                break
        res = {
            'project_id': task.project_id.id,
            'block': task.bpsp_block or clean_block or (task.stage_id.name if task.stage_id else False),
            'unit': task.bpsp_unit,
            'unit_type': task.bpsp_unit_type,
            'unit_type_id': task.unit_type_id.id if task.unit_type_id else False,
            'analytic_account_id': task.project_id.account_id.id,
            'location_name': task.project_id.name,
        }
        if task.stage_id:
            res['stage_id'] = task.stage_id.id
        return res

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('task_ids') and not vals.get('task_id'):
                extracted_ids = []
                for cmd in vals['task_ids']:
                    if isinstance(cmd, (list, tuple)):
                        if cmd[0] == 6 and cmd[2]:
                            extracted_ids.extend(cmd[2])
                        elif cmd[0] == 4:
                            extracted_ids.append(cmd[1])
                if extracted_ids and (vals.get('spk_type') == 'unit' or len(extracted_ids) == 1):
                    vals['task_id'] = extracted_ids[0]
            elif vals.get('task_id') and not vals.get('task_ids'):
                vals['task_ids'] = [(4, vals['task_id'])]

        tasks = self.env['project.task'].browse([
            vals['task_id'] for vals in vals_list if vals.get('task_id')
        ])
        task_by_id = {task.id: task for task in tasks}
        for vals in vals_list:
            for field_name, value in self._values_from_task(task_by_id.get(vals.get('task_id'))).items():
                vals.setdefault(field_name, value)
            if vals.get('stage_id') and not vals.get('block'):
                stage = self.env['project.task.type'].browse(vals['stage_id'])
                clean_block = stage.name or ''
                for prefix in ('Block', 'Blok', 'BLOCK', 'BLOK'):
                    if clean_block.startswith(prefix):
                        clean_block = clean_block[len(prefix):].strip()
                        break
                vals['block'] = clean_block or stage.name
            if vals.get('block') and vals.get('project_id') and not vals.get('stage_id'):
                stages = self.env['project.task.type'].search([
                    '|', ('project_ids', '=', False), ('project_ids', 'in', [vals['project_id']]),
                    ('name', 'ilike', vals['block']),
                ])
                if stages:
                    vals['stage_id'] = stages[0].id

            # Auto-populate tasks for the selected stage/block if not explicitly provided
            if (vals.get('stage_id') or vals.get('block')) and vals.get('project_id') and not vals.get('task_ids') and not vals.get('task_id'):
                if vals.get('spk_type') != 'general':
                    domain = [('project_id', '=', vals['project_id'])]
                    if vals.get('stage_id') and vals.get('block'):
                        domain.extend(['|', ('stage_id', '=', vals['stage_id']), ('bpsp_block', '=', vals['block'])])
                    elif vals.get('stage_id'):
                        domain.append(('stage_id', '=', vals['stage_id']))
                    else:
                        domain.append(('bpsp_block', '=', vals['block']))
                    matching = self.env['project.task'].search(domain)
                    if matching:
                        vals['task_ids'] = [(6, 0, matching.ids)]
                        if len(matching) == 1:
                            vals['task_id'] = matching[0].id
                            vals.setdefault('unit', matching[0].bpsp_unit)
                            vals.setdefault('unit_type', matching[0].bpsp_unit_type)
                            vals.setdefault('unit_type_id', matching[0].unit_type_id.id if matching[0].unit_type_id else False)
            if 'spk_type' not in vals:
                t_ids = vals.get('task_ids')
                count = 0
                if t_ids:
                    for cmd in t_ids:
                        if isinstance(cmd, (list, tuple)) and cmd[0] == 6:
                            count += len(cmd[2])
                        elif isinstance(cmd, (list, tuple)) and cmd[0] == 4:
                            count += 1
                vals['spk_type'] = 'general' if count > 1 else 'unit'

            if not vals.get('job_name') and vals.get('discipline_id'):
                discipline = self.env['construction.discipline'].browse(vals['discipline_id'])
                project = self.env['project.project'].browse(vals.get('project_id'))
                if vals.get('spk_type') == 'general':
                    block_desc = ('Blok %s' % vals.get('block')) if vals.get('block') else 'Block Work'
                    vals['job_name'] = 'Pekerjaan %s - %s - %s' % (discipline.name, project.name or '', block_desc)
                else:
                    vals['job_name'] = 'Pekerjaan %s - %s' % (discipline.name, project.name or '')
            if not vals.get('site_location_id') and vals.get('project_id'):
                project = self.env['project.project'].browse(vals['project_id'])
                if project.site_location_id:
                    vals['site_location_id'] = project.site_location_id.id
            if not vals.get('partner_contact') and vals.get('partner_id'):
                partner = self.env['res.partner'].browse(vals['partner_id'])
                vals['partner_contact'] = partner.name
        records = super().create(vals_list)
        records._check_spk_rab_limit(allow_redirect=False)
        for spk in records:
            spk._sync_tasks_subcontractor_and_deadline()
        return records

    @staticmethod
    def _has_restricted_material_cmd(material_cmds):
        if not material_cmds:
            return False
        for cmd in material_cmds:
            if not isinstance(cmd, (list, tuple)):
                continue
            if cmd[0] in (0, 2, 3, 5, 6):
                return True
            if cmd[0] == 1 and isinstance(cmd[2], dict):
                if any(k in cmd[2] for k in ('product_id', 'planned_qty', 'uom_id')):
                    return True
        return False

    def write(self, vals):
        if not self.env.su and not self.env.is_admin():
            if 'other_terms' in vals and not self.env.user.has_group('bpsp_custom.group_spk_edit_terms'):
                raise AccessError(self.env._('Only users with the "SPK: Edit Other Terms" permission can edit Other Terms.'))
            if any(f in vals for f in ('gm_id', 'director_id', 'finance_user_id')) and not self.env.user.has_group('bpsp_custom.group_spk_manage_approvers'):
                raise AccessError(self.env._('Only users with the "SPK: Manage Approvers" permission can change GM, Director, or Finance signatories.'))
        if not self.env.context.get('bypass_addendum_lock'):
            protected = {'line_ids', 'date_start', 'date_end', 'discipline_line_ids', 'partner_id', 'task_ids'}
            needs_addendum = bool(protected.intersection(vals.keys())) or self._has_restricted_material_cmd(vals.get('material_ids'))
            if needs_addendum:
                started_spks = self.filtered(lambda s: s.state in ('progress', 'done', 'closed'))
                if started_spks:
                    spk = started_spks[0]
                    action = self.env.ref('bpsp_custom.action_spk_addendum_wizard', raise_if_not_found=False)
                    msg = self.env._(
                        "SPK '%(spk)s' has already started.\n"
                        "Scope of Work, Material Planned Qty, Dates, Disciplines, and Subcontractor cannot be edited directly.\n\n"
                        "Please create an SPK Addendum to request changes."
                    ) % {'spk': spk.name}
                    if action:
                        raise RedirectWarning(
                            msg,
                            action.id,
                            self.env._('Create Addendum'),
                            {'default_spk_id': spk.id},
                        )
                    raise ValidationError(msg)

        if vals.get('task_ids') and not vals.get('task_id'):
            extracted_ids = []
            for cmd in vals['task_ids']:
                if isinstance(cmd, (list, tuple)):
                    if cmd[0] == 6 and cmd[2]:
                        extracted_ids.extend(cmd[2])
                    elif cmd[0] == 4:
                        extracted_ids.append(cmd[1])
            if extracted_ids:
                vals = dict(vals, task_id=extracted_ids[0])
        elif vals.get('task_id') and not vals.get('task_ids'):
            vals = dict(vals, task_ids=[(4, vals['task_id'])])

        if vals.get('task_id') and not any(key in vals for key in ('block', 'unit', 'unit_type', 'stage_id')):
            vals = dict(vals, **self._values_from_task(self.env['project.task'].browse(vals['task_id'])))
        elif vals.get('stage_id') and not vals.get('block'):
            stage = self.env['project.task.type'].browse(vals['stage_id'])
            clean_block = stage.name or ''
            for prefix in ('Block', 'Blok', 'BLOCK', 'BLOK'):
                if clean_block.startswith(prefix):
                    clean_block = clean_block[len(prefix):].strip()
                    break
            vals = dict(vals, block=clean_block or stage.name)
        res = super().write(vals)
        if any(f in vals for f in ('partner_id', 'date_end', 'task_ids', 'task_id', 'stage_id')):
            self._sync_tasks_subcontractor_and_deadline()
        if any(f in vals for f in ('line_ids', 'material_ids', 'project_id')):
            self._check_spk_rab_limit(allow_redirect=True)
        if 'material_ids' in vals:
            self.material_ids._sync_open_issue_pickings()
        return res

    def unlink(self):
        non_draft = self.filtered(lambda spk: spk.state != 'draft')
        if non_draft:
            raise UserError(self.env._(
                'Cannot delete SPK %(names)s because only Draft SPKs can be deleted.',
                names=', '.join(non_draft.mapped('name')),
            ))
        return super().unlink()

    @api.onchange('project_id')
    def _onchange_project_id(self):
        if self.stage_id and self.project_id:
            if self.stage_id.project_ids and self.project_id not in self.stage_id.project_ids:
                self.stage_id = False
        if self.task_id and self.task_id.project_id != self.project_id:
            self.task_id = False
        if self.project_id:
            self.analytic_account_id = self.project_id.account_id
            self.location_name = self.project_id.name
            if self.project_id.site_location_id and not self.site_location_id:
                self.site_location_id = self.project_id.site_location_id

    @api.onchange('stage_id')
    def _onchange_stage_id(self):
        if not self.stage_id:
            return
        clean_block = self.stage_id.name or ''
        for prefix in ('Block', 'Blok', 'BLOCK', 'BLOK'):
            if clean_block.startswith(prefix):
                clean_block = clean_block[len(prefix):].strip()
                break
        self.block = clean_block or self.stage_id.name

        # Auto-fetch all matching units in this stage / block
        if self.project_id:
            domain = [
                ('project_id', '=', self.project_id.id),
                '|',
                ('stage_id', '=', self.stage_id.id),
                ('bpsp_block', '=', self.block),
            ]
            matching_tasks = self.env['project.task'].search(domain)
            self.task_ids = matching_tasks
            if matching_tasks and (self.spk_type == 'unit' or len(matching_tasks) == 1):
                self.task_id = matching_tasks[0]
                self.unit = matching_tasks[0].bpsp_unit
                self.unit_type = matching_tasks[0].bpsp_unit_type
                self.unit_type_id = matching_tasks[0].unit_type_id
            else:
                self.task_id = False
                self.unit = False
                self.unit_type = False
                self.unit_type_id = False

    @api.onchange('task_ids')
    def _onchange_task_ids(self):
        if self.task_ids:
            if not self.task_id or self.task_id not in self.task_ids:
                self.task_id = self.task_ids[0]
            stages = self.task_ids.mapped('stage_id')
            if len(stages) == 1 and stages[0] and not self.stage_id:
                self.stage_id = stages[0]
            blocks = set(filter(None, self.task_ids.mapped('bpsp_block')))
            if len(blocks) == 1 and not self.block:
                self.block = list(blocks)[0]
            types = self.task_ids.mapped('unit_type_id')
            if len(types) == 1 and types[0]:
                self.unit_type_id = types[0]
            if len(self.task_ids) == 1:
                self.unit = self.task_ids[0].bpsp_unit
                self.unit_type = self.task_ids[0].bpsp_unit_type
        else:
            self.task_id = False
            self.unit = False

    @api.onchange('task_id')
    def _onchange_task_id(self):
        task = self.task_id
        if not task:
            return
        if not self.task_ids or task not in self.task_ids:
            self.task_ids = [(4, task.id)]
        self.project_id = task.project_id
        if task.stage_id:
            self.stage_id = task.stage_id
        clean_block = task.stage_id.name or ''
        for prefix in ('Block', 'Blok', 'BLOCK', 'BLOK'):
            if clean_block.startswith(prefix):
                clean_block = clean_block[len(prefix):].strip()
                break
        self.block = task.bpsp_block or (clean_block or (task.stage_id.name if task.stage_id else self.block))
        self.unit = task.bpsp_unit
        self.unit_type = task.bpsp_unit_type
        self.unit_type_id = task.unit_type_id
        self.analytic_account_id = task.project_id.account_id
        self.location_name = task.project_id.name

    @api.onchange('discipline_id', 'discipline_line_ids', 'project_id', 'block', 'unit', 'spk_type')
    def _onchange_job_name(self):
        disciplines = self.discipline_line_ids.mapped('discipline_id') or self.discipline_id
        if disciplines and self.project_id and not self.job_name:
            disc_names = ', '.join(disciplines.mapped('name'))
            if self.spk_type == 'general':
                block_desc = ('Blok %s (Pool)' % self.block) if self.block else 'General Pool'
                parts = [disc_names, self.project_id.name, block_desc]
            else:
                parts = [disc_names, self.project_id.name]
                if self.block or self.unit:
                    parts.append('%s%s' % (self.block or '', self.unit or ''))
            self.job_name = 'Pekerjaan %s' % ' - '.join(filter(None, parts))

    @api.onchange('partner_id')
    def _onchange_partner_id(self):
        if self.partner_id and not self.partner_contact:
            self.partner_contact = self.partner_id.name

    @api.onchange('date_end')
    def _onchange_date_end(self):
        pass

    @api.constrains('spk_type', 'task_id')
    def _check_spk_type_task(self):
        for spk in self:
            if spk.spk_type == 'unit' and not spk.task_id:
                raise UserError(self.env._('Unit Task is required for a Unit SPK.'))

    @api.constrains('date_start', 'date_end', 'progress')
    def _check_dates_and_progress(self):
        for spk in self:
            if spk.date_start and spk.date_end and spk.date_end < spk.date_start:
                raise UserError(self.env._('Planned end date cannot be earlier than start date.'))
            if spk.progress < 0 or spk.progress > 100:
                raise UserError(self.env._('Progress percentage must be between 0 and 100.'))

    def _generate_bpsp_spk_number(self):
        """Generate SPK number dynamically according to company settings pattern."""
        self.ensure_one()
        is_general = self.spk_type == 'general'
        company = self.company_id or self.env.company

        if is_general:
            pattern = (company.bpsp_spk_general_name_pattern or 'SPK/{project}/{year}/{block}-POOL/{seq:03d}').strip()
        else:
            pattern = (company.bpsp_spk_name_pattern or 'SPK/{project}/{year}/{block}{unit}/{seq:03d}').strip()

        project_code = (self.project_id.bpsp_code or 'PRJ').strip().upper() if self.project_id else 'PRJ'
        issue_date = self.date_issued or fields.Date.context_today(self)
        year = issue_date.year
        month = issue_date.month

        if is_general:
            block = (self.block or 'GEN').replace(' ', '').upper()
            unit = ''
        else:
            block = (self.block or '').replace(' ', '')
            unit = (self.unit or '').replace(' ', '')

        match = re.search(r'\{seq(?::([0-9]+)?d)?\}', pattern)
        if match:
            prefix_tpl = pattern[:match.start()]
            suffix_tpl = pattern[match.end():]
        else:
            if is_general:
                prefix_tpl = 'SPK/{project}/{year}/{block}-POOL/'
            else:
                prefix_tpl = 'SPK/{project}/{year}/{block}{unit}/'
            suffix_tpl = ''

        format_kwargs = {
            'project': project_code,
            'year': year,
            'month': f"{month:02d}",
            'block': block,
            'unit': unit,
        }

        try:
            prefix = prefix_tpl.format(**format_kwargs)
        except Exception:
            if is_general:
                prefix = f"SPK/{project_code}/{year}/{block}-POOL/"
            else:
                prefix = f"SPK/{project_code}/{year}/{block}{unit}/"

        try:
            suffix = suffix_tpl.format(**format_kwargs)
        except Exception:
            suffix = ''

        domain = [
            ('name', '=like', prefix + '%' + suffix),
        ]
        if self.company_id:
            domain.append(('company_id', '=', self.company_id.id))
        matching_spks = self.env['construction.spk'].sudo().search(domain)
        max_seq = 0
        for other in matching_spks:
            if other.id == self.id:
                continue
            name = other.name or ''
            if name.startswith(prefix) and (not suffix or name.endswith(suffix)):
                middle = name[len(prefix):len(name) - len(suffix) if suffix else None]
                if middle.isdigit():
                    max_seq = max(max_seq, int(middle))

        next_seq = max_seq + 1

        try:
            return pattern.format(
                seq=next_seq,
                **format_kwargs,
            )
        except Exception:
            return f"{prefix}{next_seq:03d}{suffix}"

    def _assign_number(self):
        for spk in self.filtered(lambda record: not record.name or record.name in (self.env._('New'), self.env._('Baru'), 'New', 'Baru')):
            spk.name = spk._generate_bpsp_spk_number()

    def _get_or_create_subcontractor_user(self, partner):
        """Find or create an internal user for the subcontractor partner to assign to tasks."""
        if not partner:
            return False
        # 1. Existing internal active user
        internal_users = partner.user_ids.filtered(lambda u: not u.share and u.active)
        if internal_users:
            return internal_users[0]
        # 2. Existing portal user linked to partner -> ensure internal rights
        active_users = partner.user_ids.filtered(lambda u: u.active)
        if active_users:
            group_user = self.env.ref('base.group_user')
            active_users[0].sudo().write({'group_ids': [(4, group_user.id)]})
            return active_users[0]
        # 3. Check if user already exists by standard login
        login = partner.email or f"subcon.{partner.id}@bpsp.invalid"
        existing = self.env['res.users'].sudo().search([('login', '=', login)], limit=1)
        if existing:
            if existing.share:
                existing.write({'group_ids': [(4, self.env.ref('base.group_user').id)]})
            return existing
        # 4. Create internal user with base employee/internal group
        user_vals = {
            'name': partner.name,
            'login': login,
            'partner_id': partner.id,
            'group_ids': [(6, 0, [self.env.ref('base.group_user').id])],
            'active': True,
        }
        return self.env['res.users'].sudo().with_context(no_reset_password=True).create(user_vals)

    def _sync_tasks_subcontractor_and_deadline(self):
        """Auto-assign the subcontractor (as Task Assignee) and Planned End (as Task Deadline) to all units in the block."""
        import datetime
        for spk in self:
            tasks = spk.task_ids
            if not tasks and spk.task_id:
                tasks = spk.task_id
            if not tasks:
                continue

            task_vals = {}
            if spk.date_end:
                dt_deadline = datetime.datetime.combine(spk.date_end, datetime.time(23, 59, 59))
                task_vals['date_deadline'] = dt_deadline

            if spk.partner_id:
                task_vals['bpsp_subcontractor_id'] = spk.partner_id.id
                subcon_user = spk._get_or_create_subcontractor_user(spk.partner_id)
                if subcon_user:
                    task_vals['user_ids'] = [(4, subcon_user.id)]

            if task_vals:
                tasks.sudo().write(task_vals)

    def _check_spk_rab_limit(self, allow_redirect=True):
        """Ensure SPK Scope of Work amounts and Material quantities do not exceed the Project's Approved RAB."""
        SPKLine = self.env['construction.spk.line']
        SPKMaterial = self.env['construction.spk.material']
        addendum_action = self.env.ref('bpsp_custom.action_spk_addendum_wizard', raise_if_not_found=False)
        for spk in self:
            if not spk.project_id or not spk.project_id.rab_line_ids:
                continue

            rab_products = spk.project_id.rab_line_ids.mapped('product_id')
            for line in spk.line_ids:
                if not line.product_id:
                    raise ValidationError(self.env._(
                        "Scope of Work line '%(desc)s' must have a Product from the Project's Approved RAB.",
                        desc=line.name or '-',
                    ))
                if line.product_id not in rab_products:
                    raise ValidationError(self.env._(
                        "Product '%(product)s' is not in the Approved RAB of project '%(project)s'.\n\n"
                        "Please select an approved RAB product or add it via a Project Addendum first.",
                        product=line.product_id.display_name,
                        project=spk.project_id.name,
                    ))
            for mat in spk.material_ids:
                if mat.product_id and mat.product_id not in rab_products:
                    raise ValidationError(self.env._(
                        "Material '%(product)s' is not in the Approved RAB of project '%(project)s'.\n\n"
                        "Please select an approved RAB material or add it via a Project Addendum first.",
                        product=mat.product_id.display_name,
                        project=spk.project_id.name,
                    ))

            for rab_line in spk.project_id.rab_line_ids:
                product = rab_line.product_id

                # 1. Scope of Work (Budget Amount) check
                if rab_line.subtotal and rab_line.subtotal > 0:
                    current_lines = spk.line_ids.filtered(lambda l: l.product_id == product)
                    if current_lines:
                        current_amount = sum(current_lines.mapped('subtotal'))
                        other_domain = [
                            ('spk_id.project_id', '=', spk.project_id.id),
                            ('spk_id.state', 'in', ('confirmed', 'progress', 'done', 'closed')),
                            ('spk_id', '!=', spk.id),
                            ('product_id', '=', product.id),
                        ]
                        if spk.parent_spk_id:
                            other_domain.append(('spk_id', '!=', spk.parent_spk_id.id))
                        if spk.child_spk_ids:
                            other_domain.append(('spk_id', 'not in', spk.child_spk_ids.ids))

                        other_lines = SPKLine.search(other_domain).filtered(
                            lambda l: not (
                                l.spk_id.parent_spk_id
                                and l.spk_id.parent_spk_id.state in ('confirmed', 'progress', 'done', 'closed')
                            )
                        )
                        already_allocated = sum(other_lines.mapped('subtotal'))
                        remaining_budget = max(0.0, rab_line.subtotal - already_allocated)

                        if already_allocated + current_amount > rab_line.subtotal + 1e-6:
                            msg = self.env._(
                                "Approved RAB budget for '%(product)s' on project '%(project)s' is %(approved).2f "
                                "(Already Allocated: %(allocated).2f, Remaining: %(remaining).2f, Requested: %(requested).2f).\n\n"
                                "If you want to exceed this budget, you must create an Addendum to request more budget for this work."
                            ) % {
                                'product': product.display_name,
                                'project': spk.project_id.name,
                                'approved': rab_line.subtotal,
                                'allocated': already_allocated,
                                'remaining': remaining_budget,
                                'requested': current_amount,
                            }
                            if allow_redirect and spk.id and addendum_action:
                                raise RedirectWarning(
                                    msg,
                                    addendum_action.id,
                                    self.env._('Create Addendum'),
                                    {'default_spk_id': spk.id},
                                )
                            raise ValidationError(msg)

                # 2. Material Requirements (Quantity) check
                if rab_line.approved_qty and rab_line.approved_qty > 0:
                    current_mats = spk.material_ids.filtered(lambda m: m.product_id == product)
                    if current_mats:
                        target_uom = rab_line.uom_id or product.uom_id
                        current_qty = 0.0
                        for m in current_mats:
                            q = m.planned_qty or 0.0
                            if m.uom_id and target_uom and m.uom_id != target_uom:
                                try:
                                    q = m.uom_id._compute_quantity(q, target_uom)
                                except Exception:
                                    pass
                            current_qty += q

                        other_mat_domain = [
                            ('spk_id.project_id', '=', spk.project_id.id),
                            ('spk_id.state', 'in', ('confirmed', 'progress', 'done', 'closed')),
                            ('spk_id', '!=', spk.id),
                            ('product_id', '=', product.id),
                        ]
                        if spk.parent_spk_id:
                            other_mat_domain.append(('spk_id', '!=', spk.parent_spk_id.id))
                        if spk.child_spk_ids:
                            other_mat_domain.append(('spk_id', 'not in', spk.child_spk_ids.ids))

                        other_mats = SPKMaterial.search(other_mat_domain).filtered(
                            lambda m: not (
                                m.spk_id.parent_spk_id
                                and m.spk_id.parent_spk_id.state in ('confirmed', 'progress', 'done', 'closed')
                            )
                        )
                        already_qty = 0.0
                        for m in other_mats:
                            q = m.planned_qty or 0.0
                            if m.uom_id and target_uom and m.uom_id != target_uom:
                                try:
                                    q = m.uom_id._compute_quantity(q, target_uom)
                                except Exception:
                                    pass
                            already_qty += q

                        remaining_qty = max(0.0, rab_line.approved_qty - already_qty)
                        if already_qty + current_qty > rab_line.approved_qty + 1e-6:
                            msg = self.env._(
                                "Approved RAB quantity for material '%(product)s' on project '%(project)s' is %(approved)g %(uom)s "
                                "(Already Allocated: %(allocated)g, Remaining: %(remaining)g, Requested: %(requested)g).\n\n"
                                "If you want to exceed this quantity, you must create an Addendum to request more material for this work."
                            ) % {
                                'product': product.display_name,
                                'project': spk.project_id.name,
                                'approved': rab_line.approved_qty,
                                'uom': target_uom.name or '',
                                'allocated': already_qty,
                                'remaining': remaining_qty,
                                'requested': current_qty,
                            }
                            if allow_redirect and spk.id and addendum_action:
                                raise RedirectWarning(
                                    msg,
                                    addendum_action.id,
                                    self.env._('Create Addendum'),
                                    {'default_spk_id': spk.id},
                                )
                            raise ValidationError(msg)

    _APPROVAL_FLOW_STEPS = {
        'full_4': ['pm', 'gm', 'director', 'finance'],
        'pm_gm_dir': ['pm', 'gm', 'director'],
        'pm_dir': ['pm', 'director'],
        'pm_gm': ['pm', 'gm'],
        'pm_fin': ['pm', 'finance'],
    }

    def _get_approval_steps(self):
        self.ensure_one()
        return self._APPROVAL_FLOW_STEPS.get(
            self.approval_flow or 'full_4',
            ['pm', 'gm', 'director', 'finance'],
        )

    @api.depends(
        'approval_flow',
        'pm_signed_on',
        'gm_signed_on',
        'director_signed_on',
        'finance_signed_on',
    )
    def _compute_is_fully_signed(self):
        for spk in self:
            steps = spk._get_approval_steps()
            spk.is_fully_signed = all(bool(getattr(spk, f'{s}_signed_on')) for s in steps)

    def action_submit_for_approval(self):
        """Submit SPK into the configured sequential signature workflow."""
        for spk in self:
            if spk.state != 'draft':
                raise UserError(self.env._('Only Draft SPKs can be submitted for approval.'))
            if not spk.line_ids:
                raise UserError(self.env._('Please define scope of work before submitting the SPK for approval.'))
            spk._check_spk_rab_limit()
            spk._assign_number()
            steps = spk._get_approval_steps()
            spk.write({
                'state': 'pending_approval',
                'approval_step': steps[0],
            })
            spk.message_post(body=self.env._(
                'SPK submitted for %s-party sequential signature approval (Step 1: Project Manager).',
                len(steps),
            ))

    def action_open_sign_wizard(self):
        self.ensure_one()
        if self.state != 'pending_approval' or self.approval_step not in ('pm', 'gm', 'director', 'finance'):
            raise UserError(self.env._('This SPK is not currently awaiting an internal signature.'))
        self._check_signer_authorization(self.approval_step)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Sign & Approve SPK'),
            'res_model': 'spk.sign.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_spk_id': self.id,
                'default_approval_step': self.approval_step,
            },
        }

    def _check_signer_authorization(self, step):
        self.ensure_one()
        user = self.env.user
        is_admin = user.has_group('base.group_system')
        if step == 'pm':
            if not (is_admin or user == self.user_id or user.has_group('bpsp_custom.group_spk_creator')):
                raise UserError(self.env._('Only the Project Manager (or SPK Creator/Manager) can sign Step 1.'))
        elif step == 'gm':
            if self.gm_id:
                if not (is_admin or user == self.gm_id):
                    raise UserError(self.env._('Only the designated General Manager (%s) can sign Step 2.', self.gm_id.name))
            elif not (is_admin or user.has_group('bpsp_custom.group_spk_manager')):
                raise UserError(self.env._('Only an SPK Manager / General Manager can sign Step 2.'))
        elif step == 'director':
            if self.director_id:
                if not (is_admin or user == self.director_id):
                    raise UserError(self.env._('Only the designated Director (%s) can sign Step 3.', self.director_id.name))
            elif not (is_admin or user.has_group('bpsp_custom.group_spk_manager')):
                raise UserError(self.env._('Only an SPK Manager / Director can sign Step 3.'))
        elif step == 'finance':
            if self.finance_user_id:
                if not (is_admin or user == self.finance_user_id):
                    raise UserError(self.env._('Only the designated Finance Manager (%s) can sign Step 4.', self.finance_user_id.name))
            elif not (is_admin or user.has_group('account.group_account_user') or user.has_group('bpsp_custom.group_spk_manager')):
                raise UserError(self.env._('Only Finance or SPK Manager can sign Step 4.'))

    def _apply_internal_signature(self, step, signature_data):
        self.ensure_one()
        if self.state != 'pending_approval' or self.approval_step != step:
            raise UserError(self.env._('SPK is not awaiting signature for step %s.', step))
        self._check_signer_authorization(step)
        if not signature_data:
            raise UserError(self.env._('Please draw or provide a signature before approving.'))
        now = fields.Datetime.now()
        user = self.env.user
        steps = self._get_approval_steps()
        if step not in steps:
            raise UserError(self.env._('Step %s is not part of this SPK approval flow.', step))
        idx = steps.index(step)
        next_step = steps[idx + 1] if idx + 1 < len(steps) else 'done'

        step_labels = {
            'pm': 'Project Manager',
            'gm': 'General Manager',
            'director': 'Director',
            'finance': 'Finance Manager',
        }
        vals = {'approval_step': next_step}
        if step == 'pm':
            vals.update({'pm_signature': signature_data, 'pm_signed_by': user.id, 'pm_signed_on': now})
        elif step == 'gm':
            vals.update({'gm_signature': signature_data, 'gm_signed_by': user.id, 'gm_signed_on': now})
            if not self.gm_id:
                vals['gm_id'] = user.id
        elif step == 'director':
            vals.update({'director_signature': signature_data, 'director_signed_by': user.id, 'director_signed_on': now})
            if not self.director_id:
                vals['director_id'] = user.id
        elif step == 'finance':
            vals.update({'finance_signature': signature_data, 'finance_signed_by': user.id, 'finance_signed_on': now})
            if not self.finance_user_id:
                vals['finance_user_id'] = user.id
        self.sudo().write(vals)

        if next_step == 'done':
            self.sudo().message_post(body=self.env._(
                'Step %s signed & approved by %s: %s. All required signatures complete — SPK confirmed.',
                idx + 1, step_labels.get(step, step), user.name,
            ))
            self.sudo().with_context(bpsp_skip_sig_gate=True).action_confirm()
        else:
            self.sudo().message_post(body=self.env._(
                'Step %s signed & approved by %s: %s. Next: %s.',
                idx + 1, step_labels.get(step, step), user.name, step_labels.get(next_step, next_step),
            ))

    def action_confirm(self):
        for spk in self:
            if not spk.line_ids:
                raise UserError(self.env._('Please define scope of work before confirming the SPK.'))
            if (
                spk.bpsp_require_spk_4_signatures
                and not self.env.context.get('bpsp_skip_sig_gate')
                and not spk.is_fully_signed
            ):
                raise UserError(self.env._(
                    'All 4 sequential signatures (Project Manager, General Manager, Director, Finance Manager) '
                    'are required before confirming this SPK. Use "Submit for Approval" first.'
                ))
        self._check_spk_rab_limit()
        self._assign_number()
        self.write({'state': 'confirmed', 'approval_step': 'done'})
        self._sync_tasks_subcontractor_and_deadline()

    def action_progress(self):
        today = fields.Date.context_today(self)
        for spk in self:
            spk.write({
                'state': 'progress',
                'actual_start': spk.actual_start or today,
            })

    def action_done(self):
        today = fields.Date.context_today(self)
        for spk in self:
            pending_leftovers = spk.material_ids.filtered(
                lambda m: m.leftover_qty > 0 and m.leftover_disposition == 'pending'
            )
            if pending_leftovers:
                details = ', '.join(f"{m.product_id.name} (leftover {m.leftover_qty:g})" for m in pending_leftovers)
                raise UserError(self.env._(
                    "Cannot complete SPK '%(spk)s'. Leftover materials exceeding tolerance policy "
                    "remain unresolved (%(details)s). Please resolve leftover materials first."
                ) % {'spk': spk.name or '', 'details': details})
            spk.write({
                'state': 'done',
                'actual_end': spk.actual_end or today,
                'progress': 100,
            })

    @api.depends('partner_id', 'partner_id.is_company')
    def _compute_partner_tax_type(self):
        for spk in self:
            if spk.partner_id:
                spk.partner_tax_type = 'company' if spk.partner_id.is_company else 'person'
            elif not spk.partner_tax_type:
                spk.partner_tax_type = 'person'

    @api.depends('partner_tax_type')
    def _compute_tax_status(self):
        for spk in self:
            if spk.partner_tax_type == 'company':
                spk.tax_status = 'PPh - Pajak ditanggung pemberi kerja sebesar 2.65%'
            else:
                spk.tax_status = 'PPh - Pajak ditanggung penerima kerja sebesar 2%'

    @api.depends('state', 'date_end')
    def _compute_can_mark_done(self):
        today = fields.Date.context_today(self)
        for spk in self:
            if spk.state != 'progress':
                spk.can_mark_done = False
            elif not spk.date_end:
                spk.can_mark_done = True
            else:
                spk.can_mark_done = today >= (spk.date_end - datetime.timedelta(days=7))

    @api.model
    def _cron_auto_complete_spk_at_planned_end(self):
        """Auto-complete in-progress SPKs whose Planned End date has arrived."""
        today = fields.Date.context_today(self)
        spks = self.search([
            ('state', '=', 'progress'),
            ('date_end', '<=', today),
        ])
        for spk in spks:
            try:
                spk.action_done()
                spk.message_post(body=self.env._(
                    'SPK automatically marked Done because Planned End (%s) has been reached.',
                    spk.date_end,
                ))
            except UserError as err:
                spk.message_post(body=self.env._(
                    'Auto-Done skipped at Planned End (%s): %s',
                    spk.date_end, str(err),
                ))

    def action_close(self):
        self.write({'state': 'closed'})

    def action_draft(self):
        to_reset = self.filtered(lambda spk: spk.state in ('pending_approval', 'confirmed'))
        to_reset.write({
            'state': 'draft',
            'approval_step': 'draft',
            'pm_signature': False,
            'pm_signed_by': False,
            'pm_signed_on': False,
            'gm_signature': False,
            'gm_signed_by': False,
            'gm_signed_on': False,
            'director_signature': False,
            'director_signed_by': False,
            'director_signed_on': False,
            'finance_signature': False,
            'finance_signed_by': False,
            'finance_signed_on': False,
        })

    def action_open_bom_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Load Materials from BoM'),
            'res_model': 'spk.bom.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_spk_id': self.id},
        }

    def action_open_breakdown_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Break down to Units'),
            'res_model': 'spk.breakdown.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {
                'default_spk_id': self.id,
                'default_block': self.block,
            },
        }

    def action_view_child_spks(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Unit SPKs (%s)') % (self.name or ''),
            'res_model': 'construction.spk',
            'view_mode': 'list,kanban,form',
            'domain': [('parent_spk_id', '=', self.id)],
            'context': {
                'default_parent_spk_id': self.id,
                'default_project_id': self.project_id.id,
                'default_discipline_id': self.discipline_id.id,
                'default_partner_id': self.partner_id.id,
            },
        }

    def action_open_addendum_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Create SPK Addendum'),
            'res_model': 'spk.addendum.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_spk_id': self.id},
        }

    def action_view_addenda(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Addenda'),
            'res_model': 'construction.spk.addendum',
            'view_mode': 'list,form',
            'domain': [('spk_id', '=', self.id)],
            'context': {'default_spk_id': self.id},
        }

    def action_issue_materials(self):
        """Create an internal transfer from main stock to the SPK site location."""
        self.ensure_one()
        materials = self.material_ids.filtered(lambda line: line.qty_to_transfer > 0)
        if not materials:
            raise UserError(self.env._(
                'No quantity to transfer. Positive balance means materials are not yet consumed. '
                'Negative balance means consumption exceeds delivery: increase Used Qty, then transfer again.'
            ))
        for line in materials:
            target_demand = line.net_delivered_qty + line.qty_to_transfer
            if line.tolerance_percent is not None and line.planned_qty > 0 and target_demand > line.max_allowed_qty:
                uom_name = line.uom_id.name or line.product_id.uom_id.name or ''
                raise UserError(self.env._(
                    "Material request for '%(product)s' of %(demand)g %(uom)s exceeds tolerance policy %(tol)g%% "
                    "(maximum allowed: %(max_qty)g %(uom)s) from planned (%(planned)g %(uom)s) on SPK %(spk)s!\n\n"
                    "Please submit an SPK Addendum if additional material is required beyond project tolerance."
                ) % {
                    'product': line.product_id.display_name,
                    'demand': target_demand,
                    'uom': uom_name,
                    'tol': line.tolerance_percent,
                    'max_qty': line.max_allowed_qty,
                    'planned': line.planned_qty,
                    'spk': self.name or '',
                })
        warehouse = self.env.ref('stock.warehouse0', raise_if_not_found=False)
        if not warehouse:
            raise UserError(self.env._('Main warehouse not found.'))
        site = self.site_location_id or self.project_id.site_location_id
        if not site:
            site = self.env['stock.location'].search([
                ('name', 'ilike', self.project_id.name or ''),
                ('usage', '=', 'internal'),
            ], limit=1)
        if not site:
            site = self.env.ref('bpsp_custom.stock_location_site', raise_if_not_found=False)
        if not site:
            raise UserError(self.env._('Please select a site location on the SPK before transferring materials.'))
        req_seq = len(self.picking_ids.filtered(lambda p: p.picking_category == 'issue')) + 1
        clean_name = (self.name or 'DRAFT').replace(' ', '')
        requisition_ref = f"REQ/{clean_name}/{req_seq:02d}"

        picking = self.env['stock.picking'].create({
            'picking_type_id': warehouse.int_type_id.id,
            'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': site.id,
            'origin': self.name,
            'company_id': self.company_id.id,
            'spk_id': self.id,
            'picking_category': 'issue',
            'requisition_ref': requisition_ref,
            'move_ids': [(0, 0, {
                'description_picking': '%s - %s' % (self.name, line.product_id.display_name),
                'product_id': line.product_id.id,
                'product_uom_qty': line.qty_to_transfer,
                'spk_material_id': line.id,
                'product_uom': (line.uom_id or line.product_id.uom_id).id,
                'location_id': warehouse.lot_stock_id.id,
                'location_dest_id': site.id,
                'company_id': self.company_id.id,
            }) for line in materials],
        })
        picking.action_confirm()
        for line, move in zip(materials, picking.move_ids):
            line.move_id = move.id

        self.message_post(
            body=Markup(
                '<b>Surat Permintaan Material Issued:</b> Ref: <b>%s</b> &bull; Transfer: <b>%s</b>'
            ) % (requisition_ref, picking.name or '')
        )
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Transfer Material SPK'),
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': picking.id,
        }

    def action_open_leftover_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Handle Leftover / Return Materials'),
            'res_model': 'spk.material.return.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_spk_id': self.id},
        }

    def action_print_material_requisition(self):
        self.ensure_one()
        return self.env.ref('bpsp_custom.action_report_material_requisition').report_action(self)

    def action_print_spk(self):
        self.ensure_one()
        return self.env.ref('bpsp_custom.action_report_spk_agreement').report_action(self)

    def action_print_rab(self):
        self.ensure_one()
        return self.env.ref('bpsp_custom.action_report_spk_rab').report_action(self)

    def action_view_pickings(self):
        self.ensure_one()
        pickings = self.picking_ids | (self.material_ids.move_id | self.material_ids.move_ids).picking_id
        action = {
            'type': 'ir.actions.act_window',
            'name': self.env._('Transfers (%s)') % (self.name or ''),
            'res_model': 'stock.picking',
            'view_mode': 'list,form',
            'domain': [('id', 'in', pickings.ids)],
            'context': {
                'default_spk_id': self.id,
                'default_project_id': self.project_id.id,
                'default_task_id': self.task_id.id,
            },
        }
        if len(pickings) == 1:
            action.update({'view_mode': 'form', 'res_id': pickings.id})
        return action

    def action_create_rfq(self):
        """Open a draft RFQ pre-filled from this confirmed SPK's Material Requirements."""
        self.ensure_one()
        if self.state not in ('confirmed', 'progress'):
            raise UserError(self.env._('RFQs can only be created from a Confirmed or In-Progress SPK.'))
        mat_lines = self.material_ids.filtered(lambda m: m.product_id and m.planned_qty > 0)
        if not mat_lines:
            raise UserError(self.env._('Please add Material Requirements with Planned Qty before creating an RFQ.'))

        order_lines = []
        default_vendor = False
        for mat in mat_lines:
            if not default_vendor and mat.product_id.seller_ids:
                default_vendor = mat.product_id.seller_ids[0].partner_id
            uom = mat.uom_id or mat.product_id.uom_id
            order_lines.append((0, 0, {
                'product_id': mat.product_id.id,
                'product_qty': mat.planned_qty,
                'product_uom_id': uom.id,
            }))

        ctx = {
            'default_project_id': self.project_id.id,
            'default_spk_id': self.id,
            'default_origin': self.name,
            'default_order_line': order_lines,
        }
        if default_vendor:
            ctx['default_partner_id'] = default_vendor.id

        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Create RFQ from SPK'),
            'res_model': 'purchase.order',
            'view_mode': 'form',
            'target': 'current',
            'context': ctx,
        }

    def action_view_purchases(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('RFQs / Purchase Orders'),
            'res_model': 'purchase.order',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.purchase_ids.ids)],
            'context': {'default_spk_id': self.id, 'default_project_id': self.project_id.id},
        }

    def _format_date_id(self, dt):
        """Format a date/datetime using Indonesian month names."""
        if not dt:
            return ''
        months = [
            '', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
            'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember',
        ]
        return f"{dt.day} {months[dt.month]} {dt.year}"


class ConstructionSpkUnitSummary(models.Model):
    _name = 'construction.spk.unit.summary'
    _description = 'SPK Housing Units by Type Summary'
    _order = 'spk_id, unit_type_name'

    spk_id = fields.Many2one('construction.spk', string='SPK', ondelete='cascade', required=True)
    unit_type_id = fields.Many2one('project.unit.type', string='Unit Type')
    unit_type_name = fields.Char(string='Unit Type Name', required=True)
    unit_count = fields.Integer(string='Number of Units', required=True, default=1)
    unit_names = fields.Char(string='Housing Units Included')


class ConstructionSpkDiscipline(models.Model):
    _name = 'construction.spk.discipline'
    _description = 'SPK Work Discipline Line'
    _order = 'sequence, id'

    spk_id = fields.Many2one('construction.spk', string='SPK', required=True, ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    discipline_id = fields.Many2one('construction.discipline', string='Work Discipline', required=True)
    notes = fields.Char(string='Notes')

    _spk_discipline_uniq = models.Constraint(
        'unique(spk_id, discipline_id)',
        'Work Discipline must be unique per SPK.',
    )


class ConstructionSpkRabSummary(models.Model):
    _name = 'construction.spk.rab.summary'
    _description = 'SPK RAB vs Actual Summary'
    _order = 'line_type, id'

    spk_id = fields.Many2one('construction.spk', string='SPK', ondelete='cascade', required=True)
    project_id = fields.Many2one('project.project', related='spk_id.project_id', store=True, string='Project')
    product_id = fields.Many2one('product.product', string='Product / Material', required=True)
    line_type = fields.Selection([
        ('scope', 'Scope of Work'),
        ('material', 'Material'),
    ], string='Category', required=True)
    rab_qty = fields.Float(string='RAB Qty', digits='Product Unit')
    spk_qty = fields.Float(string='SPK Qty', digits='Product Unit')
    left_qty = fields.Float(string='Left RAB Qty', digits='Product Unit')
    actual_qty = fields.Float(string='Actual Consumed Qty', digits='Product Unit')
    actual_variance_qty = fields.Float(string='SPK vs Consumed Variance', digits='Product Unit')
    rab_amount = fields.Monetary(string='RAB Budget', currency_field='currency_id')
    spk_amount = fields.Monetary(string='SPK Amount', currency_field='currency_id')
    left_amount = fields.Monetary(string='Left Budget', currency_field='currency_id')
    currency_id = fields.Many2one(related='spk_id.currency_id')
