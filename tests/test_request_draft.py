"""What drafting accepts as accounting for the request, and which contract review belongs to a draft."""
import json
import re

from decided_template import undecided_panel
from test_draft_in_mission import ROOT
import test_request_text
from test_request_text import DIFFERS, FAITHFUL


class Fixture(test_request_text.RequestText):
    def only(self, text, quote='Return 2.'):
        self.draft['request'] = {'text': text}
        self.draft['acceptance'][0]['quotes'] = [quote]

    def named(self, text, part, quote='Return 2.'):
        self.only(text, quote)
        result = self.validate()
        self.assertEqual(result.returncode, 2, text)
        self.assertIn('\n- ' + part, result.stderr, text)


# The fixture's own tests run in test_request_text.
for name in [name for name in dir(Fixture) if name.startswith('test_')]:
    setattr(Fixture, name, None)


class Parts(Fixture):
    def test_every_list_style_and_line_is_a_part(self):
        for text in ('Do this:\n\u2022 Return 2.\n\u2022 never delete the table', 'a) Return 2.\nb) never delete the table',
                     '(1) Return 2.\n(2) never delete the table', 'Return 2.\nNever delete the table',
                     '**Return 2.** Never delete the table.', 'Say "Return 2." Never delete the table.'):
            self.only(text)
            result = self.validate()
            self.assertEqual(result.returncode, 2, text)
            self.assertRegex(result.stderr, '(?i)- .*never delete the table')

    def test_lines_without_punctuation_are_parts_but_a_wrapped_sentence_is_one(self):
        self.named('Return 2\nNever delete the table', 'Never delete the table', 'Return 2')
        self.named('can you fix value()\nreturn 2 instead of 1\ndo not touch the database', 'do not touch the database', 'return 2 instead of 1')
        long = 'Return 2 from value() for every caller that asks for the number, and'
        wrapped = long + '\ndo the same for all of the callers in other modules that import it\nwithout a new argument.'
        self.accepted(wrapped, 'Return 2 from value()')
        self.named(long.removesuffix(', and') + '\nnever delete the table', 'never delete the table', 'Return 2 from value()')

    def accepted(self, text, *found, background=()):
        self.only(text)
        self.draft['acceptance'][0]['quotes'] = list(found)
        self.draft['request']['background'] = list(background)
        result = self.validate()
        self.assertEqual(result.returncode, 0, text + result.stderr)

    def test_a_short_exact_quote_accounts_for_its_part(self):
        self.accepted('todo:\n- fix lint\n- run tests', 'fix lint', 'run tests', background=['todo:'])
        self.accepted('Add tests. Keep the name. Thanks!', 'Add tests', 'Keep the name', background=['Thanks'])
        self.accepted('update a.py, b.py and c.py', 'a.py', 'b.py', 'c.py')
        self.accepted('please also run lint after that.', 'run lint')
        self.accepted('_Never delete the table_', 'Never delete the table')
        self.accepted('\u8bf7\u628avalue()\u6539\u6210\u8fd4\u56de2\u800c\u4e0d\u662f\u8fd4\u56de1\u3002', 'value()\u6539\u6210\u8fd4\u56de2')
        self.accepted('a. Return 2.\nb. Keep the name.', 'Return 2.', 'Keep the name.')
        self.accepted('Use a linter, e.g. ruff, for this.', 'Use a linter')

    def test_code_marks_may_be_left_out_of_a_quote(self):
        self.accepted('`value()` in `app.py` returns 1.\nMake it return 2.', 'value() in app.py returns 1', 'Make it return 2.')
        self.named('Return 2 always. Never delete the `customers` table.', 'Never delete the `customers` table.', 'Return 2 `always`')
        self.only('Return 2 always.', 'Return `3` always.')
        self.assertIn('AC-1 quotes are not in the request', self.validate().stderr)
        for quote in ('`` `', '`'):
            self.only('Return `2` always.', quote)
            self.assertIn('AC-1 quotes are not in the request', self.validate().stderr)

    def test_no_layout_hides_a_demand(self):
        for text, part, quote in (
                ('```npm test``` must pass.\nNever delete the table.', 'Never delete the table.', 'must pass'),
                ('Return 2.\n```\nnever closed\nNever delete the table.', 'Never delete the table.', 'Return 2.'),
                ('```\nReturn 2.\nNever delete the table.\n```', 'Never delete the table.', 'Return 2.'),
                ('Please do this:\n```text\nReturn 2 always.\nNever delete the table.\n```', 'Never delete the table.', 'Return 2 always'),
                ('| Rule | Rank |\n| --- | --- |\n| Never delete it | high |\n| Return 2 | low |', '| Never delete it | high |', 'Rule | Rank'),
                ('Please do this:\n```plaintext\nReturn 2 always.\nNever delete the table.\n```', 'Never delete the table.', 'Return 2 always'),
                ('Please do this:\n```text title=x\nReturn 2 always.\nNever delete it.\n```', 'Never delete it.', 'Return 2 always'),
                ('Return 2 always.\n```Never delete the table', 'Never delete the table', 'Return 2 always.'),
                ('Return 2 always. Never delete the customers table.', 'Never delete the customers table.', 'customers'),
                ('Return 2 always. Never delete the `customers` table.', 'Never delete the `customers` table.', '`customers`'),
                ('Return 2 always. Rename the widget.', 'Rename the widget.', 'Rename'),
                ('Fix lint, types, etc. Never delete the table.', 'Never delete the table.', 'Fix lint'),
                ('Please do this:\n  Return 2 always\n  Never delete the table', 'Never delete the table', 'Return 2 always'),
                ('- Return 2 always\n  Never delete the table', 'Never delete the table', 'Return 2 always'),
                ('| rule |\n| --- |\n| Return 2 always |\n| Never delete it |', '| Never delete it |', 'Return 2 always'),
                ('\u0939\u0930 \u092c\u093e\u0930 \u0926\u094b\u0964 \u0915\u092d\u0940 \u0928 \u0939\u091f\u093e\u0913\u0964',
                 '\u0915\u092d\u0940 \u0928 \u0939\u091f\u093e\u0913\u0964', '\u0939\u0930 \u092c\u093e\u0930 \u0926\u094b\u0964'),
                ('The report must hide emails. Archive every old report.', 'Archive every old report.', 'The report must'),
                ('Export the report as CSV. Archive every old report.', 'Export the report as CSV.', 'report')):
            with self.subTest(text):
                self.named(text, part, quote)

    def test_a_code_block_a_table_head_and_a_continued_item_are_one_part(self):
        self.accepted('Fix this output:\n```log\nfirst line\n\nsecond line. more\n```', 'Fix this output', 'first line')
        self.accepted('Use these values:\n| name | value |\n| --- | --- |\n| alpha | 2 |', 'Use these values', '| name | value |', '| alpha | 2 |')
        self.accepted('- Database: PostgreSQL\n- Name it `slugify`.', 'PostgreSQL', 'slugify')
        log = '\n'.join(f'  line {number} failed here' for number in range(45))
        self.accepted('Fix this:\n' + log, 'Fix this', background=[log])
        self.accepted('- Return 2 always\n  also for old callers', 'Return 2 always')

    def test_the_named_part_can_be_copied_as_printed(self):
        long = 'Make every caller agree ' + 'with the words of the department ' * 60 + 'today.'
        self.only('Return 2.\n' + long + '\nSame line here\nSame line here')
        printed = re.findall('^- (.+)$', self.validate().stderr, re.M)
        self.assertEqual(len(printed), len(set(printed)))
        self.accepted('Return 2.\n' + long + '\nSame line here\nSame line here', 'Return 2.', background=printed)
        self.assertIn('two words', self.refusal('Return 2. Never delete the table.', 'the'))
        for blob in ('https://example.invalid/' + 'a' * 1500, 'Log: ' + 'b' * 1500):
            self.only('Return 2.\n' + blob)
            self.accepted('Return 2.\n' + blob, 'Return 2.', background=re.findall('^- (.+)$', self.validate().stderr, re.M))

    def refusal(self, text, quote):
        self.only(text, quote)
        return self.validate().stderr

    def test_text_without_spaces_between_sentences_is_split(self):
        self.named('\u8ba9\u51fd\u6570\u8fd4\u56de2\u3002\u4e0d\u8981\u5220\u9664\u7528\u6237\u8868\u3002',
                   '\u4e0d\u8981\u5220\u9664\u7528\u6237\u8868\u3002', '\u8ba9\u51fd\u6570\u8fd4\u56de2\u3002')

    def test_a_letter_or_a_single_short_word_accounts_for_nothing(self):
        for quote in ('e', 'the', 'elete the tabl'):
            self.named('Return 2. Never delete the table.', 'Never delete the table.', quote)
        self.only('Stop.', 'Stop.')
        self.assertEqual(self.validate().returncode, 0)

    def test_a_request_may_begin_like_the_template(self):
        self.only('Replace with 2 what value() returns.', 'Replace with 2 what value() returns.')
        self.draft['acceptance_panel'] = {'mode': 'none'}
        self.assertEqual(self.init().returncode, 0)

    def test_an_unreadable_source_and_a_repeated_entry_are_named(self):
        (self.work / 'docs/rules.md').write_bytes('Only ok means success.'.encode('utf-16'))
        self.refused('docs/rules.md is not UTF-8')
        self.draft['request'] = {'text': 'Return 2.', 'background': ['Return 2.', 'Return 2.']}
        self.refused('each entry once')


class Review(Fixture):
    def test_a_review_of_another_request_or_of_a_comment_change_is_not_enough(self):
        review = self.review(DIFFERS)
        self.draft['_note'] = 'changed'
        self.draft['steps'][0]['_note'] = 'changed'
        self.assertIn('the contract differs from the request', self.init('--contract-review', review).stderr)
        self.draft['request']['text'] += ' Now return 3.'
        self.draft['request']['background'].append('Now return 3.')
        self.assertIn('another request', self.init('--contract-review', review).stderr)
        self.assertIn('another request', self.init('--contract-review', self.review(DIFFERS, '0' * 12)).stderr)

    def test_a_pass_with_a_reservation_is_not_a_pass(self):
        review = self.review(FAITHFUL + ' - except that AC-1 contradicts the request')
        self.assertIn('nothing may follow FAITHFUL', self.init('--contract-review', review).stderr)
        self.assertIn('Add nothing after FAITHFUL', self.contract_brief())
        for line in ('CONTRACT: **DIFFERS** - AC-1 says 3', '**CONTRACT:** DIFFERS - AC-1 says 3\n```'):
            self.assertIn('AC-1 says 3', self.init('--contract-review', self.review(line)).stderr)
        self.assertEqual(self.init('--contract-review', self.review('**CONTRACT:** FAITHFUL.\n```')).returncode, 0)

    def test_a_review_made_before_revise_is_for_the_revised_draft(self):
        self.assertEqual(self.init('--contract-review', self.review(FAITHFUL)).returncode, 0)
        self.draft['mission'] += ' again'
        for verdict, code in ((FAITHFUL, 0), (DIFFERS, 2)):
            with self.subTest(verdict):
                review, target = self.review(verdict), str(self.work / ('.mission/rev' + str(code)))
                self.ok('revise', '--contract', self.save(), '--destination', target, '--reason', 'Wording')
                result = self.call('init', '--mission', target, '--workspace', str(self.work), '--contract-review', review)
                self.assertEqual(result.returncode, code, result.stderr)

    def test_the_brief_names_the_workspace(self):
        text = self.ok('brief', '--role', 'contract', '--contract', self.save(), '--workspace', str(self.work)).stdout
        self.assertIn(str(self.work), text)

    def test_the_advised_command_runs_as_printed(self):
        import shlex
        name = self.save('my draft.json')
        root = self.work / 'other root'
        note = self.call('validate', '--contract', name, '--mission', str(root)).stderr
        argv = shlex.split(re.search(r'next \(advisory\): (.+?) -- ', note).group(1))
        self.ok(*argv)
        self.assertEqual(len(list((root / 'briefs').iterdir())), 1)
        (self.work / 'reply file.txt').write_text(f'DRAFT: {self.ticket()}\n{DIFFERS}\n', encoding='utf-8')
        self.draft['mission'] += ' as asked'
        note = self.call('validate', '--contract', self.save(name), '--mission', str(root)).stderr
        argv = shlex.split(re.search(r'next \(advisory\): (.+?) -- ', note).group(1))
        self.ok(*['reply file.txt' if part == 'REPLY_FILE' else part for part in argv])
        self.assertTrue((root / 'state/progress.json').exists())

    def test_a_changed_revision_draft_is_led_through_revise(self):
        self.assertEqual(self.init('--contract-review', self.review(FAITHFUL)).returncode, 0)
        self.draft['mission'] += ' again'
        self.ok('brief', '--role', 'contract', '--contract', self.save(), '--save')
        self.draft['mission'] += ' and again'
        self.assertIn('next (advisory): revise --contract', self.call('validate', '--contract', self.save()).stderr)
        result = self.ok('revise', '--contract', self.save(), '--destination', '.mission/r2', '--reason', 'Wording')
        self.assertIn('--contract-review REPLY_FILE', result.stderr)

    def ticket(self):
        return re.search(r'DRAFT: ([0-9a-f]{12})', self.contract_brief()).group(1)

    def test_a_linked_mission_root_keeps_its_briefs(self):
        real = self.work.parent / 'real mission'
        real.mkdir()
        (self.work / '.mission/draft-contract.json').unlink()
        (self.work / '.mission').rmdir()
        (self.work / '.mission').symlink_to(real)
        self.ok('brief', '--role', 'contract', '--contract', self.save(), '--save')
        self.draft['mission'] += ' as asked'
        self.assertIn('after its one review', self.validate().stderr)


class Init(Fixture):
    def test_a_contract_placed_by_hand_is_checked_too(self):
        self.save('.mission/contract.json')
        self.draft['acceptance'][0]['quotes'] = ['words nobody wrote']
        self.save('.mission/contract.json')
        self.assertIn('not in the request', self.call('init', '--workspace', str(self.work)).stderr)
        template = undecided_panel((ROOT / 'templates/small-fix-contract.json').read_text(encoding='utf-8'))
        (self.work / '.mission/contract.json').write_text(template, encoding='utf-8')
        self.assertIn('template text is still in', self.call('init', '--workspace', str(self.work)).stderr)

    def test_a_grep_check_prints_nothing_while_drafting(self):
        self.draft['steps'][0]['verify'].append(['grep', 'return 2', 'app.py'])
        self.assertEqual(self.validate().stdout, '')
        self.assertIsInstance(json.loads(self.call('validate', '--advisory', '--contract', self.save()).stdout), dict)
        self.assertTrue(self.contract_brief().startswith('You compare'))
