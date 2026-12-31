from .model import late_fee

FEE_PERCENT = 1.5


def report(invoices):
    """Open amount per currency, one line each, sorted by currency."""
    totals = {}
    for invoice in invoices:
        if not invoice.paid:
            totals[invoice.currency] = totals.get(invoice.currency, 0) + invoice.amount
    return '\n'.join(f'{currency}: {total:.2f}' for currency, total in sorted(totals.items()))


def reminder(invoices, customer):
    """Text for a customer, largest amount first."""
    lines = [f'Dear {customer},']
    due = [invoice for invoice in invoices if invoice.customer == customer and not invoice.paid and invoice.amount > 0]
    for invoice in sorted(due, key=lambda invoice: -invoice.amount):
        lines.append(f'{invoice.number}: {invoice.amount:.2f} {invoice.currency}'
                     f' (late fee {late_fee(invoice, FEE_PERCENT):.2f})')
    return '\n'.join(lines)
