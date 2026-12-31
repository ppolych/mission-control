"""Votes belong to the work their voter saw, a settled vote stays settled, and refused rounds end."""
import json
import re

from decided_template import without_request
from test_acceptance_panel import BLOCKING, CLEAN, DRAFT, PanelFixture

YES, NO = 'VERDICT: NOT_REFUTED', 'VERDICT: REFUTED - AC-1 returns 1'


class Rounds(PanelFixture):
    def advice(self):
        return json.loads(self.ok('status').stdout)['next_action']

    def brief(self, role='skeptic', *extra):
        return self.ok('brief', '--role', role, *extra).stdout

    def ticket(self, role='skeptic'):
        return re.search(r'WORK: ([0-9a-f]{12})', self.brief(role)).group(1)

    def change(self, number):
        (self.work / 'app.py').write_text(f'def value():\n    return 2  # version {number}\n', encoding='utf-8')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.ok('verify', '--step', 'fix')
        self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'The test passes',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior')
        self.ok('finish')

    def vote_all(self, *texts):
        for number, text in enumerate(texts):
            self.assertEqual(self.reply('skeptic-record', f'Voter {number} of {len(texts)}\n{text}').returncode, 0)

    def test_more_votes_cannot_outvote_a_refutation_of_the_same_work(self):
        self.finished()
        self.vote_all(NO, NO, YES)
        self.reply('review-record', CLEAN)
        before = self.checkpoint()
        refused = self.reply('skeptic-record', 'One more\n' + YES)
        self.assertEqual(refused.returncode, 2)
        self.assertIn('already decided', refused.stderr)
        self.assertEqual(self.checkpoint(), before)
        self.assertEqual(self.pass_review().returncode, 2)

    def test_shopped_votes_in_an_older_checkpoint_do_not_pass(self):
        from gate_state_helper import rewrite
        self.finished()
        self.vote_all(NO, NO, YES)
        self.reply('review-record', CLEAN)
        state = json.loads(self.checkpoint())
        votes = state['acceptance_panel']['votes']
        votes += [dict(votes[2], reply_digest=character * 64) for character in 'ab']
        rewrite(self.work / '.mission', state)
        self.assertIn('refuted: 2', self.pass_review().stderr)

    def test_a_late_objection_still_counts(self):
        self.finished()
        self.vote_all(YES, YES, NO)
        self.reply('review-record', CLEAN)
        self.assertEqual(self.pass_review().returncode, 0)
        for text in ('Fourth\n' + NO, 'Fifth\n' + NO):
            self.assertEqual(self.reply('skeptic-record', text).returncode, 0)
        self.assertEqual(json.loads(self.ok('status').stdout)['goal_review_status'], 'missing')
        self.assertIn('already decided', self.reply('skeptic-record', 'Sixth\n' + YES).stderr)
        self.assertIn('Fix', self.advice()['note'])

    def test_an_unreadable_vote_is_replaced(self):
        self.finished()
        self.vote_all(YES, 'fine', NO, YES)
        self.reply('review-record', CLEAN)
        self.assertEqual(self.pass_review().returncode, 0)

    def test_a_reply_to_an_older_brief_is_refused(self):
        self.finished()
        old = self.ticket()
        self.change(1)
        before = self.checkpoint()
        refused = self.reply('skeptic-record', f'WORK: {old}\n{YES}')
        self.assertEqual(refused.returncode, 2)
        self.assertIn('another version of the work', refused.stderr)
        review = json.dumps(dict(json.loads(CLEAN), work=old))
        self.assertEqual(self.reply('review-record', review).returncode, 2)
        self.assertEqual(self.checkpoint(), before)
        current = self.ticket()
        self.assertNotEqual(current, old)
        self.assertEqual(self.reply('skeptic-record', f'**WORK: {current}**\n{YES}').returncode, 0)
        self.assertEqual(self.reply('review-record', json.dumps(dict(json.loads(CLEAN), work=current))).returncode, 0)

    def test_a_reply_without_its_ticket_counts_and_says_so(self):
        self.finished()
        named = self.reply('skeptic-record', f'WORK: {self.ticket()}\n{YES}')
        self.assertTrue(json.loads(named.stdout)['work_named'])
        self.assertFalse(json.loads(self.reply('skeptic-record', YES).stdout)['work_named'])

    def test_three_refused_versions_end_in_a_report(self):
        self.finished()
        for number in range(1, 4):
            self.vote_all(NO, NO, NO)
            if number < 3:
                self.assertFalse(self.advice()['requires_user'])
                self.assertIn('Fix', self.advice()['note'])
                self.change(number)
        advice = self.advice()
        self.assertTrue(advice['requires_user'])
        self.assertEqual(advice['argv'], [])
        self.assertIn('3 versions', advice['note'])
        self.assertIn('AC-1 returns 1', advice['note'])

    def test_the_next_reviewer_sees_what_an_earlier_review_found(self):
        self.finished()
        self.assertNotIn('Earlier', self.brief('reviewer'))
        self.reply('review-record', BLOCKING)
        self.change(1)
        text = self.brief('reviewer')
        self.assertIn('Earlier', text)
        self.assertIn('[P1] value ignores input (app.py:2)', text)
        self.assertNotIn('value ignores input', self.brief('skeptic'))

    def test_a_saved_brief_leaves_a_short_prompt(self):
        self.finished()
        before = self.checkpoint()
        full = self.brief()
        short = self.brief('skeptic', '--save')
        path = re.search(r'^FILE: (.+)$', short, re.M).group(1)
        with open(path, encoding='utf-8') as file:
            self.assertEqual(file.read(), full.removesuffix('\n'))
        self.assertLess(len(short), 1000)
        self.assertEqual(self.brief('skeptic', '--save'), short)
        self.assertEqual(self.checkpoint(), before)
        self.assertEqual(self.call('status', '--save').returncode, 2)

    def test_a_skeptic_compares_what_had_to_stay_the_same_with_the_old_code(self):
        self.finished()
        name = re.search(r'git show ([0-9a-f]{12}):\./PATH', self.brief()).group(1)
        self.assertIn('return 1', self.git('show', name + ':app.py'))

    def test_rounds_without_a_recorded_reply_are_named(self):
        self.finished()
        first = self.ok('brief', '--role', 'skeptic', '--save')
        self.assertNotIn('no recorded reply', first.stderr)
        self.change(1)
        before = self.checkpoint()
        warned = self.ok('brief', '--role', 'skeptic', '--save')
        self.assertIn('1 earlier version(s) got a skeptic brief but have no recorded reply', warned.stderr)
        self.assertEqual(self.checkpoint(), before)

    def test_a_recorded_round_is_not_named(self):
        self.finished()
        self.brief('skeptic', '--save')
        self.vote_all(NO, NO, YES)
        self.change(1)
        self.assertNotIn('no recorded reply', self.ok('brief', '--role', 'skeptic', '--save').stderr)

    def test_a_saved_brief_never_follows_a_link(self):
        self.finished()
        outside = self.work.parent / 'outside'
        outside.mkdir()
        (self.work / '.mission/briefs').symlink_to(outside)
        self.assertEqual(self.call('brief', '--role', 'skeptic', '--save').returncode, 2)
        self.assertEqual(list(outside.iterdir()), [])


class LifecycleBrief(PanelFixture):
    def test_the_reviewer_can_see_the_checks_it_must_cite(self):
        self.repository()
        data = json.loads((self.work / DRAFT).read_text(encoding='utf-8'))
        without_request(data)
        data['acceptance_panel'] = {'mode': 'enforce', 'lifecycle': True}
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.assertIn('check:fix:0 ', self.ok('brief', '--role', 'reviewer').stdout)


class WorkerBrief(PanelFixture):
    def test_a_worker_gets_the_step_its_limits_and_the_last_failure(self):
        self.repository()
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.assertIn('start', self.call('brief', '--role', 'worker', '--step', 'fix').stderr)
        self.ok('start', '--step', 'fix')
        self.ok('red', '--step', 'fix')
        (self.work / 'app.py').write_text('def value():\n    return 3\n', encoding='utf-8')
        self.assertNotEqual(self.call('verify', '--step', 'fix').returncode, 0)
        report = json.loads(self.ok('recovery', '--step', 'fix').stdout)
        self.ok('recover', '--step', 'fix', '--digest', report['digest'], '--resolution', 'applied_incorrect',
                '--rationale', 'The value is wrong')
        self.ok('start', '--step', 'fix')
        before = self.checkpoint()
        text = self.ok('brief', '--role', 'worker', '--step', 'fix').stdout
        for part in ('AC-1', 'Change only these files: app.py', 'return 3', 'fix:0', 'exit code 1', 'RESULT: DONE',
                     'Never run mission.py'):
            self.assertIn(part, text)
        self.assertEqual(self.checkpoint(), before)
        self.assertIn('--step', self.call('brief', '--role', 'worker').stderr)
