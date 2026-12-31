import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from invoices.__main__ import main

ROWS = 'number,customer,currency,amount,paid\n1,Acme,EUR,12.50,no\n2,Acme,EUR,100.00,no\n3,Bolt,EUR,7.25,yes\n'


class Commands(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / 'in.csv').write_text(ROWS, encoding='utf-8')

    def run_command(self, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(['--data', str(self.root / 'data.json'), *arguments])
        return output.getvalue().strip()

    def test_import_report_and_reminder(self):
        self.assertEqual(self.run_command('import', str(self.root / 'in.csv')), '3 imported, 119.75 in total')
        self.assertEqual(self.run_command('report'), 'EUR: 112.50')
        self.assertEqual(self.run_command('remind', 'Acme'),
                         'Dear Acme,\n2: 100.00 EUR (late fee 1.50)\n1: 12.50 EUR (late fee 0.19)')
