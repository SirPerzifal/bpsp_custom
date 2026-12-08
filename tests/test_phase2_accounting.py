from odoo.tests.common import TransactionCase


class TestPhase2Accounting(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.anglo_saxon_accounting = True

        Account = cls.env['account.account']
        Journal = cls.env['account.journal']

        cls.acc_bank_bca = Account.search([('code', '=', '100205'), ('company_ids', 'in', [cls.company.id])], limit=1) or Account.create({
            'code': '100205',
            'name': 'Bank BCA 202-4',
            'account_type': 'asset_cash',
            'company_ids': [(4, cls.company.id)],
        })
        cls.acc_inv = Account.search([('code', '=', '120100'), ('company_ids', 'in', [cls.company.id])], limit=1) or Account.create({
            'code': '120100',
            'name': 'Persediaan Material Konstruksi',
            'account_type': 'asset_current',
            'company_ids': [(4, cls.company.id)],
        })
        cls.acc_dp = Account.search([('code', '=', '100402'), ('company_ids', 'in', [cls.company.id])], limit=1) or Account.create({
            'code': '100402',
            'name': 'Uang Muka Pembelian (Supplier DP)',
            'account_type': 'asset_prepayments',
            'reconcile': True,
            'company_ids': [(4, cls.company.id)],
        })
        cls.acc_income = Account.search([('account_type', '=', 'income'), ('company_ids', 'in', [cls.company.id])], limit=1) or Account.create({
            'code': '400100',
            'name': 'Pendapatan Jasa Konstruksi',
            'account_type': 'income',
            'company_ids': [(4, cls.company.id)],
        })

        cls.journal_bca = Journal.search([('code', '=', 'BCA'), ('company_id', '=', cls.company.id)], limit=1) or Journal.create({
            'name': 'Bank BCA 202-4',
            'code': 'BCA',
            'type': 'bank',
            'default_account_id': cls.acc_bank_bca.id,
            'company_id': cls.company.id,
        })
        cls.stock_journal = Journal.search([('type', '=', 'general'), ('company_id', '=', cls.company.id)], limit=1)
        cls.company.account_stock_valuation_id = cls.acc_inv
        if cls.stock_journal:
            cls.company.account_stock_journal_id = cls.stock_journal

        cls.categ_mat = cls.env['product.category'].create({
            'name': 'Material Konstruksi Phase 2 Test',
            'property_cost_method': 'average',
            'property_valuation': 'periodic',
            'property_stock_valuation_account_id': cls.acc_inv.id,
        })
        cls.cement = cls.env['product.product'].create({
            'name': 'Semen Test Phase 2',
            'type': 'consu',
            'is_storable': True,
            'categ_id': cls.categ_mat.id,
            'standard_price': 100000.0,
            'list_price': 100000.0,
        })
        cls.vendor = cls.env['res.partner'].create({'name': 'Supplier Semen Test', 'supplier_rank': 1})
        cls.pt_bcp = cls.env['res.partner'].create({'name': 'PT BCP Test', 'customer_rank': 1})

    def _inv_balance(self):
        lines = self.env['account.move.line'].search([
            ('account_id', '=', self.acc_inv.id),
            ('parent_state', '=', 'posted'),
        ])
        return sum(lines.mapped('debit')) - sum(lines.mapped('credit'))

    def test_01_bill_and_payment_before_partial_receipt(self):
        """TC-ACC-01: Bill & Payment before Receipt must keep Inventory Asset at 0 until physical receipt."""
        initial_bal = self._inv_balance()

        # Disable 2-step RFQ gate for direct PO test
        self.company.bpsp_require_rfq_for_po = False

        po = self.env['purchase.order'].create({
            'partner_id': self.vendor.id,
            'order_line': [(0, 0, {
                'product_id': self.cement.id,
                'product_qty': 100.0,
                'price_unit': 100000.0,
                'tax_ids': [(5, 0, 0)],
            })],
        })
        po.button_confirm()
        self.assertEqual(self.cement.qty_available, 0.0)

        # Create & post Vendor Bill BEFORE receipt (supplier bills 100 bags upfront)
        po.action_create_invoice()
        bill = po.invoice_ids[0]
        bill.invoice_date = '2026-04-01'
        bill.invoice_line_ids[0].quantity = 100.0
        bill.action_post()

        # Register payment from Bank BCA
        self.env['account.payment.register'].with_context(
            active_model='account.move',
            active_ids=bill.ids,
        ).create({
            'journal_id': self.journal_bca.id,
            'payment_date': '2026-04-01',
        }).action_create_payments()

        self.assertIn(bill.payment_state, ('in_payment', 'paid'))
        # Inventory Asset must STILL be unchanged (0) before physical receipt!
        self.assertEqual(self._inv_balance(), initial_bal)
        self.assertEqual(self.cement.qty_available, 0.0)

        # Validate partial receipt of 60 bags
        picking = po.picking_ids[0]
        picking.move_ids[0].quantity = 60.0
        res = picking.button_validate()
        if isinstance(res, dict) and res.get('res_model') == 'stock.backorder.confirmation':
            self.env['stock.backorder.confirmation'].with_context(res['context']).create({}).process()

        self.assertEqual(self.cement.qty_available, 60.0)
        self.assertEqual(self.cement.total_value, 6000000.0)

    def test_02_supplier_dp_bill_and_pt_bcp_customer_invoice(self):
        """TC-ACC-02 & TC-ACC-03: Supplier DP Bill to Uang Muka Pembelian + PT BCP Customer Invoice."""
        dp_bill = self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': self.vendor.id,
            'invoice_date': '2026-04-02',
            'invoice_line_ids': [(0, 0, {
                'name': 'DP Pembelian Semen 20%',
                'account_id': self.acc_dp.id,
                'quantity': 1.0,
                'price_unit': 2000000.0,
            })],
        })
        dp_bill.action_post()
        self.assertEqual(dp_bill.state, 'posted')
        self.assertTrue(dp_bill.line_ids.filtered(lambda l: l.account_id == self.acc_dp and l.debit == 2000000.0))

        # Customer Invoice BPSP -> PT BCP
        cust_inv = self.env['account.move'].create({
            'move_type': 'out_invoice',
            'partner_id': self.pt_bcp.id,
            'invoice_date': '2026-04-05',
            'invoice_line_ids': [(0, 0, {
                'name': 'Termin 1 Pembangunan Unit Blok A',
                'account_id': self.acc_income.id,
                'quantity': 1.0,
                'price_unit': 100000000.0,
            })],
        })
        cust_inv.action_post()
        self.assertEqual(cust_inv.state, 'posted')
        self.assertEqual(cust_inv.amount_total, 100000000.0)
