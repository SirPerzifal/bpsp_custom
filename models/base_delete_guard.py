from lxml import etree

from odoo import api, models
from odoo.exceptions import AccessError


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    @api.readonly
    def get_views(self, views, options=None):
        """Hide the root Delete action on form/list/kanban views unless user has Allow Delete."""
        res = super().get_views(views, options=options)
        if not self.env.is_superuser() and not self.env.user.has_group('bpsp_custom.group_allow_delete'):
            views_dict = res.get('views') or {}
            for vtype in ('form', 'list', 'kanban'):
                vinfo = views_dict.get(vtype)
                if not vinfo or not vinfo.get('arch'):
                    continue
                try:
                    root = etree.fromstring(vinfo['arch'].encode('utf-8'))
                    root.set('delete', '0')
                    vinfo['arch'] = etree.tostring(root, encoding='unicode')
                except etree.XMLSyntaxError:
                    pass
        return res


class BpspNoDeleteMixin(models.AbstractModel):
    _name = 'bpsp.no.delete.mixin'
    _description = 'Restrict unlink to Allow Delete group'

    def unlink(self):
        if not self.env.su and not self.env.user.has_group('bpsp_custom.group_allow_delete'):
            raise AccessError(self.env._(
                'Deleting records is disabled. Please archive the record instead or contact an Administrator.'
            ))
        return super().unlink()


for _model_name in (
    'project.project',
    'project.task',
    'construction.spk',
    'purchase.order',
    'stock.picking',
    'account.move',
    'res.partner',
    'product.template',
    'product.product',
):
    type(
        f'BpspNoDelete_{_model_name.replace(".", "_")}',
        (models.Model,),
        {
            '_name': _model_name,
            '_inherit': [_model_name, 'bpsp.no.delete.mixin'],
            '__module__': __name__,
        },
    )
