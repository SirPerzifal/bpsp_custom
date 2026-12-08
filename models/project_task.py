import re
from odoo import api, fields, models


class ProjectTask(models.Model):
    _inherit = 'project.task'

    bpsp_block = fields.Char(
        string='Block',
        compute='_compute_bpsp_block',
        store=True,
        readonly=False,
    )
    bpsp_unit = fields.Char(string='Unit Number')
    unit_type_id = fields.Many2one('project.unit.type', string='Unit Type')
    bpsp_subcontractor_id = fields.Many2one('res.partner', string='Subcontractor', tracking=True)
    bpsp_unit_type = fields.Selection(
        [('a', 'Type A'), ('b', 'Type B'), ('c', 'Type C')],
        string='Unit Type (Legacy)',
    )
    spk_ids = fields.Many2many(
        'construction.spk',
        'construction_spk_project_task_rel',
        'task_id',
        'spk_id',
        string='Work Orders (SPK)',
    )
    spk_count = fields.Integer(compute='_compute_spk_progress')
    spk_progress = fields.Float(string='SPK Progress (%)', compute='_compute_spk_progress')

    @staticmethod
    def _clean_block_name(stage_name):
        if not stage_name:
            return ''
        clean = re.sub(r'^(?:block|blok|blcok|stage|tahap)\s*', '', str(stage_name), flags=re.IGNORECASE).strip()
        return clean or stage_name

    @staticmethod
    def _extract_unit_number(name):
        if not name:
            return False
        m = re.search(r'(\d+)\s*$', str(name).strip())
        return m.group(1) if m else False

    @api.depends('stage_id')
    def _compute_bpsp_block(self):
        for task in self:
            if task.stage_id:
                task.bpsp_block = self._clean_block_name(task.stage_id.name)
            elif not task.bpsp_block:
                task.bpsp_block = False

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        stage_id = res.get('stage_id') or self.env.context.get('default_stage_id')
        if stage_id:
            stage = self.env['project.task.type'].browse(stage_id)
            if 'bpsp_block' in fields_list and not res.get('bpsp_block'):
                res['bpsp_block'] = self._clean_block_name(stage.name)
        return res

    @api.onchange('stage_id')
    def _onchange_stage_id_bpsp_block(self):
        if self.stage_id:
            self.bpsp_block = self._clean_block_name(self.stage_id.name)

    @api.onchange('unit_type_id')
    def _onchange_unit_type_id(self):
        if self.unit_type_id:
            name_lower = (self.unit_type_id.name or '').lower()
            code_lower = (self.unit_type_id.code or '').lower()
            if 'a' in code_lower or 'type a' in name_lower:
                self.bpsp_unit_type = 'a'
            elif 'b' in code_lower or 'type b' in name_lower:
                self.bpsp_unit_type = 'b'
            elif 'c' in code_lower or 'type c' in name_lower:
                self.bpsp_unit_type = 'c'

    @api.onchange('bpsp_unit_type')
    def _onchange_bpsp_unit_type(self):
        if self.bpsp_unit_type and not self.unit_type_id:
            type_rec = self.env['project.unit.type'].search([
                '|', ('code', '=ilike', self.bpsp_unit_type),
                ('name', '=ilike', f"%Type {self.bpsp_unit_type.upper()}%")
            ], limit=1)
            if type_rec:
                self.unit_type_id = type_rec

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            stage_id = vals.get('stage_id') or self.env.context.get('default_stage_id')
            if stage_id and not vals.get('bpsp_block'):
                stage = self.env['project.task.type'].browse(stage_id)
                vals['bpsp_block'] = self._clean_block_name(stage.name)

            name = vals.get('name') or vals.get('display_name')
            if name and not vals.get('bpsp_unit'):
                unit_num = self._extract_unit_number(name)
                if unit_num:
                    vals['bpsp_unit'] = unit_num

            if vals.get('bpsp_unit_type') and not vals.get('unit_type_id'):
                type_rec = self.env['project.unit.type'].search([
                    '|', ('code', '=ilike', vals['bpsp_unit_type']),
                    ('name', '=ilike', f"%Type {vals['bpsp_unit_type'].upper()}%")
                ], limit=1)
                if type_rec:
                    vals['unit_type_id'] = type_rec.id
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('stage_id') and not vals.get('bpsp_block'):
            stage = self.env['project.task.type'].browse(vals['stage_id'])
            vals = dict(vals, bpsp_block=self._clean_block_name(stage.name))

        name = vals.get('name') or vals.get('display_name')
        if name and not vals.get('bpsp_unit'):
            unit_num = self._extract_unit_number(name)
            if unit_num:
                for task in self:
                    if not task.bpsp_unit:
                        vals = dict(vals, bpsp_unit=unit_num)
                        break
        return super().write(vals)

    @api.depends('spk_ids.progress', 'spk_ids.state')
    def _compute_spk_progress(self):
        for task in self:
            spks = task.spk_ids
            task.spk_count = len(spks)
            task.spk_progress = sum(spks.mapped('progress')) / len(spks) if spks else 0.0

    def action_view_spk(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('bpsp_custom.action_construction_spk')
        action['domain'] = ['|', ('task_id', '=', self.id), ('task_ids', 'in', [self.id])]
        action['context'] = {
            'default_task_id': self.id,
            'default_task_ids': [(6, 0, [self.id])],
            'default_stage_id': self.stage_id.id if self.stage_id else False,
            'default_project_id': self.project_id.id,
            'default_block': self.bpsp_block,
            'default_unit': self.bpsp_unit,
            'default_unit_type': self.bpsp_unit_type,
            'default_unit_type_id': self.unit_type_id.id if self.unit_type_id else False,
        }
        if self.spk_count == 1:
            action['view_mode'] = 'form'
            action['res_id'] = self.spk_ids.id
            action['views'] = [(False, 'form')]
        return action
