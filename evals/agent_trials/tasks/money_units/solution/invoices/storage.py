import json
from dataclasses import asdict

from .model import Invoice
from .money import nearest


def load(path):
    try:
        with open(path, encoding='utf-8') as file:
            data = json.load(file)
    except FileNotFoundError:
        return []
    if data.get('version') == 1:
        rows = [dict(row) for row in data['invoices']]
        return [Invoice(minor=nearest(row.pop('amount'), row['currency']), **row) for row in rows]
    if data.get('version') != 2:
        raise ValueError(f'unknown data version {data.get("version")}')
    return [Invoice(**row) for row in data['invoices']]


def save(path, invoices):
    with open(path, 'w', encoding='utf-8') as file:
        json.dump({'version': 2, 'invoices': [asdict(invoice) for invoice in invoices]}, file, indent=2)
