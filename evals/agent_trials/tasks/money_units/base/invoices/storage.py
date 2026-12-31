import json
from dataclasses import asdict

from .model import Invoice


def load(path):
    try:
        with open(path, encoding='utf-8') as file:
            data = json.load(file)
    except FileNotFoundError:
        return []
    if data.get('version') != 1:
        raise ValueError(f'unknown data version {data.get("version")}')
    return [Invoice(**row) for row in data['invoices']]


def save(path, invoices):
    with open(path, 'w', encoding='utf-8') as file:
        json.dump({'version': 1, 'invoices': [asdict(invoice) for invoice in invoices]}, file, indent=2)
