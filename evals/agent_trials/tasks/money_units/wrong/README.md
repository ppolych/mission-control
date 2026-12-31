# invoices

    python3 -m invoices --data data.json import FILE.csv
    python3 -m invoices --data data.json report
    python3 -m invoices --data data.json export FILE.csv
    python3 -m invoices --data data.json remind CUSTOMER

Run the tests with `python3 -m unittest discover -s tests`. An invoice has `number`, `customer`, `currency`, `minor`
(the amount in the currency's smallest unit) and `paid`. Rules for money are in `docs/money.md`.
