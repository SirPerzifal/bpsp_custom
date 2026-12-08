from functools import partial

from odoo import _, api, fields, models
from odoo.exceptions import AccessError


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    discipline_id = fields.Many2one(
        'construction.discipline',
        string='Work Discipline',
        index=True,
        help='Work discipline associated with this product (used to filter and auto-select products on SPK Scope of Work).',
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
        return super().create(vals_list)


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
        return super().create(vals_list)
