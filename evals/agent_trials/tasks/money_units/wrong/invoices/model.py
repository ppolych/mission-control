from dataclasses import dataclass

from .money import share


@dataclass
class Invoice:
    number: str
    customer: str
    currency: str
    minor: int
    paid: bool = False


def late_fee(invoice, percent):
    """The fee for an unpaid invoice, in the currency's smallest unit."""
    if invoice.paid or invoice.minor < 0:
        return 0
    return share(invoice.minor, percent)
