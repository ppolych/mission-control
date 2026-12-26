"""Fast evidence stays local to an active attempt and never certifies a step."""
import json
from pathlib import Path
import tempfile

from v3_fixture import V3Fixture


class ValidationTiers(V3Fixture):
    def setUp(self):
        super().setUp()
        self.step = self.data['steps'][0]
        self.tmp_marker = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp_marker.cleanup)
        self.marker = Path(self.tmp_marker.name) / 'expensive'
        self.step['verify'] = [['exit0', 'touch', str(self.marker)], ['file', 'ready']]
        self.step['validation'] = {'fast': [1], 'reuse': [1]}

    def begin(self):
        self.init()
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)

    def test_fast_failure_stops_full_and_preserves_recovery(self):
        self.begin()
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 1)
        self.assertFalse(self.marker.exists())
        entry = self.state()['steps']['one']
        self.assertTrue(entry['recovery_required'])
        self.assertEqual([r['check'] for r in entry['evidence']], [1])

    def test_missing_full_program_does_not_block_fast_and_is_recorded_on_full(self):
        self.step['verify'][0] = ['exit0', './missing-tool']
        (self.root / 'ready').touch()
        self.begin()
        self.assertEqual(self.call('verify', '--step', 'one', '--fast').returncode, 0)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 1)
        entry = self.state()['steps']['one']
        self.assertEqual(entry['environment_failure']['check'], 0)
        self.assertTrue(entry['recovery_required'])

    def test_fast_only_is_not_completion_and_full_reuses_eligible_success(self):
        (self.root / 'ready').touch()
        self.begin()
        self.assertEqual(self.call('verify', '--step', 'one', '--fast').returncode, 0)
        self.assertFalse(self.marker.exists())
        self.assertEqual(self.state()['steps']['one']['status'], 'in_progress')
        self.assertEqual(self.review().returncode, 2)
        self.assertEqual(self.call('finish').returncode, 2)
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        self.assertTrue(self.marker.exists())
        state = self.state()
        self.assertEqual(state['attempts'], 1)
        self.assertTrue(state['steps']['one']['evidence'][0]['reused'])
        self.assertEqual(self.review().returncode, 0)

    def test_changed_content_forces_a_fresh_fast_check(self):
        ready = self.root / 'ready'
        ready.touch()
        self.begin()
        self.assertEqual(self.call('verify', '--step', 'one', '--fast').returncode, 0)
        ready.unlink()
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 1)
        self.assertFalse(self.marker.exists())

    def test_fast_provenance_survives_full_verification_and_reuse(self):
        (self.root / 'ready').touch()
        self.begin()
        metadata = self.marker.parent / 'host.json'
        for stage, flags in [('fast', ['--fast']), ('full', [])]:
            metadata.write_text(json.dumps({'session_id': stage, 'usage': {'source': 'reported', 'input_tokens': 3}}))
            self.assertEqual(self.call('verify', '--step', 'one', *flags, '--provenance', str(metadata)).returncode, 0)
        metrics = json.loads(self.call('metrics').stdout)
        self.assertCountEqual([row['session_id'] for row in metrics['provenance']], ['fast', 'full'])
        self.assertIsNone(metrics['tokens_used'])

    def test_reuse_keeps_original_time_and_does_not_assign_the_fast_host_to_full(self):
        (self.root / 'ready').touch()
        self.begin()
        metadata = self.marker.parent / 'host.json'
        metadata.write_text(json.dumps({'session_id': 'fast'}))
        self.assertEqual(self.call('verify', '--step', 'one', '--fast', '--provenance', str(metadata)).returncode, 0)
        original = self.state()['steps']['one']['fast_validation']['evidence'][0]
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 0)
        reused = self.state()['steps']['one']['evidence'][0]
        self.assertEqual(reused['timestamp'], original['timestamp'])
        self.assertNotIn('provenance', reused)
        self.assertTrue(reused['reused'])

    def test_reuse_cannot_apply_to_processes_manual_or_out_of_range(self):
        self.step['verify'].append({'manual': 'inspect'})
        for index in (0, 2, 3, True):
            with self.subTest(index=index):
                self.step['validation'] = {'fast': [index], 'reuse': [index]}
                self.contract.write_text(json.dumps(self.data))
                self.assertEqual(self.call('validate', '--contract', str(self.contract)).returncode, 2)

    def test_legacy_checks_keep_their_order_and_cannot_use_fast(self):
        del self.step['validation']
        self.begin()
        before = (self.mission / 'state/progress.json').read_bytes()
        self.assertEqual(self.call('verify', '--step', 'one', '--fast').returncode, 2)
        self.assertEqual(before, (self.mission / 'state/progress.json').read_bytes())
        self.assertEqual(self.call('verify', '--step', 'one').returncode, 1)
        self.assertTrue(self.marker.exists())
