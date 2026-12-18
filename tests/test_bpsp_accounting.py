from datetime import date, timedelta

from odoo import fields
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install', 'bpsp_custom')
class TestBpspAccounting(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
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
        cls.acc_rounding = Account.search(
            [('code', '=', '700109'), ('company_ids', 'in', [cls.company.id])], limit=1
        ) or Account.create({
            'code': '700109',
            'name': 'Pembulatan Test',
            'account_type': 'income_other',
            'company_ids': [(4, cls.company.id)],
        })

        cls.company.write({
            'bpsp_payment_name_pattern': '{seq:03d}/{code}/{year}/{month}',
            'bpsp_due_reminder_days': 7,
            'bpsp_rounding_account_id': cls.acc_rounding.id,
            'bpsp_invoice_city': 'Batam',
            'bpsp_invoice_prepared_by': 'Rini Prepared',
            'bpsp_invoice_checked_by': 'Budi Checked',
            'bpsp_invoice_approved_by': 'Andi Approved',
            'bpsp_invoice_received_by': 'Siti Received',
            'bpsp_voucher_prepared_by': 'V-Prepared',
            'bpsp_voucher_approved_by': 'V-Approved',
            'bpsp_voucher_booked_by': 'V-Booked',
            'bpsp_voucher_received_by': 'V-Received',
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
            'name': 'SPK/TEST/2026/11/001',
            'project_id': cls.project.id,
            'task_id': cls.task.id,
            'partner_id': cls.partner_cust.id,
            'job_name': 'Pekerjaan Cor Jalan',
            'date_start': date(2026, 11, 1),
            'date_end': date(2026, 12, 31),
        })

    def test_01_payment_numbering_monthly_reset(self):
        """Payment names follow {seq:03d}/{code}/{year}/{month} (numeric) and reset monthly per journal."""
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
        self.assertEqual(p1.name, '001/BKT1/2026/11')

        p2 = Payment.create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': self.partner_vend.id,
            'amount': 500000.0,
            'date': date(2026, 11, 15),
            'journal_id': self.journal_bkt1.id,
        })
        p2.action_post()
        self.assertEqual(p2.name, '002/BKT1/2026/11')

        p3 = Payment.create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': self.partner_vend.id,
            'amount': 750000.0,
            'date': date(2026, 12, 1),
            'journal_id': self.journal_bkt1.id,
        })
        p3.action_post()
        self.assertEqual(p3.name, '001/BKT1/2026/12')

        p4 = Payment.create({
            'payment_type': 'inbound',
            'partner_type': 'customer',
            'partner_id': self.partner_cust.id,
            'amount': 2000000.0,
            'date': date(2026, 11, 5),
            'journal_id': self.journal_bkt2.id,
        })
        p4.action_post()
        self.assertEqual(p4.name, '001/BKT2/2026/11')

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

        self.env['account.move']._cron_bpsp_due_date_reminder()
        activities_after = self.env['mail.activity'].search([
            ('res_model', '=', 'account.move'),
            ('res_id', '=', inv_soon.id),
        ])
        self.assertEqual(len(activities_after), 1)

    def test_03_invoice_pdf_printout_and_rounding(self):
        """Invoice PDF renders SPK, actual invoice taxes, manual rounding (without note), 4 signatories, and Voucher Penerimaan."""
        tax_pph = self.env['account.tax'].create({
            'name': 'PPh 4(2) 2.65% Test',
            'type_tax_use': 'sale',
            'amount_type': 'percent',
            'amount': -2.65,
            'company_id': self.company.id,
        })
        self.env['res.company']._bpsp_migrate_accounting_defaults()
        self.assertEqual(tax_pph.tax_group_id.name, 'PPh 4(2) 2.65%')

        inv = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.partner_cust.id,
            'journal_id': self.sale_journal.id,
            'invoice_date': date(2026, 11, 10),
            'bpsp_spk_id': self.spk.id,
            'bpsp_subject': 'Tagihan Progres Termin 1',
            'bpsp_rounding_amount': 500.0,
            'bpsp_rounding_note': 'INTERNAL_ROUNDING_NOTE_SECRET',
            'invoice_line_ids': [(0, 0, {
                'name': 'Pekerjaan Cor Jalan Blok A',
                'quantity': 100.0,
                'price_unit': 100000.0,
                'account_id': self.acc_income.id,
                'tax_ids': [(6, 0, [tax_pph.id])],
            })],
        })
        rounding_lines = inv.invoice_line_ids.filtered(lambda l: l.bpsp_is_rounding_line)
        self.assertEqual(len(rounding_lines), 1)
        self.assertEqual(rounding_lines.price_unit, 500.0)
        self.assertEqual(rounding_lines.account_id, self.acc_rounding)
        # 10,000,000 - 265,000 (2.65% PPh) + 500 (rounding) = 9,735,500
        self.assertEqual(inv.amount_total, 9735500.0)

        inv.action_post()

        action = inv.action_bpsp_print_invoice_pdf()
        self.assertEqual(action.get('type'), 'ir.actions.report')
        self.assertEqual(action.get('report_name'), 'bpsp_custom.report_bpsp_invoice_pdf')

        html_bytes, fmt = self.env['ir.actions.report']._render_qweb_html(
            'bpsp_custom.report_bpsp_invoice_pdf', docids=inv.ids
        )
        self.assertEqual(fmt, 'html')
        html = html_bytes.decode('utf-8')
        self.assertIn('SPK/TEST/2026/11/001', html)
        self.assertIn('Villa Foresta Test', html)
        self.assertIn('Tagihan Progres Termin 1', html)
        self.assertIn('Pembulatan', html)
        self.assertIn('PPh 4(2) 2.65% Test', html)
        self.assertIn('10.000.000', html)
        self.assertIn('-265.000', html)
        self.assertIn('9.735.500', html)
        self.assertIn('500', html)
        self.assertNotIn('INTERNAL_ROUNDING_NOTE_SECRET', html)
        for name in ('Rini Prepared', 'Budi Checked', 'Andi Approved', 'Siti Received'):
            self.assertIn(name, html)

        # Voucher Penerimaan from Invoice menu
        v_action = inv.action_bpsp_print_voucher_penerimaan()
        self.assertEqual(v_action.get('type'), 'ir.actions.report')
        v_html_bytes, _ = self.env['ir.actions.report']._render_qweb_html(
            v_action['report_name'], docids=inv.ids
        )
        v_html = v_html_bytes.decode('utf-8')
        self.assertIn('PENERIMAAN', v_html)
        self.assertIn('DITERIMA DARI:', v_html)

    def test_04_voucher_lines_wrapping_and_render(self):
        """Payment lines wrap long Keterangan onto subsequent rows and render Voucher HTML cleanly."""
        Payment = self.env['account.payment']
        out1 = Payment.create({
            'payment_type': 'outbound',
            'partner_type': 'supplier',
            'partner_id': self.partner_vend.id,
            'date': date(2026, 12, 8),
            'journal_id': self.journal_bkt1.id,
            'bpsp_project_id': self.project.id,
            'bpsp_check_number': 'TR 508471',
            'bpsp_check_date': date(2026, 12, 8),
            'bpsp_line_ids': [(0, 0, {
                'name': 'Upah Pekerjaan Cor Jalan kepada PT MJIK untuk Proyek Villa Foresta Tahap 1',
                'check_number': 'TR 508471',
                'check_date': date(2026, 12, 8),
                'amount': 13355734.0,
            })],
        })
        # Amount auto-synced from Voucher Lines even when omitted
        self.assertEqual(out1.amount, 13355734.0)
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

        groups = out1._bpsp_voucher_groups()
        self.assertEqual(len(groups), 1)
        # Long description (>42 chars) must split into >1 table rows, with amount only on row 1
        self.assertGreater(len(groups[0]['rows']), 1)
        self.assertEqual(groups[0]['rows'][0]['no'], '1')
        self.assertEqual(groups[0]['rows'][1]['no'], '')
        self.assertEqual(groups[0]['rows'][1]['amount'], '')

        combined = out1 | in1
        report = self.env.ref('bpsp_custom.action_report_bpsp_payment_voucher')
        html_bytes, fmt = self.env['ir.actions.report']._render_qweb_html(
            report.report_name, docids=combined.ids
        )
        self.assertEqual(fmt, 'html')
        html = html_bytes.decode('utf-8')
        self.assertIn('VOUCHER', html)
        self.assertIn('PEMBAYARAN', html)
        self.assertIn('PENERIMAAN', html)
        self.assertIn('DIBAYARKAN KEPADA:', html)
        self.assertIn('DITERIMA DARI:', html)
        self.assertIn('13.355.734', html)
        self.assertIn('1.000.000', html)
        for sig in ('V-Prepared', 'V-Approved', 'V-Booked', 'V-Received'):
            self.assertIn(sig, html)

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
