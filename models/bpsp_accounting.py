import base64
import calendar
import io
import logging
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from odoo import api, fields, models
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
        default='{seq:03d}/{code}/{year}/{month_roman}',
        help='Payment voucher number. Placeholders: {seq}, {code} (journal short code), '
             '{year}, {month}, {month_roman}. The sequence restarts every month per journal.',
    )
    bpsp_due_reminder_days = fields.Integer(
        string='Due Date Reminder (days)',
        default=7,
        help='Create a To-Do activity on unpaid invoices / bills this many days before the due date. 0 = disabled.',
    )
    bpsp_invoice_city = fields.Char(string='Invoice City', help='City printed before the invoice date, e.g. "Batam".')
    bpsp_invoice_opening_text = fields.Text(string='Invoice Opening Text', default=DEFAULT_OPENING)
    bpsp_invoice_closing_text = fields.Text(string='Invoice Closing Text', default=DEFAULT_CLOSING)
    bpsp_invoice_checked_by = fields.Char(string='Invoice "Diperiksa Oleh"')
    bpsp_invoice_approved_by = fields.Char(string='Invoice "Disetujui Oleh"')
    bpsp_invoice_received_by = fields.Char(string='Invoice "Diterima Oleh"')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    bpsp_payment_name_pattern = fields.Char(related='company_id.bpsp_payment_name_pattern', readonly=False)
    bpsp_due_reminder_days = fields.Integer(related='company_id.bpsp_due_reminder_days', readonly=False)
    bpsp_invoice_city = fields.Char(related='company_id.bpsp_invoice_city', readonly=False)
    bpsp_invoice_opening_text = fields.Text(related='company_id.bpsp_invoice_opening_text', readonly=False)
    bpsp_invoice_closing_text = fields.Text(related='company_id.bpsp_invoice_closing_text', readonly=False)
    bpsp_invoice_checked_by = fields.Char(related='company_id.bpsp_invoice_checked_by', readonly=False)
    bpsp_invoice_approved_by = fields.Char(related='company_id.bpsp_invoice_approved_by', readonly=False)
    bpsp_invoice_received_by = fields.Char(related='company_id.bpsp_invoice_received_by', readonly=False)


# ---------------------------------------------------------------------------
# Payment numbering: 001/BKT1/2026/XI, reset monthly per journal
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
                # Already numbered (ours or legacy): keep untouched.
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
        pattern = self.company_id.bpsp_payment_name_pattern or '{seq:03d}/{code}/{year}/{month_roman}'
        values = {
            'seq': seq,
            'code': journal.code or '',
            'year': date.year,
            'month': '%02d' % date.month,
            'month_roman': ROMAN_MONTHS[date.month - 1],
        }
        try:
            return pattern.format(**values)
        except (KeyError, IndexError, ValueError):
            _logger.warning('Invalid BPSP payment pattern %r, using default', pattern)
            return '{seq:03d}/{code}/{year}/{month_roman}'.format(**values)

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

    def _bpsp_voucher_groups(self):
        """One voucher per (payment type, partner); each payment is one row."""
        groups = {}
        for pay in self.sorted(lambda p: (p.date or fields.Date.today(), p.id)):
            key = (pay.payment_type, pay.partner_id.id, pay.company_id.id)
            groups.setdefault(key, self.browse())
            groups[key] |= pay
        result = []
        for (ptype, _partner, _company), pays in groups.items():
            first = pays[0]
            journals = pays.mapped('journal_id')
            checks = [p.bpsp_check_number for p in pays if p.bpsp_check_number]
            bank = ', '.join(journals.mapped('name'))
            result.append({
                'payments': pays,
                'company': first.company_id,
                'is_inbound': ptype == 'inbound',
                'number': ', '.join(n for n in pays.mapped('name') if n),
                'date': bpsp_fmt_date(max(pays.mapped('date'))),
                'project': ', '.join(pays.mapped('bpsp_project_id.name')),
                'check': '%s (%s)' % (bank, ', '.join(checks)) if checks else bank,
                'partner': first.partner_id.name or '',
                'rows': [{
                    'description': p._bpsp_voucher_description(),
                    'check_number': p.bpsp_check_number or '',
                    'check_date': p.bpsp_check_date.strftime('%d/%m/%Y') if p.bpsp_check_date else '',
                    'receipt_number': p.bpsp_receipt_number or '',
                    'amount': bpsp_fmt_amount(p.amount),
                } for p in pays],
                'total': bpsp_fmt_amount(sum(pays.mapped('amount'))),
                'terbilang': bpsp_terbilang(sum(pays.mapped('amount'))),
            })
        return result


# ---------------------------------------------------------------------------
# Invoice: SPK link, subject, due-date reminder, DOCX print
# ---------------------------------------------------------------------------
class AccountMove(models.Model):
    _inherit = 'account.move'

    bpsp_spk_id = fields.Many2one(
        'construction.spk', string='SPK', copy=False, index=True,
        help='One SPK can be invoiced by several invoices (e.g. one invoice per block).',
    )
    bpsp_subject = fields.Char(string='Perihal', help='Subject line printed on the invoice letter.')
    bpsp_due_reminder_done = fields.Boolean(string='Due Reminder Created', copy=False)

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

    def write(self, vals):
        if 'invoice_date_due' in vals and 'bpsp_due_reminder_done' not in vals:
            vals = dict(vals, bpsp_due_reminder_done=False)
        return super().write(vals)

    # -- DOCX ---------------------------------------------------------------
    def action_bpsp_print_invoice_docx(self):
        self.ensure_one()
        if self.move_type not in ('out_invoice', 'out_refund'):
            raise UserError(self.env._('The DOCX invoice is only available for customer invoices.'))
        content = self._bpsp_render_invoice_docx()
        filename = 'Invoice - %s.docx' % (self.name or 'Draft').replace('/', '_')
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'type': 'binary',
            'datas': base64.b64encode(content),
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }

    def _bpsp_invoice_docx_lines(self):
        lines = self.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
        return [{
            'name': (l.name or l.product_id.name or '').split('\n')[0].strip(),
            'uom': l.product_uom_id.name or '',
            'qty': bpsp_fmt_qty(l.quantity),
            'price': bpsp_fmt_amount(l.price_unit),
            'subtotal': bpsp_fmt_amount(l.price_subtotal),
        } for l in lines]

    def _bpsp_render_invoice_docx(self):
        try:
            import docx
            from docx.enum.table import WD_TABLE_ALIGNMENT
            from docx.enum.text import WD_ALIGN_PARAGRAPH
            from docx.oxml import OxmlElement
            from docx.oxml.ns import qn
            from docx.shared import Cm, Pt
        except ImportError as e:
            raise UserError(self.env._('Python library "python-docx" is not installed on the server.')) from e

        self.ensure_one()
        company = self.company_id
        doc = docx.Document()
        section = doc.sections[0]
        section.page_width, section.page_height = Cm(21.0), Cm(29.7)
        section.left_margin, section.right_margin = Cm(2.0), Cm(2.0)
        section.top_margin, section.bottom_margin = Cm(1.2), Cm(1.2)
        normal = doc.styles['Normal']
        normal.font.name = 'Calibri'
        normal.font.size = Pt(12)
        normal.paragraph_format.space_after = Pt(0)
        normal.paragraph_format.space_before = Pt(0)

        def para(text='', bold=False, size=None, align=None, space_after=0):
            p = doc.add_paragraph()
            if text:
                run = p.add_run(text)
                run.bold = bold
                if size:
                    run.font.size = Pt(size)
            if align is not None:
                p.alignment = align
            p.paragraph_format.space_after = Pt(space_after)
            return p

        def set_cell_borders(cell, size=8):
            tcPr = cell._tc.get_or_add_tcPr()
            borders = OxmlElement('w:tcBorders')
            for edge in ('top', 'left', 'bottom', 'right'):
                el = OxmlElement('w:%s' % edge)
                el.set(qn('w:val'), 'single')
                el.set(qn('w:sz'), str(size))
                el.set(qn('w:color'), '000000')
                borders.append(el)
            tcPr.append(borders)

        def cell_text(cell, text, bold=False, align=None):
            cell.text = ''
            p = cell.paragraphs[0]
            run = p.add_run(text or '')
            run.bold = bold
            if align is not None:
                p.alignment = align

        def label_line(label, value):
            p = doc.add_paragraph()
            p.paragraph_format.tab_stops.add_tab_stop(Cm(4.5))
            p.add_run(label + '\t' + ': ' + (value or ''))
            return p

        # ---- Header (letterhead, as Contoh INV.docx) ------------------------
        head = doc.add_table(rows=1, cols=2)
        head.autofit = False
        logo_cell, text_cell = head.rows[0].cells
        logo_cell.width, text_cell.width = Cm(3.2), Cm(13.8)
        if company.logo:
            try:
                logo_cell.paragraphs[0].add_run().add_picture(
                    io.BytesIO(base64.b64decode(company.logo)), width=Cm(2.8))
            except Exception:  # noqa: BLE001 - unsupported logo format
                _logger.info('Company logo could not be embedded in DOCX')
        p = text_cell.paragraphs[0]
        r = p.add_run(company.name or '')
        r.bold = True
        r.font.size = Pt(16)
        street = ', '.join(x for x in (company.street, company.street2) if x)
        city_line = ', '.join(x for x in (company.city, company.state_id.name) if x)
        contact = ', '.join(x for x in (
            ('Telp. %s' % company.phone) if company.phone else '',
            ('Email: %s' % company.email) if company.email else '') if x)
        for txt, bold in ((street, False), (city_line, False), (contact, True)):
            if txt:
                rp = text_cell.add_paragraph()
                rr = rp.add_run(txt)
                rr.bold = bold
        # separator line under the letterhead
        sep = para()
        pPr = sep._p.get_or_add_pPr()
        pbdr = OxmlElement('w:pBdr')
        bottom = OxmlElement('w:bottom')
        bottom.set(qn('w:val'), 'single')
        bottom.set(qn('w:sz'), '12')
        bottom.set(qn('w:color'), '000000')
        pbdr.append(bottom)
        pPr.append(pbdr)
        para()

        # ---- Letter --------------------------------------------------------
        label_line('Invoice No.', self.name if self.name and self.name != '/' else '')
        label_line('Perihal', self.bpsp_subject or '')
        para()
        para('Kepada Yth.')
        para(self.partner_id.commercial_partner_id.name or self.partner_id.name or '')
        para()
        opening = company.bpsp_invoice_opening_text or DEFAULT_OPENING
        for chunk in opening.split('\n'):
            para(chunk, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        spk = self.bpsp_spk_id
        job = ''
        if spk:
            job = spk.job_name or ', '.join(spk.discipline_ids.mapped('name'))
        label_line('Proyek', spk.project_id.name if spk else '')
        label_line('Pekerjaan', job)
        label_line('Nomor SPK', spk.name if spk else '')
        para()
        para('Dengan rincian sebagai berikut :')

        # ---- Lines table ---------------------------------------------------
        rows = self._bpsp_invoice_docx_lines()
        table = doc.add_table(rows=1, cols=6)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        widths = [Cm(1.2), Cm(6.3), Cm(1.8), Cm(2.0), Cm(2.7), Cm(3.0)]
        headers = ['No.', 'Item Pekerjaan', 'Satuan', 'Luasan', 'Harga Satuan', 'Jumlah']
        R = WD_ALIGN_PARAGRAPH.RIGHT
        C = WD_ALIGN_PARAGRAPH.CENTER
        for i, h in enumerate(headers):
            cell = table.rows[0].cells[i]
            cell_text(cell, h, bold=True, align=C)
        for idx, row in enumerate(rows, 1):
            cells = table.add_row().cells
            cell_text(cells[0], '%s.' % idx, align=C)
            cell_text(cells[1], row['name'])
            cell_text(cells[2], row['uom'], align=C)
            cell_text(cells[3], row['qty'], align=R)
            cell_text(cells[4], row['price'], align=R)
            cell_text(cells[5], row['subtotal'], align=R)
        total = bpsp_round_idr(self.amount_untaxed)
        tax = bpsp_round_idr(Decimal(total) * Decimal(str(INVOICE_TAX_PERCENT)) / Decimal('100'))
        net = total - tax
        for label, value, bold in (
            ('Total', total, True),
            ('Pajak (%s%%)' % ('%g' % INVOICE_TAX_PERCENT), tax, False),
            ('Net', net, True),
        ):
            cells = table.add_row().cells
            merged = cells[1].merge(cells[4])
            cell_text(merged, label, bold=bold, align=C)
            cell_text(cells[5], bpsp_fmt_amount(value), bold=bold, align=R)
        for row in table.rows:
            for i, cell in enumerate(row.cells):
                cell.width = widths[i]
                set_cell_borders(cell)

        para()
        para()
        closing = company.bpsp_invoice_closing_text or DEFAULT_CLOSING
        for chunk in closing.split('\n'):
            para(chunk, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        inv_date = self.invoice_date or fields.Date.context_today(self)
        para('%s%s' % ((company.bpsp_invoice_city + ', ') if company.bpsp_invoice_city else '',
                       bpsp_fmt_date(inv_date)))
        para()

        # ---- Signature boxes (bordered, 4 columns) -------------------------
        sign = doc.add_table(rows=1, cols=4)
        sign.alignment = WD_TABLE_ALIGNMENT.CENTER
        names = [
            ('Dibuat Oleh', (self.invoice_user_id or self.create_uid or self.env.user).name),
            ('Diperiksa Oleh', company.bpsp_invoice_checked_by or ''),
            ('Disetujui Oleh', company.bpsp_invoice_approved_by or ''),
            ('Diterima Oleh', company.bpsp_invoice_received_by or ''),
        ]
        for i, (title, name) in enumerate(names):
            cell = sign.rows[0].cells[i]
            cell.width = Cm(4.25)
            set_cell_borders(cell)
            cell_text(cell, title, align=C)
            for _ in range(5):
                cell.add_paragraph()
            np_ = cell.add_paragraph()
            np_.alignment = C
            np_.add_run(name or '')

        buf = io.BytesIO()
        doc.save(buf)
        return buf.getvalue()


class ConstructionSpk(models.Model):
    _inherit = 'construction.spk'

    bpsp_invoice_ids = fields.One2many('account.move', 'bpsp_spk_id', string='Invoices')
