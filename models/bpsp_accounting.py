import calendar
import logging
import textwrap
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

ROMAN_MONTHS = ['I', 'II', 'III', 'IV', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI', 'XII']
ID_MONTHS = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli',
             'Agustus', 'September', 'Oktober', 'November', 'Desember']

INVOICE_TAX_PERCENT = 2.0  # fixed "Pajak (2%)" on the invoice printout

DEFAULT_OPENING = (
    'Sehubungan dengan pelaksanaan pekerjaan berdasarkan Surat Perintah Kerja (SPK) '
    'serta Berita Acara Pemeriksaan Pekerjaan (Opname Lapangan) yang telah disusun, '
    'bersama ini kami mengajukan tagihan pembayaran progres pekerjaan dengan rincian '
    'sebagai berikut:'
)
DEFAULT_CLOSING = (
    'Demikian surat pengajuan ini kami sampaikan, atas perhatiannya kami ucapkan terima kasih.'
)


def bpsp_round_idr(value):
    """Round IDR amount to integer using half-up (>= .5 up, < .5 down)."""
    return int(Decimal(str(value or 0.0)).quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def bpsp_fmt_amount(value):
    """Indonesian number format without decimals: 13355734 -> 13.355.734"""
    return '{:,}'.format(bpsp_round_idr(value)).replace(',', '.')


def bpsp_fmt_qty(value):
    """Quantity: drop trailing zeros, Indonesian decimal comma: 40.05 -> 40,05"""
    txt = ('%.4f' % (value or 0.0)).rstrip('0').rstrip('.')
    int_part, _, dec = txt.partition('.')
    int_part = '{:,}'.format(int(int_part)).replace(',', '.') if int_part.lstrip('-').isdigit() else int_part
    return int_part + (',' + dec if dec else '')


def bpsp_fmt_date(value):
    if not value:
        return ''
    return '%02d %s %s' % (value.day, ID_MONTHS[value.month - 1], value.year)


def bpsp_terbilang(value):
    try:
        from num2words import num2words
        words = num2words(bpsp_round_idr(value), lang='id')
    except Exception:  # noqa: BLE001
        return ''
    return ' '.join(w.capitalize() for w in words.split()) + ' Rupiah'


# ---------------------------------------------------------------------------
# Company / Settings
# ---------------------------------------------------------------------------
class ResCompany(models.Model):
    _inherit = 'res.company'

    bpsp_payment_name_pattern = fields.Char(
        string='Payment Number Pattern',
        default='{seq:03d}/{code}/{year}/{month}',
        help='Payment voucher number. Placeholders: {seq}, {code} (journal short code), '
             '{year}, {month}, {month_roman}. The sequence restarts every month per journal.',
    )
    bpsp_due_reminder_days = fields.Integer(
        string='Due Date Reminder (days)',
        default=7,
        help='Create a To-Do activity on unpaid invoices / bills this many days before the due date. 0 = disabled.',
    )
    bpsp_rounding_account_id = fields.Many2one(
        'account.account',
        string='Rounding Account',
        help='Account used for manual invoice/bill rounding adjustments.',
    )
    bpsp_invoice_city = fields.Char(string='Invoice City', help='City printed before the invoice date, e.g. "Batam".')
    bpsp_invoice_opening_text = fields.Text(string='Invoice Opening Text', default=DEFAULT_OPENING)
    bpsp_invoice_closing_text = fields.Text(string='Invoice Closing Text', default=DEFAULT_CLOSING)
    bpsp_invoice_prepared_by = fields.Char(string='Invoice "Dibuat Oleh"')
    bpsp_invoice_checked_by = fields.Char(string='Invoice "Diperiksa Oleh"')
    bpsp_invoice_approved_by = fields.Char(string='Invoice "Disetujui Oleh"')
    bpsp_invoice_received_by = fields.Char(string='Invoice "Diterima Oleh"')
    bpsp_voucher_prepared_by = fields.Char(string='Voucher "Dibuat Oleh"')
    bpsp_voucher_approved_by = fields.Char(string='Voucher "Disetujui Oleh"')
    bpsp_voucher_booked_by = fields.Char(string='Voucher "Dibukukan Oleh"')
    bpsp_voucher_received_by = fields.Char(string='Voucher "Diterima Oleh"')

    @api.model
    def _bpsp_migrate_accounting_defaults(self):
        """Upgrade-safe migration: numeric month in payment pattern & PPh 4(2) 2.65% tax group."""
        old_pattern = '{seq:03d}/{code}/{year}/{month_roman}'
        new_pattern = '{seq:03d}/{code}/{year}/{month}'
        companies = self.sudo().search([('bpsp_payment_name_pattern', '=', old_pattern)])
        if companies:
            companies.write({'bpsp_payment_name_pattern': new_pattern})

        Tax = self.env['account.tax'].sudo()
        TaxGroup = self.env['account.tax.group'].sudo()
        pph_taxes = Tax.search(['|', ('name', 'ilike', '2.65'), ('name', 'ilike', 'PPh 4(2)')])
        for tax in pph_taxes:
            if tax.tax_group_id and '2.65' in (tax.tax_group_id.name or ''):
                continue
            country = tax.country_id or tax.company_id.account_fiscal_country_id
            grp = TaxGroup.search([
                ('name', '=', 'PPh 4(2) 2.65%'),
                ('company_id', '=', tax.company_id.id),
            ], limit=1)
            if not grp:
                grp = TaxGroup.create({
                    'name': 'PPh 4(2) 2.65%',
                    'company_id': tax.company_id.id,
                    'country_id': country.id if country else False,
                })
            tax.tax_group_id = grp.id


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    bpsp_payment_name_pattern = fields.Char(related='company_id.bpsp_payment_name_pattern', readonly=False)
    bpsp_due_reminder_days = fields.Integer(related='company_id.bpsp_due_reminder_days', readonly=False)
    bpsp_rounding_account_id = fields.Many2one(related='company_id.bpsp_rounding_account_id', readonly=False)
    bpsp_invoice_city = fields.Char(related='company_id.bpsp_invoice_city', readonly=False)
    bpsp_invoice_opening_text = fields.Text(related='company_id.bpsp_invoice_opening_text', readonly=False)
    bpsp_invoice_closing_text = fields.Text(related='company_id.bpsp_invoice_closing_text', readonly=False)
    bpsp_invoice_prepared_by = fields.Char(related='company_id.bpsp_invoice_prepared_by', readonly=False)
    bpsp_invoice_checked_by = fields.Char(related='company_id.bpsp_invoice_checked_by', readonly=False)
    bpsp_invoice_approved_by = fields.Char(related='company_id.bpsp_invoice_approved_by', readonly=False)
    bpsp_invoice_received_by = fields.Char(related='company_id.bpsp_invoice_received_by', readonly=False)
    bpsp_voucher_prepared_by = fields.Char(related='company_id.bpsp_voucher_prepared_by', readonly=False)
    bpsp_voucher_approved_by = fields.Char(related='company_id.bpsp_voucher_approved_by', readonly=False)
    bpsp_voucher_booked_by = fields.Char(related='company_id.bpsp_voucher_booked_by', readonly=False)
    bpsp_voucher_received_by = fields.Char(related='company_id.bpsp_voucher_received_by', readonly=False)


# ---------------------------------------------------------------------------
# Payment numbering: 001/BKT1/2026/12, reset monthly per journal
# ---------------------------------------------------------------------------
class AccountJournal(models.Model):
    _inherit = 'account.journal'

    bpsp_payment_sequence_id = fields.Many2one('ir.sequence', string='BPSP Payment Sequence', copy=False)

    def _bpsp_get_payment_sequence(self):
        self.ensure_one()
        if not self.bpsp_payment_sequence_id:
            self.sudo().bpsp_payment_sequence_id = self.env['ir.sequence'].sudo().create({
                'name': 'Payment Voucher %s' % (self.code or self.name),
                'implementation': 'no_gap',
                'padding': 3,
                'number_increment': 1,
                'use_date_range': True,
                'company_id': self.company_id.id,
            })
        return self.bpsp_payment_sequence_id

    def _bpsp_next_payment_seq(self, date):
        """Next number for the month of `date`; a monthly date range restarts it at 1."""
        seq = self._bpsp_get_payment_sequence().sudo()
        month_start = date.replace(day=1)
        month_end = date.replace(day=calendar.monthrange(date.year, date.month)[1])
        DateRange = self.env['ir.sequence.date_range'].sudo()
        if not DateRange.search([('sequence_id', '=', seq.id),
                                 ('date_from', '<=', date), ('date_to', '>=', date)], limit=1):
            DateRange.create({'sequence_id': seq.id, 'date_from': month_start,
                              'date_to': month_end, 'number_next': 1})
        return int(seq.next_by_id(sequence_date=date))


class BpspPaymentLine(models.Model):
    _name = 'bpsp.payment.line'
    _description = 'BPSP Payment Voucher Line'
    _order = 'sequence, id'

    payment_id = fields.Many2one('account.payment', string='Payment', required=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string='Keterangan', required=True)
    check_number = fields.Char(string='No. Cek')
    check_date = fields.Date(string='Tgl Cek')
    receipt_number = fields.Char(string='No. Kwit.')
    amount = fields.Float(string='Jumlah', digits=(16, 0))


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    bpsp_project_id = fields.Many2one(
        'project.project', string='Project',
        compute='_compute_bpsp_project_id', store=True, readonly=False,
        help='Printed as "Proyek" on the voucher. Filled from the paid invoice/bill SPK when available.',
    )
    bpsp_check_number = fields.Char(string='Cheque / BG / Transfer No.')
    bpsp_check_date = fields.Date(string='Cheque Date')
    bpsp_receipt_number = fields.Char(string='Receipt No. (Kwitansi)')
    bpsp_line_ids = fields.One2many('bpsp.payment.line', 'payment_id', string='Voucher Lines')

    @api.onchange('bpsp_line_ids')
    def _onchange_bpsp_line_ids(self):
        for pay in self:
            if pay.bpsp_line_ids:
                pay.amount = sum(pay.bpsp_line_ids.mapped('amount'))

    @api.model_create_multi
    def create(self, vals_list):
        payments = super().create(vals_list)
        for pay, vals in zip(payments, vals_list):
            if pay.state == 'draft' and pay.bpsp_line_ids and not vals.get('amount'):
                pay.amount = sum(pay.bpsp_line_ids.mapped('amount'))
        return payments

    def write(self, vals):
        res = super().write(vals)
        if 'bpsp_line_ids' in vals and 'amount' not in vals:
            for pay in self:
                if pay.state == 'draft' and pay.bpsp_line_ids:
                    pay.amount = sum(pay.bpsp_line_ids.mapped('amount'))
        return res

    @api.depends('reconciled_invoice_ids', 'reconciled_bill_ids')
    def _compute_bpsp_project_id(self):
        for pay in self:
            if pay.bpsp_project_id:
                continue
            moves = pay.reconciled_invoice_ids | pay.reconciled_bill_ids
            spk = moves.mapped('bpsp_spk_id')[:1]
            pay.bpsp_project_id = spk.project_id if spk else False

    @api.depends('move_id.name', 'state')
    def _compute_name(self):
        legacy = self.browse()
        for pay in self:
            if pay.name:
                continue
            if pay.id and pay.state in ('in_process', 'paid') and pay.journal_id:
                pay.name = pay._bpsp_build_payment_name()
            else:
                legacy |= pay
        if legacy:
            super(AccountPayment, legacy)._compute_name()

    def _bpsp_build_payment_name(self):
        self.ensure_one()
        date = self.date or fields.Date.context_today(self)
        journal = self.journal_id
        seq = journal._bpsp_next_payment_seq(date)
        pattern = self.company_id.bpsp_payment_name_pattern or '{seq:03d}/{code}/{year}/{month}'
        values = {
            'seq': seq,
            'code': journal.code or journal.name,
            'year': date.year,
            'month': '%02d' % date.month,
            'month_roman': ROMAN_MONTHS[date.month - 1],
        }
        try:
            return pattern.format(**values)
        except (KeyError, IndexError, ValueError):
            _logger.warning('Invalid BPSP payment pattern %r, using default', pattern)
            return '{seq:03d}/{code}/{year}/{month}'.format(**values)

    # -- voucher printing helpers ------------------------------------------
    def _bpsp_voucher_description(self):
        self.ensure_one()
        parts = []
        if self.memo:
            parts.append(self.memo)
        moves = self.reconciled_invoice_ids | self.reconciled_bill_ids
        refs = [m.ref or m.name for m in moves if (m.ref or m.name)]
        if refs:
            parts.append('(%s)' % ', '.join(refs))
        return '\n'.join(parts) or (self.partner_id.name or '')

    @staticmethod
    def _bpsp_wrap_description(text, width=42):
        """Split long description into multiple table rows instead of wrapping inside one row."""
        lines = []
        for raw_line in (text or '').splitlines() or ['']:
            wrapped = textwrap.wrap(
                raw_line.strip(), width=width, break_long_words=True, break_on_hyphens=False
            )
            lines.extend(wrapped or [''])
        return lines or ['']

    @staticmethod
    def _bpsp_voucher_signatories(company, fallback_user_name=''):
        return [
            ('Dibuat Oleh :', company.bpsp_voucher_prepared_by or fallback_user_name or ''),
            ('Disetujui Oleh :', company.bpsp_voucher_approved_by or ''),
            ('Dibukukan Oleh :', company.bpsp_voucher_booked_by or ''),
            ('Diterima Oleh :', company.bpsp_voucher_received_by or ''),
        ]

    def _bpsp_voucher_groups(self):
        """One voucher per (payment type, partner); long descriptions overflow onto next rows."""
        groups = {}
        for pay in self.sorted(lambda p: (p.date or fields.Date.today(), p.id)):
            key = (pay.payment_type, pay.partner_id.id, pay.company_id.id)
            groups.setdefault(key, self.browse())
            groups[key] |= pay
        result = []
        for (ptype, _partner, _company), pays in groups.items():
            first = pays[0]
            company = first.company_id
            journals = pays.mapped('journal_id')
            checks = [p.bpsp_check_number for p in pays if p.bpsp_check_number]
            bank = ', '.join(journals.mapped('name'))
            raw_items = []
            for p in pays:
                if p.bpsp_line_ids:
                    for line in p.bpsp_line_ids:
                        raw_items.append({
                            'description': line.name or '',
                            'check_number': line.check_number or p.bpsp_check_number or '',
                            'check_date': (line.check_date or p.bpsp_check_date).strftime('%d/%m/%Y')
                            if (line.check_date or p.bpsp_check_date) else '',
                            'receipt_number': line.receipt_number or p.bpsp_receipt_number or '',
                            'amount': line.amount,
                        })
                else:
                    raw_items.append({
                        'description': p._bpsp_voucher_description(),
                        'check_number': p.bpsp_check_number or '',
                        'check_date': p.bpsp_check_date.strftime('%d/%m/%Y') if p.bpsp_check_date else '',
                        'receipt_number': p.bpsp_receipt_number or '',
                        'amount': p.amount,
                    })

            rows = []
            for idx, item in enumerate(raw_items, 1):
                desc_lines = self._bpsp_wrap_description(item['description'])
                for line_idx, desc_line in enumerate(desc_lines):
                    is_first = line_idx == 0
                    rows.append({
                        'no': str(idx) if is_first else '',
                        'description': desc_line,
                        'check_number': item['check_number'] if is_first else '',
                        'check_date': item['check_date'] if is_first else '',
                        'receipt_number': item['receipt_number'] if is_first else '',
                        'amount': bpsp_fmt_amount(item['amount']) if is_first else '',
                    })

            total_amount = sum(
                sum(p.bpsp_line_ids.mapped('amount')) if p.bpsp_line_ids else p.amount
                for p in pays
            )
            result.append({
                'payments': pays,
                'company': company,
                'is_inbound': ptype == 'inbound',
                'number': ', '.join(n for n in pays.mapped('name') if n),
                'date': bpsp_fmt_date(max(pays.mapped('date'))),
                'project': ', '.join(pays.mapped('bpsp_project_id.name')),
                'check': '%s (%s)' % (bank, ', '.join(checks)) if checks else bank,
                'partner': first.partner_id.name or '',
                'rows': rows,
                'total': bpsp_fmt_amount(total_amount),
                'terbilang': bpsp_terbilang(total_amount),
                'signatories': self._bpsp_voucher_signatories(
                    company, fallback_user_name=(first.create_uid or self.env.user).name
                ),
            })
        return result


# ---------------------------------------------------------------------------
# Invoice: SPK link, subject, due-date reminder, rounding, PDF & voucher print
# ---------------------------------------------------------------------------
class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    bpsp_is_rounding_line = fields.Boolean(string='Is BPSP Rounding Line', copy=False)


class AccountMove(models.Model):
    _inherit = 'account.move'

    bpsp_spk_id = fields.Many2one(
        'construction.spk', string='SPK', copy=False, index=True,
        help='One SPK can be invoiced by several invoices (e.g. one invoice per block).',
    )
    bpsp_subject = fields.Char(string='Perihal', help='Subject line printed on the invoice letter.')
    bpsp_due_reminder_done = fields.Boolean(string='Due Reminder Created', copy=False)
    bpsp_rounding_amount = fields.Monetary(
        string='Pembulatan', currency_field='currency_id', copy=False,
        help='Manual rounding adjustment added after subtotal.',
    )
    bpsp_rounding_note = fields.Char(
        string='Catatan Pembulatan', copy=False,
        help='Internal rounding note (not shown on printed reports).',
    )

    @api.model_create_multi
    def create(self, vals_list):
        moves = super().create(vals_list)
        if not self.env.context.get('skip_bpsp_rounding_sync'):
            moves.filtered(lambda m: m.bpsp_rounding_amount)._bpsp_sync_rounding_line()
        return moves

    def write(self, vals):
        if 'invoice_date_due' in vals and 'bpsp_due_reminder_done' not in vals:
            vals = dict(vals, bpsp_due_reminder_done=False)
        res = super().write(vals)
        if 'bpsp_rounding_amount' in vals and not self.env.context.get('skip_bpsp_rounding_sync'):
            self._bpsp_sync_rounding_line()
        return res

    def _bpsp_sync_rounding_line(self):
        for move in self:
            if move.move_type not in ('out_invoice', 'out_refund', 'in_invoice', 'in_refund'):
                continue
            if move.state != 'draft':
                continue
            rounding_line = move.invoice_line_ids.filtered(lambda l: l.bpsp_is_rounding_line)
            amt = move.bpsp_rounding_amount or 0.0
            if not amt:
                if rounding_line:
                    move.with_context(skip_bpsp_rounding_sync=True).write({
                        'invoice_line_ids': [Command.delete(l.id) for l in rounding_line],
                    })
                continue

            account = move.company_id.bpsp_rounding_account_id
            if not account:
                Account = self.env['account.account'].sudo()
                account = Account.search([
                    ('company_ids', 'in', [move.company_id.id]),
                    ('account_type', 'in', ('income_other', 'expense')),
                    ('deprecated', '=', False),
                ], limit=1)
                if account:
                    move.company_id.sudo().bpsp_rounding_account_id = account.id
                else:
                    raise UserError(self.env._(
                        'Please configure a Rounding Account in Settings -> Invoicing -> BPSP Accounting.'
                    ))
            if rounding_line:
                move.with_context(skip_bpsp_rounding_sync=True).write({
                    'invoice_line_ids': [Command.update(rounding_line[0].id, {
                        'price_unit': amt,
                        'account_id': account.id,
                    })],
                })
            else:
                move.with_context(skip_bpsp_rounding_sync=True).write({
                    'invoice_line_ids': [Command.create({
                        'name': 'Pembulatan',
                        'quantity': 1.0,
                        'price_unit': amt,
                        'account_id': account.id,
                        'tax_ids': [Command.clear()],
                        'sequence': 9999,
                        'bpsp_is_rounding_line': True,
                    })],
                })

    @api.model
    def _cron_bpsp_due_date_reminder(self):
        today = fields.Date.context_today(self)
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for company in self.env['res.company'].search([('bpsp_due_reminder_days', '>', 0)]):
            limit = today + timedelta(days=company.bpsp_due_reminder_days)
            moves = self.search([
                ('company_id', '=', company.id),
                ('move_type', 'in', ('out_invoice', 'in_invoice')),
                ('state', '=', 'posted'),
                ('payment_state', 'in', ('not_paid', 'partial')),
                ('invoice_date_due', '!=', False),
                ('invoice_date_due', '<=', limit),
                ('invoice_date_due', '>=', today),
                ('bpsp_due_reminder_done', '=', False),
            ])
            for move in moves:
                days = (move.invoice_date_due - today).days
                kind = 'Invoice' if move.move_type == 'out_invoice' else 'Tagihan Vendor'
                move.activity_schedule(
                    activity_type_id=todo.id if todo else False,
                    date_deadline=move.invoice_date_due,
                    summary='%s %s jatuh tempo dalam %s hari' % (kind, move.name, days),
                    note='%s %s (%s) jatuh tempo pada %s. Sisa tagihan: Rp %s.' % (
                        kind, move.name, move.partner_id.name or '',
                        bpsp_fmt_date(move.invoice_date_due), bpsp_fmt_amount(move.amount_residual)),
                    user_id=(move.invoice_user_id or move.create_uid).id,
                )
                move.bpsp_due_reminder_done = True

    # -- Invoice PDF & Voucher Penerimaan from Invoice ---------------------
    def action_bpsp_print_invoice_pdf(self):
        self.ensure_one()
        if self.move_type not in ('out_invoice', 'out_refund'):
            raise UserError(self.env._('The invoice printout is only available for customer invoices.'))
        return self.env.ref('bpsp_custom.action_report_bpsp_invoice_pdf').report_action(self)

    def action_bpsp_print_voucher_penerimaan(self):
        self.ensure_one()
        if self.move_type not in ('out_invoice', 'out_refund'):
            raise UserError(self.env._('Voucher Penerimaan is only available for customer invoices.'))
        payments = self._get_reconciled_payments().filtered(lambda p: p.payment_type == 'inbound')
        if payments:
            return self.env.ref('bpsp_custom.action_report_bpsp_payment_voucher').report_action(payments)
        return self.env.ref('bpsp_custom.action_report_bpsp_invoice_voucher').report_action(self)

    def _bpsp_invoice_pdf_data(self):
        self.ensure_one()
        company = self.company_id
        spk = self.bpsp_spk_id
        job = (spk.job_name or ', '.join(spk.discipline_ids.mapped('name'))) if spk else ''
        item_lines = self.invoice_line_ids.filtered(
            lambda l: l.display_type == 'product' and not l.bpsp_is_rounding_line
        )
        rows = [{
            'name': (l.name or l.product_id.name or '').split('\n')[0].strip(),
            'uom': l.product_uom_id.name or '',
            'qty': bpsp_fmt_qty(l.quantity),
            'price': bpsp_fmt_amount(l.price_unit),
            'subtotal': bpsp_fmt_amount(l.price_subtotal),
        } for l in item_lines]

        subtotal = bpsp_round_idr(sum(item_lines.mapped('price_subtotal')))
        rounding = bpsp_round_idr(self.bpsp_rounding_amount)
        tax_rows = []
        tax_lines = self.line_ids.filtered(lambda l: l.display_type == 'tax')
        grouped_taxes = {}
        for tl in tax_lines:
            tname = tl.tax_line_id.name or tl.name or 'Pajak'
            grouped_taxes[tname] = grouped_taxes.get(tname, 0.0) + (tl.amount_currency * self.direction_sign)
        for tname, tamt in grouped_taxes.items():
            tax_rows.append({
                'label': tname,
                'amount_fmt': bpsp_fmt_amount(tamt),
            })
        grand_total = bpsp_round_idr(self.amount_total)
        inv_date = self.invoice_date or fields.Date.context_today(self)
        city_prefix = (company.bpsp_invoice_city + ', ') if company.bpsp_invoice_city else ''

        street = ', '.join(x for x in (company.street, company.street2) if x)
        city_line = ', '.join(x for x in (company.city, company.state_id.name) if x)
        contact = ', '.join(x for x in (
            ('Telp. %s' % company.phone) if company.phone else '',
            ('Email: %s' % company.email) if company.email else '') if x)

        return {
            'company': company,
            'street': street,
            'city_line': city_line,
            'contact': contact,
            'invoice_no': self.name if self.name and self.name != '/' else '',
            'subject': self.bpsp_subject or '',
            'partner_name': self.partner_id.commercial_partner_id.name or self.partner_id.name or '',
            'opening_paragraphs': (company.bpsp_invoice_opening_text or DEFAULT_OPENING).split('\n'),
            'project_name': spk.project_id.name if spk else '',
            'job_name': job,
            'spk_name': spk.name if spk else '',
            'rows': rows,
            'subtotal_fmt': bpsp_fmt_amount(subtotal),
            'has_rounding': bool(rounding),
            'rounding_fmt': bpsp_fmt_amount(rounding),
            'tax_rows': tax_rows,
            'total_fmt': bpsp_fmt_amount(grand_total),
            'closing_paragraphs': (company.bpsp_invoice_closing_text or DEFAULT_CLOSING).split('\n'),
            'date_line': '%s%s' % (city_prefix, bpsp_fmt_date(inv_date)),
            'signatories': [
                ('Dibuat oleh', company.bpsp_invoice_prepared_by or (self.invoice_user_id or self.create_uid or self.env.user).name),
                ('Diperiksa oleh', company.bpsp_invoice_checked_by or ''),
                ('Disetujui oleh', company.bpsp_invoice_approved_by or ''),
                ('Diterima oleh', company.bpsp_invoice_received_by or ''),
            ],
        }

    def _bpsp_invoice_voucher_groups(self):
        """Fallback inbound voucher payload when printing Voucher Penerimaan directly from an unpaid Invoice."""
        Payment = self.env['account.payment']
        result = []
        for inv in self:
            company = inv.company_id
            desc = inv.bpsp_subject or ('Pembayaran %s' % (inv.name or ''))
            desc_lines = Payment._bpsp_wrap_description(desc)
            rows = [{
                'no': '1' if i == 0 else '',
                'description': line,
                'check_number': '',
                'check_date': '',
                'receipt_number': inv.name or '',
                'amount': bpsp_fmt_amount(inv.amount_total) if i == 0 else '',
            } for i, line in enumerate(desc_lines)]
            result.append({
                'payments': self.env['account.payment'],
                'company': company,
                'is_inbound': True,
                'number': inv.name if inv.name and inv.name != '/' else '',
                'date': bpsp_fmt_date(inv.invoice_date or fields.Date.context_today(inv)),
                'project': inv.bpsp_spk_id.project_id.name if inv.bpsp_spk_id else '',
                'check': inv.payment_reference or '',
                'partner': inv.partner_id.name or '',
                'rows': rows,
                'total': bpsp_fmt_amount(inv.amount_total),
                'terbilang': bpsp_terbilang(inv.amount_total),
                'signatories': Payment._bpsp_voucher_signatories(
                    company, fallback_user_name=(inv.invoice_user_id or inv.create_uid or self.env.user).name
                ),
            })
        return result


class ConstructionSpk(models.Model):
    _inherit = 'construction.spk'

    bpsp_invoice_ids = fields.One2many('account.move', 'bpsp_spk_id', string='Invoices')
