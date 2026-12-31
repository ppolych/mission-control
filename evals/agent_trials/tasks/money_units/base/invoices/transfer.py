"""Files that come from customers' systems and go to the accountants."""
import csv

from .model import Invoice


def read_csv(path):
    """Columns: number, customer, currency, amount, paid (yes or no)."""
    with open(path, newline='', encoding='utf-8') as file:
        return [Invoice(row['number'], row['customer'], row['currency'], float(row['amount']), row['paid'] == 'yes')
                for row in csv.DictReader(file)]


def write_csv(path, invoices):
    """The accountants' layout: credit notes have a positive amount and the kind CN."""
    with open(path, 'w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)
        writer.writerow(['number', 'kind', 'currency', 'amount'])
        for invoice in invoices:
            writer.writerow([invoice.number, 'CN' if invoice.amount < 0 else 'IN', invoice.currency,
                             f'{abs(invoice.amount):.2f}'])
