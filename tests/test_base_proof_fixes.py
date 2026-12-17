"""Regressions from the review of prove and environment failures: each test names the defect it pins."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from test_base_proof import UNRELATED, ProveBase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from mission_control import base_copy, base_proof, observations  # noqa: E402
from mission_control.next_action import next_action  # noqa: E402


class ProveRunsOnlyTheCopy(ProveBase):
    def test_a_command_naming_the_workspace_path_is_inconclusive(self):
        command = ['python3', '-B', str(self.root / 'check_app.py')]
        self.step['test_first']['command'] = command
        self.step['verify'] = [['exit0', *command]]
        self.begin_in_repo()
        self.implement()
        self.write_test(UNRELATED)
        proof = self.prove(1)
        self.assertEqual(proof['result'], 'inconclusive')
        self.assertIn('names the workspace path', proof['reason'])

    def test_an_environment_variable_naming_the_workspace_makes_not_red_inconclusive(self):
        self.begin_in_repo()
        self.implement()
        self.write_test(UNRELATED)
        with patch.dict(os.environ, {'PWD': str(self.root)}):
            self.assertEqual(self.prove(1)['result'], 'not_red')
        with patch.dict(os.environ, {'PYTHONPATH': '/elsewhere' + os.pathsep + str(self.root / 'lib')}):
            proof = self.prove(1)
        self.assertEqual(proof['result'], 'inconclusive')
        self.assertIn('PYTHONPATH', proof['reason'])


class ProofCurrency(unittest.TestCase):
    def test_unavailable_observations_never_keep_a_proof_current(self):
        step = {'test_first': {'test_paths': ['t.py']}, 'effects': {'writes': ['big', 't.py']}}
        unavailable = {'big': {'status': 'unavailable', 'reason': 'directory_too_large'}}
        tests = {'t.py': {'status': 'present', 'sha256': 'a'}}
        proof = {'test_digests': tests, 'implementation': unavailable}
        with patch.object(observations, 'observations', return_value=tests), \
                patch.object(observations, 'artifact_observations', return_value=unavailable):
            self.assertFalse(base_proof.is_current(proof, step, '/workspace'))

    def test_path_lists_match_by_component(self):
        self.assertTrue(base_proof.names_a_place('/a:/ws/lib', {'/ws'}))
        self.assertFalse(base_proof.names_a_place('/wsx/lib', {'/ws'}))


class EnvironmentNoteWithoutJournal(unittest.TestCase):
    def test_a_stale_cause_of_another_step_is_not_named_when_no_journal_names_the_step(self):
        state = {'stop_reason': 'no_progress', 'steps': {
            'one': {'environment_failure': {'check': 0, 'cause': 'timed out'}, 'failures': {'k': 1}},
            'two': {'failures': {'j': 2}}}}
        self.assertNotIn('environment', next_action({'steps': []}, state)['note'])


class EnvironmentCause(unittest.TestCase):
    def cause(self, writes=(), **result):
        from mission_control.lifecycle_verify import environment_cause
        return environment_cause({'effects': {'writes': list(writes)}}, dict({'identity': ['exit0', './run.sh']}, **result))

    def test_crashes_and_the_steps_own_program_are_the_work(self):
        self.assertIsNone(self.cause(error_type='signal', signal=11))
        self.assertIsNone(self.cause(error_type='signal', signal=6))
        self.assertEqual(self.cause(error_type='signal', signal=9), 'was killed by signal 9')
        self.assertIsNone(self.cause(['run.sh'], error_type='PermissionError', command_exit_status=None))
        self.assertIsNone(self.cause(['bin'], identity=['exit0', 'bin/tool'], command_exit_status=127))
        self.assertEqual(self.cause(command_exit_status=127), 'could not run (exit 127)')


class Removal(unittest.TestCase):
    def test_a_directory_a_test_made_unreadable_is_removed(self):
        temporary = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: os.path.isdir(temporary) and os.system('chmod -R u+rwx ' + str(temporary) + ' && rm -rf ' + str(temporary)))
        (temporary / 'a/b').mkdir(parents=True)
        (temporary / 'a/b/f').write_text('x', encoding='utf-8')
        (temporary / 'a/b').chmod(0)
        (temporary / 'a').chmod(0o500)
        base_copy.remove(temporary)
        self.assertFalse(temporary.exists())


class EnvironmentNote(unittest.TestCase):
    def test_only_the_step_that_stopped_the_mission_is_named(self):
        state = {'stop_reason': 'no_progress', 'journal': [{'step': 'b'}],
                 'steps': {'a': {'environment_failure': {'check': 0, 'cause': 'timed out'}}, 'b': {}}}
        self.assertNotIn('environment', next_action({'steps': []}, state)['note'])
        state['steps']['b'] = {'environment_failure': {'check': 1, 'cause': 'timed out'}, 'failures': {'k': 2}}
        self.assertIn('b check 1 timed out', next_action({'steps': []}, state)['note'])
        self.assertNotIn('a check 0', next_action({'steps': []}, state)['note'])


if __name__ == '__main__':
    unittest.main()
