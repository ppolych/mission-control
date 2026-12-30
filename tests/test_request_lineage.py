"""Approval replay and revision inheritance in disposable missions."""
import json
import subprocess
from pathlib import Path

from gate_fixture import GateBase
import test_controlled
from v3_fixture import V3Fixture


class ApprovalReplay(V3Fixture):
    def test_resume_retires_both_decisions_schema_two(self):
        test_controlled.ControlledMode.setUp(self)
        self.check_retired_decisions()

    def test_resume_retires_both_decisions_schema_three(self):
        self.check_retired_decisions()

    def check_retired_decisions(self):
        self.data['mode'] = 'controlled'
        self.data['steps'][0]['risk'] = 'high'
        self.init()
        old = self.gate()
        self.assertEqual(self.gate(), old)
        self.assertEqual(self.call('resume').returncode, 0)
        fresh = self.gate()
        self.assertNotEqual(old['digest'], fresh['digest'])
        self.assertNotEqual(old['request_id'], fresh['request_id'])
        path = self.mission / 'state/progress.json'
        before = path.read_bytes()
        for decision in ('approve', 'deny'):
            self.assertEqual(self.decide(decision, old).returncode, 2)
            self.assertEqual(path.read_bytes(), before)
        self.assertEqual(self.decide('approve', fresh).returncode, 0)
        self.assertEqual(self.state()['approved_steps']['one']['request_id'], fresh['request_id'])
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)

    def test_checks_only_approval_cannot_authorize_new_work(self):
        self.check_revalidation_approval(legacy=False)

    def test_legacy_pending_revalidation_cannot_authorize_new_work(self):
        self.check_revalidation_approval(legacy=True)

    def check_revalidation_approval(self, legacy):
        self.data['mode'] = 'controlled'
        self.data['steps'][0].update(risk='high', watch=['source'], verify=[['file', 'ready']])
        source = self.root / 'source'
        source.write_text('one')
        ready = self.root / 'ready'
        ready.touch()
        self.init()
        self.assertEqual(self.decide('approve').returncode, 0)
        self.complete()
        source.write_text('two')
        ready.unlink()
        start = ('start', '--step', 'one', '--revalidate')
        request = self.call(*start)
        self.assertEqual(request.returncode, 3)
        pending = json.loads(request.stdout)
        if legacy:
            from gate_state_helper import rewrite
            from mission_control.approvals import approval_digest
            state = self.state()
            pending.pop('request_id')
            pending['digest'] = approval_digest(self.data, self.data['steps'][0], str(self.root), pending['inputs'])
            state['steps']['one']['approval_request'] = pending
            rewrite(self.mission, state)
        self.assertEqual(self.decide('approve', pending).returncode, 0)
        self.assertTrue(self.state()['approved_steps']['one']['revalidate'])
        self.assertEqual(self.call(*start).returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 1)
        report = json.loads(self.call('recovery', '--step', 'one').stdout)
        result = self.call('recover', '--step', 'one', '--digest', report['digest'], '--resolution',
                           'applied_incorrect', '--rationale', 'Missing artifact')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(self.gate()['revalidate'])
        self.assertEqual(self.state()['attempts'], 1)

    def test_pending_request_must_match_types_workspace_and_watches(self):
        from mission_control.approvals import validate_approval_state
        self.data['mode'] = 'controlled'
        self.data['steps'][0]['risk'] = 'high'
        self.init()
        self.gate()
        for change in ('types', 'workspace', 'inputs'):
            with self.subTest(change=change):
                state = self.state()
                pending = state['steps']['one']['approval_request']
                if change == 'types':
                    pending['step']['needs_approval'] = 0
                elif change == 'workspace':
                    state['workspace'] = str(self.root / 'other')
                else:
                    pending['inputs'] = {'extra': {'status': 'present'}}
                with self.assertRaisesRegex(ValueError, 'invalid pending'):
                    validate_approval_state(state, self.data)

    def test_pending_decision_binds_the_revalidation_flag(self):
        self.data['mode'] = 'controlled'
        self.data['steps'][0]['risk'] = 'high'
        self.init()
        request = self.gate()
        from mission_control.approvals import validate_approval_state
        state = self.state()
        state['steps']['one']['approval_request']['revalidate'] = not request['revalidate']
        with self.assertRaisesRegex(ValueError, 'invalid pending'):
            validate_approval_state(state, self.data)

    def test_changed_watch_replaces_the_pending_request(self):
        self.data['mode'] = 'controlled'
        self.data['steps'][0].update(risk='high', watch=['source'])
        source = self.root / 'source'
        source.write_text('one')
        self.init()
        old = self.gate()
        source.write_text('two')
        fresh = self.gate()
        self.assertNotEqual(old['request_id'], fresh['request_id'])
        self.assertEqual(self.decide('approve', old).returncode, 2)
        self.assertEqual(self.decide('approve', fresh).returncode, 0)


class RevisionInheritance(GateBase):
    def test_rejects_missing_or_changed_snapshots_before_publishing_state(self):
        self.init()
        dest = self.root / 'child'
        result = self.call('revise', '--contract', str(self.contract), '--destination', str(dest), '--reason', 'New scope')
        self.assertEqual(result.returncode, 0, result.stderr)
        command = ['python3', str(Path('scripts/mission.py').resolve()), 'init', '--mission', str(dest), '--workspace']
        for name in ('parent-contract.json', 'parent-progress.json'):
            path = dest / 'lineage' / name
            original = path.read_bytes()
            for change in ('missing', 'changed'):
                with self.subTest(name=name, change=change):
                    if change == 'missing':
                        path.unlink()
                    else:
                        path.write_text(json.dumps(dict(json.loads(original), altered=True)))
                    result = subprocess.run([*command, str(self.root)], capture_output=True, text=True)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn('lineage', result.stderr)
                    self.assertFalse((dest / 'state/progress.json').exists())
                    path.write_bytes(original)
        other = self.root / 'other'
        other.mkdir()
        result = subprocess.run([*command, str(other)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('workspace', result.stderr)
        self.assertFalse((dest / 'state/progress.json').exists())
        result = subprocess.run([*command, str(self.root)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads((dest / 'state/progress.json').read_text())['mission_base'], self.state()['mission_base'])

    def revise_and_init(self, name):
        destination = self.root / name
        self.contract.write_text(json.dumps(self.data))
        result = self.call('revise', '--contract', str(self.contract), '--destination', str(destination), '--reason', 'New scope')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.mission = destination
        result = self.call('init', '--workspace', str(self.root))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_strict_history_survives_an_intermediate_non_strict_revision(self):
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        self.write()
        self.write('outside.txt')
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.git('commit', '-q', '--allow-empty', '-m', 'Moved on')
        del self.data['discipline']
        exemption = self.step.pop('test_first_exempt')
        self.revise_and_init('middle')
        self.data['discipline'] = 'strict'
        self.step['test_first_exempt'] = exemption
        self.step['effects']['writes'] = ['second.txt']
        self.step['verify'] = [['file', 'second.txt']]
        self.revise_and_init('last')
        state = self.state()
        self.assertEqual(state['mission_base']['commit'], self.base)
        self.assertIn('out.txt', state['lineage_writes'])
        self.assertIn('outside.txt', state['scope_observations'])

    def test_non_strict_parent_can_start_a_strict_revision(self):
        del self.data['discipline']
        exemption = self.step.pop('test_first_exempt')
        self.init()
        self.git('commit', '-q', '--allow-empty', '-m', 'Moved on')
        self.data['discipline'] = 'strict'
        self.step['test_first_exempt'] = exemption
        self.revise_and_init('strict')
        self.assertEqual(self.state()['mission_base']['commit'], self.git('rev-parse', 'HEAD'))
