from .model import late_fee
from .money import decimals, show

FEE_PERCENT = 1.5


def report(invoices):
    """Open amount per currency, one line each, sorted by currency."""
    totals = {}
    for invoice in invoices:
        if not invoice.paid:
            totals[invoice.currency] = totals.get(invoice.currency, 0) + invoice.minor
    return '\n'.join(f'{currency}: {show(total, currency)}' for currency, total in sorted(totals.items()))


def reminder(invoices, customer):
    """Text for a customer, largest amount first."""
    lines = [f'Dear {customer},']
    due = [invoice for invoice in invoices if invoice.customer == customer and not invoice.paid and invoice.minor > 0]
    for invoice in sorted(due, key=lambda invoice: -invoice.minor / 10 ** decimals(invoice.currency)):
        lines.append(f'{invoice.number}: {show(invoice.minor, invoice.currency)} {invoice.currency}'
                     f' (late fee {show(late_fee(invoice, FEE_PERCENT), invoice.currency)})')
    return '\n'.join(lines)
