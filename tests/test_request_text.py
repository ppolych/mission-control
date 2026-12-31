"""The user's own words stay in the contract, every criterion quotes them, and reviewers judge against them."""
import json
import re

from test_acceptance_panel import DRAFT, PanelFixture
from test_draft_in_mission import ROOT

TEXT = 'Make value() return 2.\nAn exception from `probe` counts as a failed try. Keep the name.'
FAITHFUL, DIFFERS = 'CONTRACT: FAITHFUL', 'CONTRACT: DIFFERS - AC-1 raises where the request counts a failed try'


class RequestText(PanelFixture):
    def setUp(self):
        super().setUp()
        self.repository()
        (self.work / 'docs').mkdir()
        (self.work / 'docs/rules.md').write_text('Only the status `ok`\nmeans success.\n', encoding='utf-8')
        self.draft = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        self.draft['request'] = {'text': TEXT, 'sources': ['docs/rules.md'], 'background': ['Keep the name.']}
        self.draft['acceptance'][0]['quotes'] = ['Make value() return 2.', 'counts as a failed try', 'Only the status `ok`']
        self.draft['acceptance_panel'] = {'mode': 'enforce', 'skeptics': 1, 'review': False}

    def save(self, name='.mission/draft-contract.json'):
        path = self.work / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(self.draft), encoding='utf-8')
        return name

    def validate(self):
        return self.call('validate', '--contract', self.save())

    def refused(self, mention):
        result = self.validate()
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(mention, result.stderr)

    def contract_brief(self):
        return self.ok('brief', '--role', 'contract', '--contract', self.save()).stdout

    def review(self, verdict, draft=None):
        draft = draft or re.search(r'DRAFT: ([0-9a-f]{12})', self.contract_brief()).group(1)
        path = self.work / '.mission/replies/contract.txt'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f'I compared them.\nDRAFT: {draft}\n{verdict}\n', encoding='utf-8')
        return '.mission/replies/contract.txt'

    def init(self, *extra):
        return self.call('init', '--contract', self.save(), *extra)

    def test_a_quote_may_wrap_and_may_come_from_a_source(self):
        self.draft['acceptance'][0]['quotes'] = ['Make value()', 'Only the status `ok` means success.', 'counts as a   failed try']
        self.assertEqual(self.validate().returncode, 0, self.validate().stderr)

    def test_a_paraphrase_is_not_a_quote(self):
        self.draft['acceptance'][0]['quotes'] = ['An exception from `probe` reaches the caller']
        self.refused('not in the request')

    def test_all_problems_are_named_at_once(self):
        self.draft['acceptance'][0]['quotes'] = ['Make value() return 2.', 'counts as a success']
        error = self.validate().stderr
        for expected in ('counts as a success', 'nothing quotes docs/rules.md', 'counts as a failed try.'):
            self.assertIn(expected, error)

    def test_every_criterion_says_what_it_comes_from(self):
        del self.draft['acceptance'][0]['quotes']
        self.refused('AC-1 needs quotes')

    def test_a_corrected_draft_is_not_sent_to_a_second_review(self):
        brief = ('brief', '--role', 'contract', '--save', '--contract')
        self.assertIn('brief --role contract', self.validate().stderr)
        self.assertNotIn('next (advisory)', self.ok(*brief, self.save()).stderr)
        self.assertIn('brief --role contract', self.validate().stderr)
        self.draft['mission'] += ' as asked'
        refusal = self.call(*brief, self.save())
        self.assertEqual(refusal.returncode, 2)
        for note in (self.validate().stderr, refusal.stderr):
            self.assertIn('init with --contract-review and that same reply', note)
            self.assertNotIn('brief --role contract', note)

    def test_quotes_need_a_request(self):
        del self.draft['request']
        self.refused('quotes need a request')

    def test_a_malformed_request_is_refused(self):
        for value in ('text', {}, {'text': ' '}, {'text': TEXT, 'more': 1}, {'text': TEXT, 'sources': ['../x']},
                      {'text': TEXT, 'readings': [{'quote': 'Keep the name.'}]}):
            self.draft['request'] = value
            self.assertEqual(self.validate().returncode, 2, value)

    def test_a_missing_or_linked_source_is_refused(self):
        self.draft['request']['sources'] = ['docs/none.md']
        self.refused('docs/none.md')
        (self.work / 'docs/link.md').symlink_to('rules.md')
        self.draft['request']['sources'] = ['docs/link.md']
        self.refused('docs/link.md')

    def test_every_part_of_the_request_is_accounted_for(self):
        self.assertEqual(self.validate().returncode, 0, self.validate().stderr)
        self.draft['acceptance'][0]['quotes'].remove('counts as a failed try')
        self.refused('An exception from `probe` counts as a failed try.')
        self.assertNotIn('Make value() return 2.', self.validate().stderr)

    def test_list_numbers_and_other_languages(self):
        self.draft['request']['text'] = TEXT + '\n\n1. Écris des tests.\n2. Ne change pas le nom ; garde-le.\n\n---\n'
        result = self.validate()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.count('\n- '), 3, result.stderr)
        self.draft['acceptance'][0]['quotes'] += ['Écris des tests.', 'Ne change pas le nom ; garde-le.']
        self.assertEqual(self.validate().returncode, 0, self.validate().stderr)

    def test_a_reading_covers_the_words_it_explains(self):
        del self.draft['request']['background']
        self.refused('Keep the name.')
        self.draft['request']['readings'] = [{'quote': 'Keep the name.', 'reading': 'The function stays value()'}]
        self.assertEqual(self.validate().returncode, 0, self.validate().stderr)
        self.draft['request']['readings'][0]['quote'] = 'Keep its name.'
        self.refused('not in the request')

    def test_a_source_that_nothing_quotes_is_refused(self):
        self.draft['acceptance'][0]['quotes'].pop()
        self.refused('nothing quotes docs/rules.md')

    def test_a_strict_draft_without_a_panel_says_that_nobody_else_judges(self):
        self.assertNotIn('who judges', self.validate().stderr)
        del self.draft['acceptance_panel']
        self.assertIn('who judges', self.validate().stderr)

    def test_the_template_leaves_the_panel_to_decide(self):
        template = json.loads((ROOT / 'templates/small-fix-contract.json').read_text(encoding='utf-8'))
        self.draft['acceptance_panel'] = template['acceptance_panel']
        self.assertEqual(self.validate().returncode, 0)
        refused = self.init()
        self.assertEqual(refused.returncode, 2)
        self.assertIn('acceptance_panel.mode', refused.stderr)
        self.draft['request']['text'] = 'Replace with the user\'s whole request ' + TEXT
        self.draft['request']['background'].append('Replace with the user\'s whole request')
        self.assertIn('request.text', self.init().stderr)

    def test_a_decision_for_no_panel_is_kept_and_asks_for_nothing(self):
        self.draft['acceptance_panel'] = {'mode': 'none'}
        self.assertEqual(self.init().returncode, 0)
        self.assertIsNone(json.loads(self.ok('handoff').stdout)['completion_summary']['acceptance_panel'])
        self.draft['acceptance_panel'] = {'mode': 'none', 'skeptics': 3}
        self.assertEqual(self.validate().returncode, 2)

    def test_the_contract_brief_needs_no_mission_and_shows_both_sides(self):
        text = self.contract_brief()
        for expected in ('counts as a failed try', 'docs/rules.md', 'AC-1', 'Make value() return 2.', FAITHFUL, 'background', 'Keep the name.'):
            self.assertIn(expected, text)
        self.assertFalse((self.work / '.mission/state').exists())
        saved = self.ok('brief', '--role', 'contract', '--contract', self.save(), '--save').stdout
        self.assertIn('FILE: ', saved)

    def test_an_enforced_panel_asks_for_the_review_before_the_contract_freezes(self):
        refused = self.init()
        self.assertEqual(refused.returncode, 2)
        self.assertIn('--role contract', refused.stderr)
        self.assertFalse((self.work / '.mission/contract.json').exists())
        accepted = self.init('--contract-review', self.review(FAITHFUL))
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads(self.checkpoint())['contract_review']['verdict'], 'faithful')

    def test_one_review_is_enough_after_a_correction(self):
        review = self.review(DIFFERS)
        refused = self.init('--contract-review', review)
        self.assertEqual(refused.returncode, 2)
        self.assertIn('raises where the request', refused.stderr)
        self.assertFalse((self.work / '.mission/contract.json').exists())
        self.draft['acceptance'][0]['description'] += ', and an exception counts as a failed try'
        accepted = self.init('--contract-review', review)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        recorded = json.loads(self.checkpoint())['contract_review']
        self.assertEqual(recorded['verdict'], 'corrected')
        self.assertIn('raises where the request', recorded['gap'])

    def test_an_unreadable_review_or_a_pass_for_another_draft_is_refused(self):
        old = self.review(FAITHFUL)
        self.draft['acceptance'][0]['description'] += ' always'
        self.assertIn('another version of the draft', self.init('--contract-review', old).stderr)
        self.assertIn('no readable verdict', self.init('--contract-review', self.review('looks fine')).stderr)
        self.assertFalse((self.work / '.mission/contract.json').exists())

    def test_without_an_enforced_panel_the_review_is_optional(self):
        del self.draft['acceptance_panel']
        result = self.init()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('contract_review', json.loads(self.checkpoint()))

    def test_every_reviewer_sees_the_request_and_that_it_wins(self):
        self.init('--contract-review', self.review(FAITHFUL))
        self.ok('start', '--step', 'fix')
        for role, extra in (('skeptic', ()), ('reviewer', ()), ('tester', ('--step', 'fix')), ('worker', ('--step', 'fix'))):
            text = self.ok('brief', '--role', role, *extra).stdout
            self.assertIn('counts as a failed try', text, role)
            self.assertIn('the request wins', text, role)
            self.assertIn('docs/rules.md', text, role)

    def test_a_contract_without_a_request_keeps_its_brief(self):
        for name in ('request', 'acceptance_panel'):
            del self.draft[name]
        del self.draft['acceptance'][0]['quotes']
        self.assertEqual(self.init().returncode, 0)
        self.assertNotIn('the request wins', self.ok('brief', '--role', 'skeptic').stdout)

    def test_the_review_flag_is_only_for_init(self):
        result = self.call('status', '--contract-review', 'x')
        self.assertEqual(result.returncode, 2)
        self.assertIn('only for init', result.stderr)


class Refusal(PanelFixture):
    def test_a_refusal_names_the_command_that_reopens_the_step(self):
        self.finished()
        for number in range(3):
            self.reply('skeptic-record', f'Voter {number}\nVERDICT: REFUTED - value() returns 1')
        advice = json.loads(self.ok('status').stdout)['next_action']
        self.assertIn('start --step', advice['note'])
        self.assertIn('--revalidate', advice['note'])
