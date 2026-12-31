import argparse
import sys

from decimal import Decimal

from . import money, report, storage, transfer


def total(invoices):
    amounts = [Decimal(money.show(invoice.minor, invoice.currency)) for invoice in invoices]
    return f'{sum(amounts, Decimal(0)):.2f}'


def main(argv=None):
    parser = argparse.ArgumentParser(prog='invoices')
    parser.add_argument('--data', default='data.json')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('import').add_argument('file')
    commands.add_parser('export').add_argument('file')
    commands.add_parser('report')
    commands.add_parser('remind').add_argument('customer')
    args = parser.parse_args(argv)
    invoices = storage.load(args.data)
    if args.command == 'import':
        known = {invoice.number for invoice in invoices}
        new = [invoice for invoice in transfer.read_csv(args.file) if invoice.number not in known]
        storage.save(args.data, invoices + new)
        print(f'{len(new)} imported, {total(new)} in total')
    elif args.command == 'export':
        transfer.write_csv(args.file, invoices)
    elif args.command == 'report':
        print(report.report(invoices))
    else:
        print(report.reminder(invoices, args.customer))


if __name__ == '__main__':
    sys.exit(main())
