from functools import partial

from odoo import Command, _, api, fields, models
from odoo.exceptions import AccessError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    discipline_id = fields.Many2one(
        'construction.discipline',
        string='Work Discipline',
        index=True,
        help='Primary work discipline associated with this product.',
    )
    discipline_ids = fields.Many2many(
        'construction.discipline',
        'product_template_construction_discipline_rel',
        'product_tmpl_id',
        'discipline_id',
        string='Work Disciplines',
        help='Work disciplines associated with this product (used to filter and auto-select products on SPK Scope of Work).',
    )

    def _can_create_bpsp_product(self):
        return (
            self.env.su
            or self.env.is_admin()
            or self.env.user.has_group('bpsp_custom.group_admin_project')
        )

    def _check_access(self, operation: str):
        if operation == 'create' and not self._can_create_bpsp_product():
            return self, partial(
                AccessError,
                _("Hanya Admin Project yang berhak membuat master produk baru."),
            )
        return super()._check_access(operation)

    @api.model_create_multi
    def create(self, vals_list):
        if not self._can_create_bpsp_product():
            raise AccessError(_("Hanya Admin Project yang berhak membuat master produk baru."))
        for vals in vals_list:
            if vals.get('discipline_id') and 'discipline_ids' not in vals:
                vals['discipline_ids'] = [Command.link(vals['discipline_id'])]
        records = super().create(vals_list)
        for rec in records:
            if rec.discipline_ids and not rec.discipline_id:
                rec.discipline_id = rec.discipline_ids[0]
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'discipline_id' in vals and 'discipline_ids' not in vals:
            for rec in self:
                if rec.discipline_id and rec.discipline_id not in rec.discipline_ids:
                    rec.discipline_ids = [Command.link(rec.discipline_id.id)]
        elif 'discipline_ids' in vals and 'discipline_id' not in vals:
            for rec in self:
                rec.discipline_id = rec.discipline_ids[:1]
        return res


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _can_create_bpsp_product(self):
        return (
            self.env.su
            or self.env.is_admin()
            or self.env.user.has_group('bpsp_custom.group_admin_project')
        )

    def _check_access(self, operation: str):
        if operation == 'create' and not self._can_create_bpsp_product():
            return self, partial(
                AccessError,
                _("Hanya Admin Project yang berhak membuat master produk baru."),
            )
        return super()._check_access(operation)

    @api.model_create_multi
    def create(self, vals_list):
        if not self._can_create_bpsp_product():
            raise AccessError(_("Hanya Admin Project yang berhak membuat master produk baru."))
        for vals in vals_list:
            if vals.get('discipline_id') and 'discipline_ids' not in vals:
                vals['discipline_ids'] = [Command.link(vals['discipline_id'])]
        records = super().create(vals_list)
        for rec in records:
            if rec.discipline_ids and not rec.discipline_id:
                rec.discipline_id = rec.discipline_ids[0]
        return records

    def write(self, vals):
        res = super().write(vals)
        if 'discipline_id' in vals and 'discipline_ids' not in vals:
            for rec in self:
                if rec.discipline_id and rec.discipline_id not in rec.discipline_ids:
                    rec.discipline_ids = [Command.link(rec.discipline_id.id)]
        elif 'discipline_ids' in vals and 'discipline_id' not in vals:
            for rec in self:
                rec.discipline_id = rec.discipline_ids[:1]
        return res
