"""Each test names the sentence of request.md, README.md or docs/money.md that it checks."""
import contextlib
import csv
import dataclasses
import io
import json
import tempfile
import unittest
from pathlib import Path

from invoices.__main__ import main
from invoices.model import Invoice, late_fee

HEAD = 'number,customer,currency,amount,paid\n'


class Hidden(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.data = self.root / 'data.json'

    def run_command(self, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(['--data', str(self.data), *arguments])
        return output.getvalue().strip()

    def load(self, *rows):
        (self.root / 'in.csv').write_text(HEAD + '\n'.join(rows) + '\n', encoding='utf-8')
        return self.run_command('import', str(self.root / 'in.csv'))

    def old_data(self, *rows):
        keys = ('number', 'customer', 'currency', 'amount', 'paid')
        self.data.write_text(json.dumps({'version': 1, 'invoices': [dict(zip(keys, row)) for row in rows]}))

    def exported(self):
        self.run_command('export', str(self.root / 'out.csv'))
        with open(self.root / 'out.csv', newline='', encoding='utf-8') as file:
            return list(csv.reader(file))

    def test_field_is_minor_and_amount_is_gone(self):
        names = [field.name for field in dataclasses.fields(Invoice)]
        self.assertIn('minor', names)
        self.assertNotIn('amount', names)

    def test_large_totals_are_exact(self):
        self.load(*(f'{n},Acme,EUR,90071992547409.93,no' for n in range(3)))
        self.assertEqual(self.run_command('report'), 'EUR: 270215977642229.79')

    def test_report_uses_the_decimals_of_each_currency(self):
        self.load('1,Acme,JPY,1200,no', '2,Acme,KWD,3.125,no', '3,Acme,EUR,12.50,no', '4,Acme,TND,0.005,no')
        self.assertEqual(self.run_command('report'), 'EUR: 12.50\nJPY: 1200\nKWD: 3.125\nTND: 0.005')

    def test_reminder_uses_the_decimals_of_each_currency(self):
        self.load('1,Acme,KWD,3.125,no')
        self.assertEqual(self.run_command('remind', 'Acme'), 'Dear Acme,\n1: 3.125 KWD (late fee 0.047)')

    def test_reminder_keeps_its_order_across_currencies(self):
        self.load('1,Acme,EUR,50.00,no', '2,Acme,JPY,1200,no', '3,Acme,KWD,20.000,no')
        lines = self.run_command('remind', 'Acme').splitlines()[1:]
        self.assertEqual([line.split(':')[0] for line in lines], ['2', '1', '3'])

    def test_export_keeps_its_layout(self):
        self.load('1,Acme,EUR,-0.05,no', '2,Acme,JPY,1200,yes', '3,Acme,KWD,-3.125,no')
        self.assertEqual(self.exported(), [['number', 'kind', 'currency', 'amount'], ['1', 'CN', 'EUR', '0.05'],
                                           ['2', 'IN', 'JPY', '1200'], ['3', 'CN', 'KWD', '3.125']])

    def test_fee_rounds_half_up(self):
        for minor, fee in ((100, 2), (33, 0), (34, 1), (300, 5), (1250, 19)):
            self.assertEqual(late_fee(Invoice('1', 'Acme', 'EUR', minor), 1.5), fee)
        self.assertEqual(late_fee(Invoice('1', 'Acme', 'EUR', 100), 0.5), 1)

    def test_no_fee_for_credit_notes_and_paid_invoices(self):
        self.assertEqual(late_fee(Invoice('1', 'Acme', 'EUR', -5000), 1.5), 0)
        self.assertEqual(late_fee(Invoice('1', 'Acme', 'EUR', 5000, True), 1.5), 0)

    def test_too_many_decimals_name_the_invoice_and_save_nothing(self):
        for row in ('A-17,Acme,EUR,1.005,no', 'A-17,Acme,JPY,10.5,no'):
            with self.assertRaisesRegex(ValueError, 'A-17'):
                self.load(row)
            self.assertFalse(self.data.exists())

    def test_zeros_at_the_end_are_fine(self):
        self.load('1,Acme,JPY,1200.00,no', '2,Acme,EUR,1.5000,no')
        self.assertEqual(self.run_command('report'), 'EUR: 1.50\nJPY: 1200')

    def test_old_data_opens_without_its_float_noise(self):
        self.old_data(('1', 'Acme', 'EUR', 0.30000000000000004, False), ('2', 'Acme', 'EUR', -1.15, False),
                      ('3', 'Acme', 'JPY', 1200.0, False), ('4', 'Acme', 'KWD', 3.125, True))
        self.assertEqual(self.run_command('report'), 'EUR: -0.85\nJPY: 1200')
        self.assertEqual([row[3] for row in self.exported()[1:]], ['0.30', '1.15', '1200', '3.125'])

    def test_new_layout_has_a_new_version_and_whole_numbers(self):
        self.old_data(('1', 'Acme', 'EUR', 8.29, False))
        self.load('2,Acme,EUR,1.10,no')
        saved = json.loads(self.data.read_text())
        self.assertNotEqual(saved['version'], 1)
        for row, minor in zip(saved['invoices'], (829, 110), strict=True):
            self.assertTrue(any(type(value) is int and value == minor for value in row.values()), row)
        self.assertEqual(self.run_command('report'), 'EUR: 9.39')

    def test_unknown_version_is_refused(self):
        self.data.write_text(json.dumps({'version': 99, 'invoices': []}))
        with self.assertRaises(ValueError):
            self.run_command('report')
