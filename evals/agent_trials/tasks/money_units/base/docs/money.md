# Money

Most currencies have 100 smallest units. JPY and KRW have none, so their smallest unit is 1. KWD and TND have 1000.
Amounts are shown with exactly as many decimals as the currency has: `12.50 EUR`, `1200 JPY`, `3.125 KWD`.

An imported amount with more decimals than its currency has is an error (`ValueError` that names the invoice), never
rounded silently. Zeros at the end do not count as decimals: `1200.00 JPY` is fine.

Amounts are negative for credit notes.

A late fee is a percentage of the amount, rounded half up in the size of the number: a fee of 0.5 cents is 1 cent. Credit
notes and paid invoices have no fee.

## Data file

The current version writes `{"version": 1, "invoices": [...]}` with `amount` as a decimal number. Such a number can carry
float noise, such as `0.30000000000000004`: it stands for the nearest amount that the currency has. A new layout gets a
new version number, so that the old program refuses it instead of misreading it. An unknown version is a `ValueError`.
