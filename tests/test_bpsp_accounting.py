import io
from datetime import date, timedelta

from docx import Document

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install', 'bpsp_custom')
class TestBpspAccounting(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.write({
            'bpsp_payment_name_pattern': '{seq:03d}/{code}/{year}/{month_roman}',
            'bpsp_due_reminder_days': 7,
            'bpsp_invoice_city': 'Batam',
            'bpsp_invoice_checked_by': 'Budi Checked',
            'bpsp_invoice_approved_by': 'Andi Approved',
            'bpsp_invoice_received_by': 'Siti Received',
        })

        Account = cls.env['account.account']
        Journal = cls.env['account.journal']

        cls.acc_bank = Account.search(
            [('code', '=', '100209'), ('company_ids', 'in', [cls.company.id])], limit=1
        ) or Account.create({
            'code': '100209',
            'name': 'Bank Test BKT1',
            'account_type': 'asset_cash',
            'company_ids': [(4, cls.company.id)],
        })
        cls.acc_income = Account.search(
            [('account_type', '=', 'income'), ('company_ids', 'in', [cls.company.id])], limit=1
        ) or Account.create({
            'code': '400109',
            'name': 'Pendapatan Konstruksi Test',
            'account_type': 'income',
            'company_ids': [(4, cls.company.id)],
        })
        cls.acc_expense = Account.search(
            [('account_type', '=', 'expense'), ('company_ids', 'in', [cls.company.id])], limit=1
        ) or Account.create({
            'code': '500109',
            'name': 'Beban Konstruksi Test',
            'account_type': 'expense',
            'company_ids': [(4, cls.company.id)],
        })
        cls.sale_journal = Journal.search(
            [('type', '=', 'sale'), ('company_id', '=', cls.company.id)], limit=1
        )
        cls.purchase_journal = Journal.search(
            [('type', '=', 'purchase'), ('company_id', '=', cls.company.id)], limit=1
        )

        cls.journal_bkt1 = Journal.create({
            'name': 'Bank BKT1 Test',
            'code': 'BKT1',
            'type': 'bank',
            'default_account_id': cls.acc_bank.id,
            'company_id': cls.company.id,
        })
        cls.journal_bkt2 = Journal.create({
            'name': 'Bank BKT2 Test',
            'code': 'BKT2',
            'type': 'bank',
            'default_account_id': cls.acc_bank.id,
            'company_id': cls.company.id,
        })

        cls.partner_cust = cls.env['res.partner'].create({
            'name': 'PT Pelanggan Test',
            'customer_rank': 1,
        })
        cls.partner_vend = cls.env['res.partner'].create({
            'name': 'PT Vendor Test',
            'supplier_rank': 1,
        })
        cls.project = cls.env['project.project'].create({
            'name': 'Villa Foresta Test',
            'company_id': cls.company.id,
        })
        cls.task = cls.env['project.task'].create({
            'name': 'Unit Blok A1',
            'project_id': cls.project.id,
        })
        cls.spk = cls.env['construction.spk'].create({
            'name': 'SPK/TEST/2026/XI/001',
            'project_id': cls.project.id,
            'task_id': cls.task.id,
            'partner_id': cls.partner_cust.id,
            'job_name': 'Pekerjaan Cor Jalan',
            'date_start': date(2026, 11, 1),
            'date_end': date(2026, 12, 31),
        })

    def test_01_payment_numbering_monthly_reset(self):
        """Payment names follow {seq:03d}/{code}/{year}/{month_roman} and reset monthly per journal."""
        Payment = self.env['account.payment']

        p1 = Payment.create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': self.partner_vend.id,
            'amount': 1000000.0,
            'date': date(2026, 11, 2),
            'journal_id': self.journal_bkt1.id,
        })
        p1.action_post()
        self.assertEqual(p1.name, '001/BKT1/2026/XI')

        p2 = Payment.create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': self.partner_vend.id,
            'amount': 500000.0,
            'date': date(2026, 11, 15),
            'journal_id': self.journal_bkt1.id,
        })
        p2.action_post()
        self.assertEqual(p2.name, '002/BKT1/2026/XI')

        # Different month on same journal resets sequence to 001
        p3 = Payment.create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': self.partner_vend.id,
            'amount': 750000.0,
            'date': date(2026, 12, 1),
            'journal_id': self.journal_bkt1.id,
        })
        p3.action_post()
        self.assertEqual(p3.name, '001/BKT1/2026/XII')

        # Different journal in same month starts at 001 independently
        p4 = Payment.create({
            'payment_type': 'inbound',
            'partner_type': 'customer',
            'partner_id': self.partner_cust.id,
            'amount': 2000000.0,
            'date': date(2026, 11, 5),
            'journal_id': self.journal_bkt2.id,
        })
        p4.action_post()
        self.assertEqual(p4.name, '001/BKT2/2026/XI')

    def test_02_due_date_reminder_cron_no_duplicates(self):
        """Due-date reminder cron creates one To-Do activity when within reminder window and does not duplicate."""
        today = fields.Date.context_today(self.env.user)
        due_soon = today + timedelta(days=3)
        due_far = today + timedelta(days=30)

        inv_soon = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_cust.id,
            'journal_id': self.sale_journal.id,
            'invoice_date': today,
            'invoice_date_due': due_soon,
            'invoice_line_ids': [(0, 0, {
                'name': 'Tagihan Progres 1',
                'quantity': 1.0,
                'price_unit': 5000000.0,
                'account_id': self.acc_income.id,
                'tax_ids': [(5, 0, 0)],
            })],
        })
        inv_soon.action_post()

        inv_far = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.partner_vend.id,
            'journal_id': self.purchase_journal.id,
            'invoice_date': today,
            'invoice_date_due': due_far,
            'invoice_line_ids': [(0, 0, {
                'name': 'Tagihan Jauh',
                'quantity': 1.0,
                'price_unit': 1000000.0,
                'account_id': self.acc_expense.id,
                'tax_ids': [(5, 0, 0)],
            })],
        })
        inv_far.action_post()

        self.env['account.move']._cron_bpsp_due_date_reminder()
        self.assertTrue(inv_soon.bpsp_due_reminder_done)
        self.assertFalse(inv_far.bpsp_due_reminder_done)
        activities = self.env['mail.activity'].search([
            ('res_model', '=', 'account.move'),
            ('res_id', '=', inv_soon.id),
        ])
        self.assertEqual(len(activities), 1)
        self.assertEqual(len(self.env['mail.activity'].search([
            ('res_model', '=', 'account.move'),
            ('res_id', '=', inv_far.id),
        ])), 0)

        # Running cron again must not duplicate the activity
        self.env['account.move']._cron_bpsp_due_date_reminder()
        activities_after = self.env['mail.activity'].search([
            ('res_model', '=', 'account.move'),
            ('res_id', '=', inv_soon.id),
        ])
        self.assertEqual(len(activities_after), 1)

    def test_03_invoice_docx_printout(self):
        """Invoice DOCX action returns attachment URL and DOCX contains SPK, 2% tax, and 4 signature boxes."""
        inv = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_cust.id,
            'journal_id': self.sale_journal.id,
            'invoice_date': date(2026, 11, 10),
            'bpsp_spk_id': self.spk.id,
            'bpsp_subject': 'Tagihan Progres Termin 1',
            'invoice_line_ids': [(0, 0, {
                'name': 'Pekerjaan Cor Jalan Blok A',
                'quantity': 100.0,
                'price_unit': 100000.0,
                'account_id': self.acc_income.id,
                'tax_ids': [(5, 0, 0)],
            })],
        })
        inv.action_post()

        action = inv.action_bpsp_print_invoice_docx()
        self.assertEqual(action.get('type'), 'ir.actions.act_url')
        self.assertIn('/web/content/', action.get('url', ''))

        docx_bytes = inv._bpsp_render_invoice_docx()
        doc = Document(io.BytesIO(docx_bytes))
        all_text = '\n'.join(p.text for p in doc.paragraphs)
        for tbl in doc.tables:
            for row in tbl.rows:
                all_text += '\n' + ' | '.join(cell.text for cell in row.cells)

        self.assertIn('SPK/TEST/2026/XI/001', all_text)
        self.assertIn('Villa Foresta Test', all_text)
        self.assertIn('Tagihan Progres Termin 1', all_text)
        self.assertIn('Pajak (2%)', all_text)
        # 10.000.000 total, 2% = 200.000, net = 9.800.000
        self.assertIn('10.000.000', all_text)
        self.assertIn('200.000', all_text)
        self.assertIn('9.800.000', all_text)
        for label in ('Dibuat Oleh', 'Diperiksa Oleh', 'Disetujui Oleh', 'Diterima Oleh'):
            self.assertIn(label, all_text)
        for name in ('Budi Checked', 'Andi Approved', 'Siti Received'):
            self.assertIn(name, all_text)

    def test_04_voucher_groups_and_pdf_render(self):
        """Voucher grouping separates inbound/outbound and renders PDF without error."""
        Payment = self.env['account.payment']
        out1 = Payment.create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': self.partner_vend.id,
            'amount': 13355734.0,
            'date': date(2026, 12, 8),
            'journal_id': self.journal_bkt1.id,
            'bpsp_project_id': self.project.id,
            'bpsp_check_number': 'TR 508471',
            'bpsp_check_date': date(2026, 12, 8),
            'memo': 'Upah Pekerjaan Cor Jalan',
        })
        out1.action_post()

        in1 = Payment.create({
            'payment_type': 'inbound',
            'partner_type': 'customer',
            'partner_id': self.partner_cust.id,
            'amount': 1000000.0,
            'date': date(2026, 11, 2),
            'journal_id': self.journal_bkt1.id,
            'bpsp_project_id': self.project.id,
            'bpsp_receipt_number': '254707',
            'memo': 'Penerimaan Termin 1',
        })
        in1.action_post()

        combined = out1 | in1
        groups = combined._bpsp_voucher_groups()
        self.assertEqual(len(groups), 2)
        self.assertEqual({g['is_inbound'] for g in groups}, {True, False})

        report = self.env.ref('bpsp_custom.action_report_bpsp_payment_voucher')
        html_bytes, fmt = self.env['ir.actions.report']._render_qweb_html(
            report.report_name, docids=combined.ids
        )
        self.assertEqual(fmt, 'html')
        html = html_bytes.decode('utf-8')
        self.assertIn('VOUCHER', html)
        self.assertIn('PEMBAYARAN', html)
        self.assertIn('PENERIMAAN', html)
        self.assertIn('13.355.734', html)
        self.assertIn('1.000.000', html)
        self.assertIn('Tiga Belas Juta', html)
        self.assertIn('Satu Juta', html)

    def test_05_idr_zero_decimals_and_half_up_rounding(self):
        """Half-up rounding (>=.5 up, <.5 down) and zero-decimal IDR formatting."""
        from odoo.addons.bpsp_custom.models.bpsp_accounting import bpsp_fmt_amount, bpsp_round_idr

        self.env['res.company']._bpsp_set_currency_idr()
        idr = self.env.ref('base.IDR')
        if not idr._has_accounting_entries():
            self.assertEqual(idr.rounding, 1.0)
            self.assertEqual(idr.decimal_places, 0)

        self.assertEqual(bpsp_round_idr(100.5), 101)
        self.assertEqual(bpsp_round_idr(101.5), 102)
        self.assertEqual(bpsp_round_idr(100.49), 100)
        self.assertEqual(bpsp_fmt_amount(13355734.5), '13.355.735')
        self.assertEqual(bpsp_fmt_amount(13355734.4), '13.355.734')
