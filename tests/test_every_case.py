"""A refusal does not give away the expected code."""
import json

from test_acceptance_panel import CLEAN, PanelFixture
import test_panel_rounds as rounds
from test_request_draft import Fixture
from test_request_text import FAITHFUL


class EveryCase(PanelFixture):
    brief, ticket, change = rounds.Rounds.brief, rounds.Rounds.ticket, rounds.Rounds.change

    def test_a_refused_reply_does_not_show_the_code_that_would_pass(self):
        self.finished()
        old = self.ticket()
        self.change(1)
        current = self.ticket()
        for command, reply in (('skeptic-record', f'WORK: {old}\n{rounds.YES}'), ('review-record', json.dumps(dict(json.loads(CLEAN), work=old)))):
            with self.subTest(command):
                refused = self.reply(command, reply)
                self.assertEqual(refused.returncode, 2)
                self.assertIn(old, refused.stderr)
                self.assertNotIn(current, refused.stdout + refused.stderr)
                self.assertIn('print a new brief', refused.stderr)


class Drafts(Fixture):
    def codes(self):
        from mission_control.request_text import draft_name
        return draft_name(self.draft)

    def test_a_refused_contract_review_does_not_show_the_code_that_would_pass(self):
        old = self.codes()
        review = self.review(FAITHFUL, old)
        self.draft['mission'] += ' again'
        refused = self.init('--contract-review', review)
        self.assertEqual(refused.returncode, 2)
        self.assertIn(old, refused.stderr)
        self.assertIn('contract.json in the mission directory', refused.stderr)
        self.assertNotIn(self.codes(), refused.stdout + refused.stderr)
        self.draft['request']['text'] += ' Now return 3.'
        self.draft['request']['background'].append('Now return 3.')
        refused = self.init('--contract-review', review)
        self.assertIn('another request text', refused.stderr)
        self.assertNotIn(self.codes(), refused.stdout + refused.stderr)
