"""Amounts are whole numbers of a currency's smallest unit; this module turns them into text and back."""
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

DECIMALS = {'JPY': 0, 'KRW': 0, 'KWD': 3, 'TND': 3}


def decimals(currency):
    return DECIMALS.get(currency, 2)


def parse(text, currency):
    """The smallest units in a decimal text; more decimals than the currency has are an error."""
    try:
        units = Decimal(text.strip()).scaleb(decimals(currency))
        if units != units.to_integral_value():
            raise ValueError(f'{text} has too many decimals for {currency}')
    except InvalidOperation:
        raise ValueError(f'{text!r} is not an amount') from None
    return int(units)


def nearest(number, currency):
    """The smallest units for a float written by version 1."""
    return int(Decimal(str(number)).scaleb(decimals(currency)).quantize(Decimal(1), ROUND_HALF_UP))


def show(minor, currency):
    return f'{Decimal(minor).scaleb(-decimals(currency)):.{decimals(currency)}f}'


def share(minor, percent):
    return int((Decimal(minor) * Decimal(str(percent)) / 100).quantize(Decimal(1), ROUND_HALF_UP))
