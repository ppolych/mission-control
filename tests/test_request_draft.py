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
        self.only('Return 2 from value and\nnever delete the table.', 'Return 2 from value')
        self.assertEqual(self.validate().returncode, 0)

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
        self.assertIn('no readable verdict', self.init('--contract-review', review).stderr)
        self.assertEqual(self.init('--contract-review', self.review('**' + FAITHFUL + '.**')).returncode, 0)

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
