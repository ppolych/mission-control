"""How subagents really write: emphasis, dashes, fences and corrections must not lose an objection or let an old vote count."""
import json
from pathlib import Path
import sys
import unittest

from test_acceptance_panel import PanelFixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control.panel import parse_review, parse_vote  # noqa: E402
from mission_control.panel_rounds import named_work  # noqa: E402
from mission_control.request_parts import unquoted_parts  # noqa: E402

CLEAN = {'findings': [], 'overall_correctness': 'patch is correct'}
WRONG = {'findings': [{'title': 'Lost row', 'priority': 1, 'confidence_score': 0.9, 'location': 'a.py:1'}], 'overall_correctness': 'patch is incorrect'}


class Votes(unittest.TestCase):
    def test_an_objection_counts_however_it_goes_on(self):
        for rest in (' - AC-1 fails', ' \u2013 AC-1 fails', ' \u2014 AC-1 fails', ': AC-1 fails', ', AC-1 fails', ' because AC-1 fails', '** - AC-1 fails'):
            with self.subTest(rest):
                vote = parse_vote('I looked.\nVERDICT: REFUTED' + rest)
                self.assertEqual(vote['verdict'], 'refuted')
                self.assertIn('AC-1 fails', vote['gap'])
                self.assertEqual(vote['gap'].strip(' -\u2013\u2014*'), vote['gap'])
        self.assertEqual(parse_vote('```\nVERDICT: REFUTED - x\n```')['verdict'], 'refuted')
        self.assertEqual(parse_vote('VERDICT: REFUTED (AC-1) the work was REFUTED before')['verdict'], 'refuted')

    def test_an_acceptance_with_a_remark_is_unreadable(self):
        for rest in (' - except AC-1', ' but AC-1 fails', ' (AC-2 was not checked)', ', mostly'):
            self.assertEqual(parse_vote('VERDICT: NOT_REFUTED' + rest), {'verdict': 'inconclusive', 'gap': None}, rest)
        for rest in ('', '.', '** ', ' \u2014', '\n```\n'):
            self.assertEqual(parse_vote('**VERDICT**: NOT_REFUTED' + rest)['verdict'], 'not_refuted', rest)

    def test_both_forms_or_a_question_decide_nothing(self):
        for line in ('REFUTED or NOT_REFUTED', 'REFUTED / NOT_REFUTED', 'REFUTED?', 'NOT_REFUTED or REFUTED'):
            self.assertEqual(parse_vote('VERDICT: ' + line)['verdict'], 'inconclusive', line)

    def test_an_emphasized_label_still_names_the_work(self):
        for line in ('WORK: {}', '**WORK**: {}', '**WORK:** `{}`', '- _WORK_: {}'):
            name = 'a1b2c3d4e5f6'
            self.assertEqual(named_work('skeptic-record', 'Read.\n' + line.format(name) + '\nVERDICT: NOT_REFUTED'), name, line)
        self.assertEqual(parse_vote('_VERDICT_: _REFUTED_ - AC-1')['gap'], 'AC-1')


class Reviews(unittest.TestCase):
    def test_a_correction_replaces_the_first_answer(self):
        text = '```json\n' + json.dumps(CLEAN) + '\n```\nOn a second look:\n```json\n' + json.dumps(dict(WRONG, work='a1b2c3d4e5f6')) + '\n```'
        self.assertEqual(parse_review(text)['correct'], False)
        self.assertEqual(named_work('review-record', text), 'a1b2c3d4e5f6')
        self.assertEqual(parse_review(json.dumps(WRONG) + '\nAfter your fix: {"work": 1}\n')['correct'], False)

    def test_any_other_name_in_a_review_is_another_version(self):
        for name, read in (('A1B2C3D4E5F6', 'a1b2c3d4e5f6'), ('a1b2', 'a1b2'), ('', None), (7, None)):
            self.assertEqual(named_work('review-record', json.dumps(dict(CLEAN, work=name))), read)

    def test_a_correction_that_cannot_be_read_does_not_leave_the_first_answer(self):
        self.assertEqual(parse_review(json.dumps(CLEAN) + '\n' + json.dumps(WRONG)[:-5])['status'], 'inconclusive')
        self.assertEqual(parse_review('{' * 500 + json.dumps(CLEAN))['status'], 'inconclusive')
        self.assertEqual(parse_review('if (a) { b() }\n' + json.dumps(CLEAN))['status'], 'parsed')


class OldVote(PanelFixture):
    def test_a_withheld_title_is_not_passed_on_as_a_title(self):
        self.finished()
        finding = dict(WRONG['findings'][0], title='An expired token is accepted')
        self.reply('review-record', json.dumps(dict(WRONG, findings=[finding])))
        (self.work / 'app.py').write_text('def value():\n    return 1 + 1\n', encoding='utf-8')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.ok('verify', '--step', 'fix')
        text = self.ok('brief', '--role', 'reviewer').stdout
        self.assertIn('a finding whose title was withheld', text)
        self.assertIn('(a.py:1)', text)
        self.assertNotIn('[redacted]', text)

    def test_a_bold_reply_about_an_older_version_is_refused(self):
        self.finished()
        refused = self.reply('skeptic-record', 'Seen.\n**WORK**: 000000000000\n**VERDICT**: NOT_REFUTED')
        self.assertEqual(refused.returncode, 2)
        self.assertIn('another version of the work', refused.stderr)

    def test_a_refuting_majority_is_final_in_any_writing(self):
        self.finished()
        for line in ('VERDICT: REFUTED \u2013 one', 'VERDICT: REFUTED because two', 'VERDICT: NOT_REFUTED'):
            self.reply('skeptic-record', 'Voter.\n' + line)
        self.assertEqual(self.reply('skeptic-record', 'Another.\nVERDICT: NOT_REFUTED').returncode, 2)
        self.assertEqual(self.pass_review().returncode, 2)


class Values(unittest.TestCase):
    def test_a_list_or_table_of_numbers_is_accounted_for(self):
        text = 'Accept these ports:\n- 8080\n- 8443\n\nLimits:\n\n| a | b |\n|---|---|\n| 3 | 10 |\n\n1.\n2024\n---\n'
        parts = unquoted_parts(text, ['Accept these ports: - 8080', 'Limits:', '| a | b |'])
        self.assertEqual(parts, ['- 8443', '| 3 | 10 |'])
        self.assertEqual(unquoted_parts(text, ['Accept these ports: - 8080 - 8443', 'Limits:', '| a | b | |---|---| | 3 | 10 |']), [])

    def test_a_long_request_names_the_way_on(self):
        from mission_control.request_text import validate_structure
        value = {'acceptance': [], 'request': {'text': 'word ' * 5000}}
        with self.assertRaisesRegex(ValueError, 'holds 25000 characters.*request.sources'):
            validate_structure(value)


if __name__ == '__main__':
    unittest.main()
