"""Exact validation receipts bind observed content before and after each check."""
import json
import os
from unittest.mock import patch

from gate_fixture import GateBase


class ExactIdentity(GateBase):
    def setUp(self):
        super().setUp()
        self.step['validation'] = {}
        self.write('input.txt', 'original')
        self.git('add', 'input.txt')
        self.git('commit', '-qm', 'Input')

    def test_precommit_receipt_matches_only_the_verified_tree(self):
        self.mission_done()
        receipt = self.entry()['validation_receipt']
        self.assertEqual(receipt['head'], self.git('rev-parse', 'HEAD'))
        self.assertEqual(receipt['controller'], self.state()['controller'])
        self.assertEqual(receipt['tier'], 'full')
        self.assertNotEqual(receipt['tree'], receipt['checks'])
        self.assertFalse(self.gate(code=0)['certified'])
        commit = self.commit()
        self.assertTrue(self.gate(commit, code=0)['certified'])
        self.write('input.txt', 'different')
        self.assertIn('coverage_not_current', self.reasons(self.gate(commit, code=1)))
        self.assertEqual(self.call('goal-review', '--verdict', 'pass', '--rationale', 'old').returncode, 2)

    def test_untracked_input_missing_from_target_commit_refuses_certification(self):
        self.write('extra.txt')
        self.mission_done()
        report = self.gate(self.commit('out.txt'), code=1)
        self.assertIn('validation_tree_mismatch', self.reasons(report))

    def test_git_replacement_cannot_certify_different_raw_commit_content(self):
        self.mission_done()
        good = self.commit()
        self.write(text='wrong\n')
        wrong = self.commit()
        self.write()
        self.git('replace', wrong, good)
        refused = self.gate(wrong, code=1)
        self.assertIn('validation_tree_mismatch', self.reasons(refused))
        self.assertFalse(refused['certified'])

    def test_drift_between_checks_stops_before_the_second_even_if_it_would_restore_the_input(self):
        self.step['verify'] = [['exit0', 'python3', '-c', "open('input.txt','w').write('changed')"],
                               ['exit0', 'python3', '-c', "open('input.txt','w').write('original')"]]
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.write()
        result = self.call('verify', '--step', 'one')
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual((self.root / 'input.txt').read_text(), 'changed')
        self.assertNotIn('validation_receipt', self.entry())
        self.assertTrue(self.entry()['recovery_required'])

    def test_ignored_declared_read_and_environment_change_invalidate_evidence(self):
        self.write('ignored', 'one')
        self.write('.gitignore', 'mission/\ninput.json\nignored\n')
        self.git('add', '.gitignore')
        self.git('commit', '-qm', 'ignore fixture')
        self.step['effects']['reads'] = ['ignored']
        self.step['validation'] = {'env': ['BUILD_MODE']}
        with patch.dict(os.environ, {'BUILD_MODE': 'private-example'}):
            self.mission_done()
            self.assertNotIn('private-example', json.dumps(self.state()))
            with patch.dict(os.environ, {'BUILD_MODE': 'new'}):
                self.assertFalse(json.loads(self.call('coverage').stdout)['all_supported'])
            self.write('ignored', 'two')
            self.assertFalse(json.loads(self.call('coverage').stdout)['all_supported'])

    def test_controller_adoption_cannot_refresh_an_old_receipt(self):
        self.mission_done()
        state = self.state()
        state['controller']['version'] = 'previous'
        state['controller']['engine_fingerprint'] = '0' * 64
        state['steps']['one']['validation_receipt']['controller'] = state['controller'].copy()
        self.rewrite(state)
        report = json.loads(self.call('coverage').stdout)
        self.assertEqual(report['validation_issues']['one'], {'reason': 'changed', 'fields': ['controller']})
        self.assertIn('controller', json.loads(self.call('status').stdout)['next_action']['note'])
        self.assertEqual(self.call('controller-adopt', '--rationale', 'new version').returncode, 0)
        self.assertFalse(json.loads(self.call('coverage').stdout)['all_supported'])

    def test_executable_content_changes_at_the_same_path(self):
        tool = self.write('tool', '#!/bin/sh\nexit 0\n')
        tool.chmod(0o755)
        self.step['verify'] = [['exit0', str(tool)]]
        self.git('add', 'tool')
        self.git('commit', '-qm', 'tool')
        self.mission_done()
        tool.write_text('#!/bin/sh\nexit 1\n')
        self.assertFalse(json.loads(self.call('coverage').stdout)['all_supported'])

    def test_symlink_and_unobservable_inputs_fail_closed(self):
        (self.root / 'link').symlink_to('input.txt')
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.write()
        before = (self.mission / 'state/progress.json').read_bytes()
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 2)
        self.assertEqual((self.mission / 'state/progress.json').read_bytes(), before)
