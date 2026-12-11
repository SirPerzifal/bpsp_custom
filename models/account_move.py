from lxml import etree

from odoo import api, models
from odoo.exceptions import AccessError


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model
    def _is_bpsp_create_only_bill_user(self):
        if self.env.su or self.env.is_superuser() or self.env.is_admin():
            return False
        user = self.env.user
        return (
            user.has_group('bpsp_custom.group_admin_project')
            and not user.has_group('account.group_account_invoice')
            and not user.has_group('account.group_account_user')
        )

    @api.model
    @api.readonly
    def get_views(self, views, options=None):
        res = super().get_views(views, options=options)
        if self._is_bpsp_create_only_bill_user():
            views_dict = res.get('views') or {}
            for vtype in ('form', 'list', 'kanban'):
                vinfo = views_dict.get(vtype)
                if not vinfo or not vinfo.get('arch'):
                    continue
                try:
                    root = etree.fromstring(vinfo['arch'].encode('utf-8'))
                    root.set('edit', '0')
                    vinfo['arch'] = etree.tostring(root, encoding='unicode')
                except etree.XMLSyntaxError:
                    pass
        return res

    @api.model_create_multi
    def create(self, vals_list):
        if self._is_bpsp_create_only_bill_user():
            default_type = self.env.context.get('default_move_type', 'entry')
            for vals in vals_list:
                mtype = vals.get('move_type') or default_type
                if mtype not in ('in_invoice', 'in_refund'):
                    raise AccessError(self.env._('Admin Project can only create Vendor Bills.'))
            res = super(AccountMove, self.with_context(_bpsp_creating_bill=True)).create(vals_list)
            return res.with_context(_bpsp_creating_bill=False)
        return super().create(vals_list)

    def write(self, vals):
        if self._is_bpsp_create_only_bill_user() and not self.env.context.get('_bpsp_creating_bill'):
            raise AccessError(self.env._('Admin Project can only create Vendor Bills and cannot edit existing Bills.'))
        return super().write(vals)


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    def write(self, vals):
        if self.env['account.move']._is_bpsp_create_only_bill_user() and not self.env.context.get('_bpsp_creating_bill'):
            raise AccessError(self.env._('Admin Project can only create Vendor Bills and cannot edit existing Bills.'))
        return super().write(vals)
