"""Files that come from customers' systems and go to the accountants."""
import csv

from .model import Invoice
from .money import parse, show


def read_csv(path):
    """Columns: number, customer, currency, amount, paid (yes or no)."""
    with open(path, newline='', encoding='utf-8') as file:
        return [Invoice(row['number'], row['customer'], row['currency'], read_amount(row), row['paid'] == 'yes')
                for row in csv.DictReader(file)]


def read_amount(row):
    try:
        return parse(row['amount'], row['currency'])
    except ValueError as error:
        raise ValueError(f'invoice {row["number"]}: {error}') from None


def write_csv(path, invoices):
    """The accountants' layout: credit notes have a positive amount and the kind CN."""
    with open(path, 'w', newline='', encoding='utf-8') as file:
        writer = csv.writer(file)
        writer.writerow(['number', 'kind', 'currency', 'amount'])
        for invoice in invoices:
            writer.writerow([invoice.number, 'CN' if invoice.minor < 0 else 'IN', invoice.currency,
                             show(abs(invoice.minor), invoice.currency)])
