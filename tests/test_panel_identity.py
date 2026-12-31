"""What names a version of the work or of a draft, and what the advice says when a panel cannot be satisfied."""
import json
import re

from decided_template import without_request
from test_acceptance_panel import BLOCKING, CLEAN, DRAFT, PanelFixture

YES, NO = 'VERDICT: NOT_REFUTED', 'VERDICT: REFUTED - AC-1 returns 1'


class Identity(PanelFixture):
    def begin(self, change, writes=True):
        self.repository()
        data = without_request(json.loads((self.work / DRAFT).read_text(encoding='utf-8')))
        change(data)
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        if writes:
            self.ok('red', '--step', 'fix')
            (self.work / 'app.py').write_text('def value():\n    return 2\n', encoding='utf-8')
        self.complete()

    def complete(self):
        self.ok('verify', '--step', 'fix')
        self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'The test passes',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'behavior')
        self.ok('finish')

    def change(self, number):
        (self.work / 'app.py').write_text(f'def value():\n    return 2  # version {number}\n', encoding='utf-8')
        self.ok('start', '--step', 'fix', '--revalidate')
        self.complete()

    def votes(self, text, count=3):
        return [self.reply('skeptic-record', f'Voter {number} {text[-9:]}\n{text}') for number in range(count)]

    def advice(self):
        return json.loads(self.ok('status').stdout)['next_action']

    def test_running_the_checks_again_does_not_reopen_a_refutation(self):
        for lifecycle in (False, True):
            with self.subTest(lifecycle=lifecycle):
                self.setUp()

                def change(data):
                    data['acceptance_panel'] = {'mode': 'enforce', **({'lifecycle': True} if lifecycle else {'review': False})}
                    data['steps'][0]['validation'] = {'tools': ['python3'], 'output_digest': [0]}
                self.begin(change)
                self.votes(NO)
                self.ok('resume')
                self.ok('start', '--step', 'fix', '--revalidate')
                self.complete()
                refused = self.votes(YES, 1)[0]
                self.assertEqual(refused.returncode, 2)
                self.assertIn('already decided', refused.stderr)

    def test_a_stale_reply_is_refused_however_it_writes_the_name(self):
        self.finished()
        old = re.search(r'WORK: ([0-9a-f]{12})', self.ok('brief', '--role', 'skeptic').stdout).group(1)
        self.change(1)
        named = self.ok('brief', '--role', 'skeptic').stdout
        current = re.search(r'WORK: ([0-9a-f]{12})', named).group(1)
        self.assertEqual(self.reply('skeptic-record', f'WORK: {current.upper()}\n{YES}').returncode, 0)
        for line in (f'WORK: {old} (the version I judged)', f'Work: `{old}`.'):
            self.assertEqual(self.reply('skeptic-record', f'{line}\n{YES}').returncode, 2, line)

    def test_three_refused_versions_end_in_a_report_with_open_findings_too(self):
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'lifecycle': True}))
        for number in range(1, 4):
            self.votes(NO)
            self.reply('review-record', BLOCKING)
            if number < 3:
                self.assertIn('Fix what the refuting votes name', self.advice()['note'])
                self.change(number)
        self.assertTrue(self.advice()['requires_user'])

    def test_the_waiting_review_is_recorded_before_the_work_changes(self):
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'skeptics': 1}))
        self.votes(NO, 1)
        self.assertTrue(self.advice()['note'].startswith('If a reviewer was asked too, record that reply first'))
        self.reply('review-record', CLEAN)
        self.assertTrue(self.advice()['note'].startswith('Fix what the refuting votes name'))
        refused = self.call('goal-review', '--verdict', 'pass', '--rationale', 'x')
        self.assertIn('Fix what the refuting votes name', refused.stderr)
        self.assertNotIn('brief --role skeptic', refused.stderr)

    def test_a_new_version_after_the_limit_gets_a_brief_with_findings_too(self):
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'lifecycle': True, 'skeptics': 1}))
        for number in range(1, 4):
            self.votes(NO + ' ' * number, 1)
            self.reply('review-record', BLOCKING)
            if number == 3:
                self.assertTrue(self.advice()['requires_user'])
            self.change(number)
        self.assertEqual(self.advice()['argv'], ['brief', '--role', 'skeptic', '--save'])

    def test_a_confirmed_finding_waits_for_the_remaining_votes(self):
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'lifecycle': True}))
        self.votes(YES, 3)
        self.reply('review-record', BLOCKING)
        argv = [{'DISPOSITION': 'confirmed', 'check:STEP:INDEX': 'check:fix:0'}.get(word, word) for word in self.advice()['argv']]
        self.setUp()
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'lifecycle': True}))
        self.votes(YES, 1)
        self.reply('review-record', BLOCKING)
        argv[argv.index('--digest') + 1] = json.loads(self.ok('status').stdout)['panel']['evidence_digest']
        self.ok(*argv)
        self.assertEqual(self.advice()['argv'][0], 'skeptic-record')

    def test_recording_a_vote_does_not_repeat_its_text(self):
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'skeptics': 1}))
        gap = 'AC-1 returns 1 ' + 'where the request says 2 ' * 12
        recorded = self.reply('skeptic-record', 'Voter 1\nVERDICT: REFUTED - ' + gap)
        self.assertLess(len(recorded.stdout), 260)
        self.assertNotIn('AC-1 returns 1', recorded.stderr)
        self.assertIn('Fix what the refuting votes name', recorded.stderr)
        self.assertIn(gap.strip(), self.advice()['note'])

    def test_a_formatted_vote_counts_and_a_repeated_one_is_named(self):
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'skeptics': 3, 'review': False}))
        for number, line in enumerate(('**VERDICT: NOT_REFUTED**', 'VERDICT: NOT_REFUTED.', '**VERDICT:** REFUTED - AC-1 returns 1')):
            self.ok_reply(number, line)
        self.assertIn('same as an earlier vote', self.reply('skeptic-record', f'Voter 0\n**VERDICT: NOT_REFUTED**').stderr)
        votes = json.loads(self.ok('status').stdout)['acceptance_panel']['votes']
        self.assertEqual([vote['verdict'] for vote in votes[:3]], ['not_refuted', 'not_refuted', 'refuted'])
        self.assertEqual(votes[2]['gap'], 'AC-1 returns 1')

    def ok_reply(self, number, line):
        self.assertEqual(self.reply('skeptic-record', f'Voter {number}\n{line}').returncode, 0, line)

    def test_a_tie_asks_for_another_vote_with_a_new_brief(self):
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'skeptics': 2, 'review': False}))
        self.votes(YES, 1)
        self.assertEqual(self.advice()['argv'][0], 'skeptic-record')
        self.votes(NO, 1)
        self.assertEqual(self.advice()['argv'], ['brief', '--role', 'skeptic', '--save'])

    def test_a_stale_finding_is_settled_before_the_work_is_given_up(self):
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'lifecycle': True, 'skeptics': 1}))
        for number in range(1, 4):
            self.votes(NO + ' ' * number, 1)
            self.reply('review-record', BLOCKING)
            self.change(number)
        self.votes(YES, 1)
        self.reply('review-record', CLEAN)
        self.assertIn('finding-record', self.advice()['argv'])
        self.assertFalse(self.advice()['requires_user'])

    def test_an_incorrect_verdict_without_a_blocking_finding_does_not_loop(self):
        self.begin(lambda data: data.update(acceptance_panel={'mode': 'enforce', 'skeptics': 1}))
        for number in range(1, 4):
            self.votes(YES + ' ' * number, 1)
            review = {'overall_correctness': 'patch is incorrect',
                      'findings': [{'title': f'[P2] small {number}', 'priority': 2, 'confidence_score': 0.9, 'location': 'app.py:2'}]}
            self.reply('review-record', json.dumps(review))
            if number < 3:
                self.assertIn('Fix what the review names', self.advice()['note'])
                self.change(number)
        self.assertTrue(self.advice()['requires_user'])

    def test_refuted_work_without_declared_writes_goes_to_the_user(self):
        def change(data):
            data['acceptance_panel'] = {'mode': 'enforce', 'review': False}
            step = data['steps'][0]
            for name in ('test_first', 'test_first_exempt'):
                step.pop(name, None)
            step['effects']['writes'] = []
            step['verify'] = [['exit0', 'python3', '-c', 'import app']]
            data['acceptance'][0]['evidence_kinds'] = ['content']
        self.repository()
        data = without_request(json.loads((self.work / DRAFT).read_text(encoding='utf-8')))
        change(data)
        (self.work / DRAFT).write_text(json.dumps(data), encoding='utf-8')
        self.ok('init', '--contract', DRAFT, '--workspace', str(self.work))
        self.ok('start', '--step', 'fix')
        self.ok('verify', '--step', 'fix')
        self.ok('criterion-review', '--criterion', 'AC-1', '--verdict', 'supported', '--rationale', 'It imports',
                '--evidence-ref', 'check:fix:0', '--evidence-kind', 'content')
        self.ok('finish')
        self.votes(NO)
        self.assertTrue(self.advice()['requires_user'])
        self.assertIn('declares no writes', self.advice()['note'])

    def test_the_old_code_can_be_shown_from_a_workspace_below_the_repository_root(self):
        self.finished()
        name = re.search(r'git show ([0-9a-f]{12}):\./PATH', self.ok('brief', '--role', 'skeptic').stdout).group(1)
        self.assertIn('return 1', self.git('show', name + ':./app.py'))
        self.assertEqual(self.reply('review-record', CLEAN).returncode, 0)
