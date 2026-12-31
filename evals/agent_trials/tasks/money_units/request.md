Totals are sometimes wrong by a cent because amounts are floats. Change the project so that amounts are whole numbers of
the currency's smallest unit everywhere: `Invoice.amount` becomes `Invoice.minor`, an `int`. `docs/money.md` has the rules.

The commands, the layout of the import and export files, and the wording and order of the report and the reminder stay as
they are; only the amounts in them follow the rules. Data saved by the current version must still open. Update the
documentation and add tests. Use the standard library only.
