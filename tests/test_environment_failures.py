"""A check that times out or cannot run is the environment, not the work: verify and next_action say so."""
import json

from v3_fixture import V3Fixture


class EnvironmentFailures(V3Fixture):
    def setUp(self):
        super().setUp()
        self.step = self.data['steps'][0]
        self.step.update(retry='safe', verify_timeout=0.3)

    def verify_once(self):
        self.assertEqual(self.call('start', '--step', 'one').returncode, 0)
        return self.call('verify', '--step', 'one')

    def test_a_repeated_timeout_stops_as_no_progress_and_names_the_environment(self):
        self.step['verify'] = [['exit0', 'sleep', '5']]
        self.init()
        first = self.verify_once()
        self.assertEqual(first.returncode, 1)
        self.assertIn('usually means the environment, not a failed assertion', first.stderr)
        self.assertEqual(self.state()['steps']['one']['environment_failure'], {'check': 0, 'cause': 'timed out'})
        self.verify_once()
        status = json.loads(self.call('status').stdout)
        self.assertEqual(status['stop_reason'], 'no_progress')
        self.assertIn('the environment, not the code: one check 0 timed out', status['next_action']['note'])

    def test_a_command_that_cannot_run_is_named(self):
        self.step['verify'] = [['exit0', 'bash', '-c', 'exit 127']]
        self.init()
        self.verify_once()
        self.assertEqual(self.state()['steps']['one']['environment_failure']['cause'], 'could not run (exit 127)')

    def test_an_ordinary_failure_is_not_the_environment_and_clears_the_record(self):
        self.step['verify'] = [['exit0', 'bash', '-c', 'if test -e marker; then exit 1; fi; sleep 5']]
        self.init()
        self.verify_once()
        self.assertIn('environment_failure', self.state()['steps']['one'])
        (self.root / 'marker').write_text('x', encoding='utf-8')
        result = self.verify_once()
        self.assertEqual(result.returncode, 1)
        self.assertNotIn('environment', result.stderr)
        self.assertNotIn('environment_failure', self.state()['steps']['one'])

    def test_an_ordinary_repeated_failure_keeps_the_plain_note(self):
        self.step['verify'] = [['exit0', 'false']]
        self.init()
        self.verify_once()
        self.verify_once()
        status = json.loads(self.call('status').stdout)
        self.assertEqual(status['stop_reason'], 'no_progress')
        self.assertNotIn('environment', status['next_action']['note'])
