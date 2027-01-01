"""The controller names the next lifecycle command; the hint grants nothing."""
import json
import unittest

import test_controlled as fixtures
from v3_fixture import V3Fixture


class NextActionFlow(V3Fixture):
    def next(self):
        result = self.call('status')
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)['next_action']

    def assert_next(self, action, *argv):
        report = self.next()
        self.assertEqual(report['action'], action, report)
        self.assertEqual(report['argv'][:len(argv)], list(argv))
        self.assertTrue(report['advisory'])
        self.assertFalse(report['retry_authorized'])
        return report

    def test_walks_the_whole_lifecycle(self):
        self.data['steps'][0]['verify'] = [['exit0', 'true'], {'manual': 'inspect'}]
        self.init()
        self.assert_next('start', 'start', '--step', 'one')
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        report = self.assert_next('assess', 'assess', '--step', 'one', '--check', '1')
        self.assertIn('--verdict', report['argv'])
        self.assertEqual(self.call('assess', '--step', 'one', '--check', '1', '--verdict', 'pass',
                                   '--rationale', 'inspected').returncode, 0)
        self.assert_next('verify', 'verify', '--step', 'one')
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.assert_next('criterion_review', 'criterion-review', '--criterion', 'AC-1')
        self.assertEqual(self.review().returncode, 0)
        self.assert_next('finish', 'finish')
        self.assertEqual(self.call('finish').returncode, 0)
        self.assert_next('goal_review', 'goal-review')
        self.assertEqual(self.call('goal-review', '--verdict', 'pass', '--rationale', 'met').returncode, 0)
        report = self.assert_next('report_outcome')
        self.assertEqual(report['argv'], [])

    def test_approval_wait_needs_the_user(self):
        self.data.update(mode='controlled')
        self.data['steps'][0]['needs_approval'] = True
        self.init()
        request = self.gate()
        report = self.assert_next('wait_for_user_decision', 'approve', '--step', 'one', '--digest', request['digest'])
        self.assertTrue(report['requires_user'])

    def test_denied_only_work_asks_the_user_and_offers_no_command(self):
        self.data.update(mode='controlled')
        self.data['steps'][0]['needs_approval'] = True
        self.init()
        self.assertEqual(self.decide('deny').returncode, 1)
        report = self.next()
        self.assertTrue(report['requires_user'])
        self.assertEqual(report['argv'], [])

    def test_stopped_mission_offers_no_command(self):
        self.init()
        self.assertEqual(self.call('stop', '--reason', 'human_paused').returncode, 0)
        report = self.assert_next('inspect_stop_reason')
        self.assertEqual(report['argv'], [])
        self.assertTrue(report['requires_user'])

    def test_interrupted_inspect_step_points_to_recovery(self):
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.assertEqual(self.call('stop', '--reason', 'human_paused').returncode, 0)
        self.assertEqual(self.call('resume').returncode, 0)
        self.assert_next('inspect_recovery', 'recovery', '--step', 'one')

    def test_revalidation_is_named_after_a_resume(self):
        self.init()
        self.complete()
        self.assertEqual(self.call('stop', '--reason', 'human_paused').returncode, 0)
        self.assertEqual(self.call('resume').returncode, 0)
        report = self.assert_next('revalidate', 'start', '--step', 'one')
        self.assertIn('--revalidate', report['argv'])

    def test_dependency_order_picks_the_ready_step(self):
        second = dict(self.data['steps'][0], id='two', depends_on=['one'])
        self.data['steps'] = [second, self.data['steps'][0]]
        self.init()
        self.assert_next('start', 'start', '--step', 'one')

    def test_selected_mission_directory_is_part_of_the_command(self):
        self.init()
        argv = self.next()['argv']
        self.assertEqual(argv[-2:], ['--mission', str(self.mission)])

    def test_status_does_not_change_the_checkpoint(self):
        self.init()
        path = self.mission / 'state/progress.json'
        before = path.read_bytes()
        self.next()
        self.assertEqual(path.read_bytes(), before)
        self.assertNotIn('next_action', self.state())


class NextActionReports(V3Fixture):
    def test_handoff_and_compact_handoff_carry_it(self):
        self.init()
        for args in (('handoff',), ('handoff', '--compact')):
            report = json.loads(self.call(*args).stdout)
            self.assertEqual(report['next_action']['action'], 'start', args)

    def test_diagnose_carries_it(self):
        self.init()
        self.assertEqual(json.loads(self.call('diagnose').stdout)['next_action']['action'], 'start')

    def test_mutating_command_prints_the_hint_on_stderr_only(self):
        self.init()
        result = self.call('start', '--step', 'one')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, '')
        self.assertIn('next (advisory): ', result.stderr)
        self.assertIn('verify --step one', result.stderr)

    def test_failed_verification_still_names_a_next_step(self):
        self.data['steps'][0]['verify'] = [['exit0', 'false']]
        self.data['steps'][0]['retry'] = 'safe'
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        result = self.call('verify', '--step', 'one')
        self.assertEqual(result.returncode, 1)
        self.assertIn('next (advisory): ', result.stderr)


class ReviewsWhileEvidenceIsAtHand(V3Fixture):
    """The hint names a finished step's criteria before the next step starts."""

    def setUp(self):
        super().setUp()
        first = self.data['steps'][0]
        first['acceptance_refs'] = ['AC-1', 'AC-2', 'AC-3']
        self.data['steps'].append(dict(first, id='two', depends_on=['one'], acceptance_refs=['AC-3', 'AC-4']))
        self.data['acceptance'] = [{'id': 'AC-' + str(number), 'description': 'd'} for number in range(1, 5)]
        self.data['acceptance'][0]['evidence_kinds'] = ['content']

    def next(self):
        return json.loads(self.call('status').stdout)['next_action']

    def record(self, criterion, verdict='supported', *more):
        return self.call('criterion-review', '--criterion', criterion, '--verdict', verdict, '--rationale', 'inspected',
                         '--evidence-ref', 'check:one:0', *more)

    def test_only_criteria_with_every_step_completed_are_ready(self):
        self.init()
        self.complete()
        report = self.next()
        self.assertEqual(report['action'], 'criterion_review')
        self.assertEqual(report['argv'][:9], ['criterion-review', '--criterion', 'AC-1', '--verdict', 'VERDICT', '--rationale',
                                              'TEXT', '--evidence-ref', 'check:one:INDEX'])
        self.assertEqual(report['argv'][9:11], ['--evidence-kind', 'content'])
        self.assertIn('Also ready for review: AC-2.', report['note'])
        self.assertIn('start --step two --mission', report['note'])

    def test_the_next_step_follows_once_each_has_a_verdict_of_any_kind(self):
        self.init()
        self.complete()
        self.assertEqual(self.record('AC-1', 'supported', '--evidence-kind', 'content').returncode, 0)
        self.assertEqual(self.next()['argv'][2], 'AC-2')
        self.assertEqual(self.record('AC-2', 'unmet').returncode, 1)
        self.assertEqual(self.next()['argv'][:3], ['start', '--step', 'two'])

    def test_a_criterion_with_a_stale_step_is_not_offered(self):
        first, second = self.data['steps']
        for step in (first, second):
            step.update(verify=[['file', 'shared.txt']], effects=dict(first['effects'], writes=['shared.txt']))
        self.data['steps'].append(dict(second, id='three', acceptance_refs=[], depends_on=['two']))
        second['acceptance_refs'] = ['AC-3', 'AC-4']
        self.init()
        (self.root / 'shared.txt').write_text('one')
        self.complete()
        for criterion, more in (('AC-1', ('--evidence-kind', 'content')), ('AC-2', ())):
            self.assertEqual(self.record(criterion, 'supported', *more).returncode, 0)
        self.assertEqual(self.call('start', '--step', 'two').returncode, 0)
        (self.root / 'shared.txt').write_text('two')
        self.assertEqual(self.call('verify', '--step', 'two').returncode, 0)
        report = self.next()
        self.assertEqual(report['argv'][2], 'AC-4')
        self.assertNotIn('AC-3', report['note'])
        self.assertEqual(self.record('AC-3').returncode, 2)
        (self.root / 'shared.txt').write_text('changed by hand')
        self.assertEqual(self.next()['argv'][:3], ['start', '--step', 'three'])

    def test_an_active_step_and_recovery_come_first(self):
        self.init()
        self.complete()
        self.assertEqual(self.call('start', '--step', 'two').returncode, 0)
        self.assertEqual(self.next()['action'], 'verify')
        self.assertEqual(self.call('block', '--step', 'two', '--reason', 'stuck').returncode, 0)
        self.assertEqual(self.next()['action'], 'inspect_recovery')

    def test_the_last_reviews_are_followed_by_finish(self):
        self.init()
        self.complete()
        self.assertEqual(self.call('start', '--step', 'two').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'two').returncode, 0)
        report = self.next()
        self.assertIn('Also ready for review: AC-2, AC-3, AC-4.', report['note'])
        self.assertIn('reviews and `finish --mission', report['note'])
        self.record('AC-1', 'supported', '--evidence-kind', 'content')
        self.record('AC-2')
        self.assertEqual(self.next()['argv'][8], 'check:STEP:INDEX')

    def test_a_long_list_is_cut_with_a_count(self):
        self.data['acceptance'] = [{'id': 'AC-' + str(number), 'description': 'd'} for number in range(12)]
        self.data['steps'][0]['acceptance_refs'] = [item['id'] for item in self.data['acceptance']]
        self.data['steps'][1]['acceptance_refs'] = []
        self.init()
        self.complete()
        self.assertIn('AC-8 and 3 more.', self.next()['note'])


class SchemaTwo(unittest.TestCase):
    setUp = fixtures.ControlledMode.setUp
    call = fixtures.ControlledMode.call
    init = fixtures.ControlledMode.init

    def test_schema_two_finishes_without_criterion_reviews(self):
        self.data.update(mode='autonomous')
        self.data['steps'][0].update(risk='low')
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        report = json.loads(self.call('status').stdout)['next_action']
        self.assertEqual(report['action'], 'finish')


if __name__ == '__main__':
    unittest.main()
