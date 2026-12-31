from dataclasses import dataclass


@dataclass
class Invoice:
    number: str
    customer: str
    currency: str
    amount: float
    paid: bool = False


def late_fee(invoice, percent):
    """The fee for an unpaid invoice, in the invoice's currency."""
    if invoice.paid or invoice.amount < 0:
        return 0
    return round(invoice.amount * percent / 100, 2)
