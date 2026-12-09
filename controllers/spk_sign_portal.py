from odoo import http
from odoo.exceptions import UserError
from odoo.http import request
from odoo.tools import consteq


class SpkSignPortalController(http.Controller):

    def _get_verified_spk(self, spk_id, access_token):
        spk = request.env['construction.spk'].sudo().browse(spk_id)
        if not spk.exists() or not access_token or not spk.access_token:
            return None
        if not consteq(spk.access_token, access_token):
            return None
        return spk

    @http.route('/spk/sign/<int:spk_id>', type='http', auth='public', website=False)
    def spk_sign_page(self, spk_id, access_token=None, **kwargs):
        spk = self._get_verified_spk(spk_id, access_token)
        if not spk:
            return request.render('bpsp_custom.spk_sign_portal_invalid', {})
        return request.render('bpsp_custom.spk_sign_portal_page', {
            'spk': spk,
            'access_token': access_token,
            'already_signed': bool(spk.vendor_signed_on or spk.vendor_signed_scan or spk.state != 'pending_approval' or spk.approval_step != 'vendor'),
            'error_msg': kwargs.get('error_msg'),
            'signed_ok': kwargs.get('signed_ok'),
        })

    @http.route('/spk/sign/<int:spk_id>/submit', type='http', auth='public', methods=['POST'], csrf=True)
    def spk_sign_submit(self, spk_id, access_token=None, signed_name=None, signature_data=None, **kwargs):
        spk = self._get_verified_spk(spk_id, access_token)
        if not spk:
            return request.render('bpsp_custom.spk_sign_portal_invalid', {})

        sig = (signature_data or '').strip()
        if ',' in sig:
            sig = sig.split(',', 1)[1]

        try:
            ip_addr = request.httprequest.remote_addr
            spk._apply_vendor_signature(sig, (signed_name or '').strip(), ip_addr=ip_addr)
        except UserError as exc:
            return request.render('bpsp_custom.spk_sign_portal_page', {
                'spk': spk,
                'access_token': access_token,
                'already_signed': False,
                'error_msg': str(exc),
                'signed_ok': False,
            })

        return request.render('bpsp_custom.spk_sign_portal_page', {
            'spk': spk,
            'access_token': access_token,
            'already_signed': True,
            'error_msg': False,
            'signed_ok': True,
        })
