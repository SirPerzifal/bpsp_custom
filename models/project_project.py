from odoo import api, fields, models
from odoo.exceptions import RedirectWarning, ValidationError


class ProjectProject(models.Model):
    _inherit = 'project.project'

    bpsp_code = fields.Char(
        string='Project Code',
        help='Short project code for SPK and PO numbering. E.g. AT generates PO/AT/2026/00001.',
    )
    bpsp_material_tolerance_percent = fields.Float(
        string='Material Tolerance (%)',
        default=0.0,
        help='Allowed leftover / variance percent for material issue on this project. If 0, the company-wide setting is used.',
    )
    site_location_id = fields.Many2one(
        'stock.location',
        string='Site Location',
        domain="[('usage', '=', 'internal')]",
        copy=False,
        help='Dedicated internal stock location for this project (auto-created on project creation).',
    )
    rab_line_ids = fields.One2many(
        'project.rab.line',
        'project_id',
        string='Approved RAB Lines',
        copy=True,
    )
    spk_addendum_ids = fields.One2many(
        'construction.spk.addendum',
        'project_id',
        string='SPK Addenda',
        copy=False,
    )
    spk_ids = fields.One2many(
        'construction.spk',
        'project_id',
        string='SPKs',
    )
    is_started = fields.Boolean(
        string='Project Started',
        compute='_compute_is_started',
        store=True,
        help='Automatically marked True once at least one SPK in this project has started.',
    )
    actual_start_date = fields.Date(
        string='Actual Start Date',
        compute='_compute_is_started',
        store=True,
    )
    spk_addendum_count = fields.Integer(
        string='SPK Addenda Count',
        compute='_compute_spk_addendum_count',
    )

    @api.model_create_multi
    def create(self, vals_list):
        projects = super().create(vals_list)
        projects._ensure_site_location()
        return projects

    def _ensure_site_location(self):
        Location = self.env['stock.location'].sudo()
        for project in self:
            if project.site_location_id or not project.name:
                continue
            company = project.company_id or self.env.company
            domain = [
                ('name', '=', project.name),
                ('usage', '=', 'internal'),
                ('location_id', '=', False),
                ('company_id', 'in', [company.id, False]),
            ]
            loc = Location.search(domain, limit=1)
            if not loc:
                loc = Location.create({
                    'name': project.name,
                    'usage': 'internal',
                    'location_id': False,
                    'is_site_location': True,
                    'company_id': company.id,
                })
            elif not loc.is_site_location:
                loc.is_site_location = True
            project.site_location_id = loc.id

    @api.depends('spk_ids.state', 'spk_ids.actual_start')
    def _compute_is_started(self):
        for project in self:
            started_spks = project.spk_ids.filtered(lambda s: s.state in ('progress', 'done', 'closed'))
            project.is_started = bool(started_spks)
            start_dates = [s.actual_start for s in started_spks if s.actual_start]
            project.actual_start_date = min(start_dates) if start_dates else False

    @api.depends('spk_addendum_ids')
    def _compute_spk_addendum_count(self):
        for project in self:
            project.spk_addendum_count = len(project.spk_addendum_ids)

    def write(self, vals):
        if not self.env.context.get('bypass_addendum_lock'):
            protected = {'rab_line_ids', 'date_start', 'date', 'bpsp_material_tolerance_percent'}
            if protected.intersection(vals.keys()):
                started_projects = self.filtered('is_started')
                if started_projects:
                    proj = started_projects[0]
                    action = self.env.ref('bpsp_custom.action_project_addendum_wizard', raise_if_not_found=False)
                    msg = self.env._(
                        "Project '%(project)s' has already started.\n"
                        "Approved RAB, Planned Dates, and Material Tolerance cannot be modified directly.\n\n"
                        "Please create a Project Addendum to request changes."
                    ) % {'project': proj.name}
                    if action:
                        raise RedirectWarning(
                            msg,
                            action.id,
                            self.env._('Create Project Addendum'),
                            {'default_project_id': proj.id},
                        )
                    raise ValidationError(msg)
        return super().write(vals)

    def action_open_project_addendum_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Create Project Addendum'),
            'res_model': 'project.addendum.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_project_id': self.id},
        }

    def action_view_spk_addenda(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('SPK Addenda'),
            'res_model': 'construction.spk.addendum',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }
