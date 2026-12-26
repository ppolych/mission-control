"""Fresh validation evidence must remain usable and current through lifecycle boundaries."""
import json

from gate_fixture import GateBase
import test_controller_identity


class VersionOnly(test_controller_identity.ChangedController):
    def test_release_change_without_engine_change_can_be_adopted(self):
        version = self.install / 'VERSION'
        version.write_text('0.4.2.999\n')
        self.ok('controller-adopt', '--rationale', 'Installed new release')
        self.assertEqual(json.loads(self.ok('status').stdout)['controller']['version'], '0.4.2.999')


class SupportValidation(GateBase):
    def test_cannot_invalidate_by_replacing_a_check_without_rebinding_the_receipt(self):
        self.step['validation'] = {}
        self.mission_done()
        state = self.state()
        entry = state['steps']['one']
        entry['evidence'][0]['identity'] = ['file', 'other.txt']
        self.rewrite(state)
        self.assertFalse(json.loads(self.call('coverage').stdout)['all_supported'])

    def test_unmapped_exact_step_must_be_current_to_finish_and_pass(self):
        self.write('.gitignore', 'mission/\ninput.json\nprivate-input\n')
        self.git('add', '.gitignore')
        self.git('commit', '-qm', 'ignored input')
        source = self.write('private-input', 'ok')
        support = dict(self.step, id='support', acceptance_refs=[], verify=[['file', 'support.txt']], validation={},
                       effects=dict(self.step['effects'], reads=['private-input'], writes=['support.txt']))
        self.data['steps'].append(support)
        self.init()
        for identifier, name in (('one', 'out.txt'), ('support', 'support.txt')):
            self.assertEqual(self.call('start', '--step', identifier).returncode, 0)
            self.write(name)
            self.assertEqual(self.call('verify', '--step', identifier).returncode, 0)
        self.assertEqual(self.review().returncode, 0)
        source.write_text('changed')
        audit = json.loads(self.call('evidence-audit').stdout)
        self.assertFalse(audit['all_sufficient'])
        self.assertIn({'step': 'support', 'reason': 'invalid_validation'}, audit['completion_summary']['limitations'])
        self.assertEqual(self.call('finish').returncode, 2)
        source.write_text('ok')
        self.assertEqual(self.call('finish').returncode, 0)
        source.write_text('changed')
        self.assertEqual(self.call('goal-review', '--verdict', 'pass', '--rationale', 'old').returncode, 2)
        self.assertEqual(self.gate(self.commit(), code=1)['certified'], False)
