"""Interactions between exact validation, tier ordering and the existing lifecycle."""
import json

from gate_fixture import GateBase
from v3_fixture import V3Fixture


class Integration(V3Fixture):
    def setUp(self):
        super().setUp()
        self.step = self.data['steps'][0]
        self.step['validation'] = {'fast': [0], 'reuse': [0]}
        self.step['verify'] = [['file', 'ready'], ['exit0', 'true'], {'manual': 'Inspect result'}]
        (self.root / 'ready').touch()

    def start(self):
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)

    def test_fast_never_bypasses_mandatory_manual_or_automated_checks(self):
        self.step['verify'][1] = ['exit0', 'false']
        self.start()
        self.assertEqual(self.call('verify', '--step', 'one', '--fast').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 2)
        self.assertEqual(self.call('assess', '--step', 'one', '--check', '2',
                                   '--verdict', 'pass', '--rationale', 'Reviewed').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 1)
        entry = self.state()['steps']['one']
        self.assertEqual(entry['evidence'][-1]['check'], 1)
        self.assertNotIn('validation_receipt', entry)

    def test_manual_assessment_must_match_the_workspace_that_is_verified(self):
        self.start()
        assessment = ('assess', '--step', 'one', '--check', '2', '--verdict', 'pass', '--rationale', 'Reviewed')
        self.assertEqual(self.call(*assessment).returncode, 0)
        (self.root / 'ready').write_text('changed')
        checkpoint = self.mission / 'state/progress.json'
        before = checkpoint.read_bytes()
        for command in (('status',), ('handoff', '--compact')):
            report = json.loads(self.call(*command).stdout)
            self.assertEqual(report['next_action']['action'], 'assess')
        refused = self.call('verify', '--step', 'one')
        self.assertEqual(refused.returncode, 2)
        self.assertEqual(checkpoint.read_bytes(), before)
        self.assertEqual(self.call(*assessment).returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)

    def test_stale_approval_takes_priority_over_stale_assessment(self):
        self.data['mode'] = 'controlled'
        self.step.update(risk='high', watch=['ready'])
        self.init()
        self.assertEqual(self.decide('approve').returncode, 0)
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.assertEqual(self.call('assess', '--step', 'one', '--check', '2', '--verdict', 'pass',
                                   '--rationale', 'Reviewed').returncode, 0)
        (self.root / 'ready').write_text('new')
        for command in (('status',), ('handoff', '--compact')):
            hint = json.loads(self.call(*command).stdout)['next_action']
            self.assertEqual(hint['action'], 'inspect_approval')
            self.assertTrue(hint['requires_user'])
            self.assertEqual(hint['argv'][:3], ['block', '--step', 'one'])

    def test_watch_drift_after_fast_cannot_use_an_old_approval(self):
        self.data['mode'] = 'controlled'
        self.step.update(risk='high', watch=['ready'])
        self.init()
        self.assertEqual(self.decide('approve').returncode, 0)
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one', '--fast').returncode, 0)
        (self.root / 'ready').write_text('new')
        before = (self.mission / 'state/progress.json').read_bytes()
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 2)
        self.assertEqual((self.mission / 'state/progress.json').read_bytes(), before)

    def test_fast_reuse_is_local_to_one_attempt(self):
        self.start()
        self.assertEqual(self.call('verify', '--step', 'one', '--fast').returncode, 0)
        self.assertEqual(self.call('resume').returncode, 0)
        entry = self.state()['steps']['one']
        self.assertNotIn('fast_validation', entry)
        self.assertTrue(entry['recovery_required'])

    def test_census_indices_cannot_be_manual_or_out_of_range(self):
        for index in ('2', '3', '00', '-1'):
            self.step['validation']['census'] = {index: {'expected': ['TestOne']}}
            self.contract.write_text(json.dumps(self.data))
            self.assertEqual(self.call('validate', '--contract', str(self.contract)).returncode, 2)

    def test_schema_two_cannot_opt_in(self):
        self.data['schema_version'] = 2
        self.contract.write_text(json.dumps(self.data))
        self.assertEqual(self.call('validate', '--contract', str(self.contract)).returncode, 2)


class FullReceipt(GateBase):
    def test_exact_receipt_must_be_full_and_cover_every_check(self):
        self.step['validation'] = {}
        self.step['verify'].append(['not_file', 'unexpected.txt'])
        self.mission_done()
        state = self.state()
        entry = state['steps']['one']
        entry['validation_receipt']['tier'] = 'fast'
        self.rewrite(state)
        self.assertFalse(json.loads(self.call('coverage').stdout)['all_supported'])
        entry['validation_receipt']['tier'] = 'full'
        entry['evidence'].pop()
        self.rewrite(state)
        self.assertFalse(json.loads(self.call('coverage').stdout)['all_supported'])
