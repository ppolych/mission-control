"""Text that an agent pays for on every mission keeps a limit; raising one is a decision, not an accident."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from mission_control.brief import reviewer, skeptic  # noqa: E402
from mission_control.request_text import review_brief  # noqa: E402
from test_next_step_advice import FIXED, Fixture  # noqa: E402

CONTRACT = {'schema_version': 3, 'discipline': 'strict', 'mission': 'm', 'acceptance_panel': {'mode': 'enforce'},
            'request': {'text': 'Return 2.', 'sources': []},
            'steps': [{'id': 's', 'description': 'd', 'verify': [], 'effects': {'reads': [], 'writes': []}}],
            'acceptance': [{'id': 'AC-1', 'description': 'x', 'quotes': ['Return 2']}]}
STATE = {'workspace': '/w', 'steps': {}}


class Briefs(unittest.TestCase):
    def test_every_judge_is_asked_for_a_short_reply(self):
        for role in (skeptic, reviewer):
            text = role(CONTRACT, STATE)
            self.assertRegex(text, 'At most 60 words for each problem|Keep each field to one short sentence')
            self.assertLess(len(text), 5200, role.__name__)
        self.assertIn('each in at most 60 words', review_brief(CONTRACT))

    def test_a_short_reply_does_not_ask_for_a_short_check(self):
        self.assertIn('Check as thoroughly as you need', skeptic(CONTRACT, STATE))


class SavedBrief(Fixture):
    def test_the_agent_is_told_not_to_read_the_file(self):
        self.begin()
        printed = self.ok('brief', '--role', 'worker', '--step', 'fix', '--save')
        self.assertIn('do not read it yourself', printed.stderr)
        self.assertNotIn('do not read it yourself', printed.stdout)


class Reviews(Fixture):
    def test_the_explanation_is_given_once(self):
        def change(data):
            for number in (2, 3):
                data['acceptance'].append(dict(data['acceptance'][0], id=f'AC-{number}'))
            data['steps'][0]['acceptance_refs'] = ['AC-1', 'AC-2', 'AC-3']
        self.begin(change)
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
        self.assertIn('Inspect the evidence', self.ok('verify', '--step', 'fix').stderr)
        notes = [self.ok('criterion-review', '--criterion', f'AC-{number}', '--verdict', 'supported', '--rationale', 'Seen',
                         '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior').stderr for number in (1, 2)]
        self.assertTrue(notes[0].endswith(' -- Also ready for review: AC-3.\n'), notes[0])
        self.assertTrue(notes[1].endswith(' -- The last one that is ready.\n'), notes[1])
        self.assertIn('Inspect the evidence', self.advice()['note'])


if __name__ == '__main__':
    unittest.main()
