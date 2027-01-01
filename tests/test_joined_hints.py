"""Hints join the commands that always follow each other: every separate call resends the agent's whole context."""
import json

from test_acceptance_panel import CLEAN, PanelFixture
from test_draft_in_mission import DRAFT, SKILL
from test_next_step_advice import FIXED, Fixture
from test_panel_rounds import YES
from test_request_draft import Fixture as RequestFixture
from test_retry_path import joined


class Panel(PanelFixture):
    def reviewed(self, panel):
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        data.pop('request')
        data['acceptance'][0].pop('quotes')
        data['acceptance_panel'] = panel
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text(FIXED, encoding='utf-8')
        verified = self.ok('verify', '--step', 'fix').stderr
        review = self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'The test passes',
                         '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior').stderr
        return verified, review

    def test_finish_is_joined_with_the_briefs_of_the_panel(self):
        for note in self.reviewed({'mode': 'enforce', 'skeptics': 3}):
            commands = joined(note)[-1]
            self.assertEqual(commands, [['finish'], ['brief', '--role', 'skeptic', '--save'], ['brief', '--role', 'reviewer', '--save']])
        for command in commands:
            self.ok(*command)

    def recheck(self):
        """Run the checks again on the same work, which makes no new version, and review the criterion again."""
        self.ok('resume', '--rationale', 'Checks only')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.ok('verify', '--step', 'fix')
        return self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'The test passes',
                       '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior').stderr

    def test_no_new_briefs_for_work_that_the_panel_already_judged(self):
        self.reviewed({'mode': 'enforce', 'skeptics': 1})
        self.ok('finish')
        self.assertEqual(self.reply('skeptic-record', YES).returncode, 0)
        note = self.recheck()
        self.assertIn('--role reviewer', note)
        self.assertNotIn('--role skeptic', note)
        self.ok('finish')
        self.assertEqual(self.reply('review-record', CLEAN).returncode, 0)
        self.assertNotIn('brief', self.recheck())

    def test_no_new_briefs_for_work_that_the_panel_refused(self):
        self.reviewed({'mode': 'enforce', 'skeptics': 1, 'review': False})
        self.ok('finish')
        self.assertEqual(self.reply('skeptic-record', 'VERDICT: REFUTED - value() is wrong for 3').returncode, 0)
        self.assertNotIn('brief', self.recheck())

    def test_no_reviewer_brief_without_a_review(self):
        for note in self.reviewed({'mode': 'observe', 'skeptics': 1, 'review': False}):
            self.assertEqual(joined(note)[-1], [['finish'], ['brief', '--role', 'skeptic', '--save']])

    def test_without_a_panel_finish_stands_alone(self):
        for note in self.reviewed({'mode': 'none'}):
            self.assertNotIn('brief', note)

    def test_goal_review_is_joined_with_metrics(self):
        self.reviewed({'mode': 'none'})
        note = self.ok('finish').stderr
        self.assertIn('with &&: metrics >> .mission/metrics.jsonl', note)


class Draft(RequestFixture):
    def test_init_is_joined_with_the_first_start(self):
        self.assertEqual(joined(self.validate().stderr), [[['init', '--contract', DRAFT, '--contract-review', 'REPLY_FILE'],
                                                           ['start', '--step', 'fix']]])
        self.draft['acceptance_panel'] = {'mode': 'none'}
        self.assertNotIn('REPLY_FILE', self.validate().stderr)


class Skill(Fixture):
    def test_the_command_path_joins_init_and_start(self):
        self.assertRegex(SKILL, r'init --contract [^\n]* \\\n  && python3 "\$M" start --step STEP')
